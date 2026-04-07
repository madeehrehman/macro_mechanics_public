"""FRED ingestion orchestration (backfill + refresh into marketdata DB)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Optional, Sequence

from loguru import logger

# FRED rate limit ~120 req/min. Delay between series to avoid 429.
FRED_INTER_SERIES_DELAY_SEC = 0.6

from macro_mechanics.config import DatabaseSettings, FREDSettings
from macro_mechanics.context.fred_client import FREDClient
from macro_mechanics.context.models import FREDSeriesConfig
from macro_mechanics.context.storage import ContextStorage


class FREDIngestionService:
    """Coordinates downloading + persisting FRED macro series."""

    def __init__(
        self,
        fred_settings: FREDSettings,
        database_settings: DatabaseSettings,
        client: Optional[FREDClient] = None,
        storage: Optional[ContextStorage] = None,
    ) -> None:
        self.fred_settings = fred_settings
        self.database_settings = database_settings
        self._client = client or FREDClient(fred_settings)
        self._storage = storage or ContextStorage(database_settings)
        self._series_configs = self._load_series_configs(fred_settings.series)

    def close(self) -> None:
        if hasattr(self._client, "close"):
            self._client.close()

    def sync(
        self,
        series_ids: Optional[Sequence[str]] = None,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        refresh: bool = False,
        backfill_days_override: Optional[int] = None,
        force_fetch: bool = False,
    ) -> int:
        """
        Backfill or refresh one or many FRED series.

        Args:
            series_ids: Optional sequence of series IDs to fetch. If None, fetches all configured series.
            start: Optional datetime for start date. If None, uses default backfill logic.
            end: Optional datetime for end date. Defaults to now.
            refresh: If True, enables incremental refresh mode (fetch from last timestamp + 1 day).
            backfill_days_override: Override default backfill days from settings.
            force_fetch: If True, bypasses smart frequency-based skipping. Default False.

        Returns:
            Number of observations stored.
        """
        series_to_run = self._select_series(series_ids)
        if not series_to_run:
            logger.warning("FRED sync: no matching series for filters {}", series_ids)
            return 0

        total_inserted = 0
        failed_series = []
        skipped_series = []
        
        for i, series in enumerate(series_to_run):
            # Throttle: delay between series to stay under FRED rate limit (~120/min)
            if i > 0:
                time.sleep(FRED_INTER_SERIES_DELAY_SEC)

            # Smart fetching: skip if recently fetched based on frequency
            if refresh and not force_fetch:
                if not self._should_refresh_series(series):
                    skipped_series.append(series.series_id)
                    continue
            
            series_start = self._determine_start(series, start, refresh, backfill_days_override)
            if series_start is None:
                continue

            series_end = end or datetime.now(timezone.utc)
            if series_start >= series_end:
                logger.debug(
                    "FRED sync: skipping {} (start {} >= end {})",
                    series.series_id,
                    series_start,
                    series_end,
                )
                continue

            try:
                payloads = self._client.fetch_observations(series, series_start, series_end)
                inserted = self._storage.persist_macro_series(payloads)
                total_inserted += inserted
                logger.info(
                    "FRED sync: stored {} rows for {} ({})",
                    inserted,
                    series.series_id,
                    series.name,
                )
            except Exception as e:
                error_msg = str(e)
                is_transient = (
                    "500" in error_msg
                    or "Internal Server Error" in error_msg
                    or "timeout" in error_msg.lower()
                    or "503" in error_msg
                    or "502" in error_msg
                    or "429" in error_msg
                )
                
                if is_transient:
                    logger.warning(
                        "FRED sync failed for series '{}' ({}) - transient error (continuing): {}",
                        series.series_id,
                        series.name,
                        error_msg
                    )
                    failed_series.append((series.series_id, series.name, error_msg))
                else:
                    logger.error(
                        "FRED sync failed for series '{}' ({}) - permanent error (continuing): {}",
                        series.series_id,
                        series.name,
                        error_msg
                    )
                    failed_series.append((series.series_id, series.name, error_msg))
                # Continue processing other series instead of failing fast
        
        if skipped_series:
            logger.info(
                "FRED sync: skipped {} series (recently fetched based on frequency): {}",
                len(skipped_series),
                skipped_series[:10] if len(skipped_series) > 10 else skipped_series
            )
        
        if failed_series:
            logger.warning(
                "FRED sync completed with {} failed series: {}",
                len(failed_series),
                [s[0] for s in failed_series]
            )

        return total_inserted

    def _should_refresh_series(self, series: FREDSeriesConfig) -> bool:
        """Check if a series needs refresh based on its frequency and last DB timestamp.

        Uses explicit frequency from FREDSeriesConfig if available; falls back to
        the freq annotation in ALL_FRED_SERIES; finally defaults to daily.
        """
        last_ts = self._storage.latest_macro_series_timestamp(series.series_id)
        if not last_ts:
            return True

        if last_ts.tzinfo is None:
            last_ts = last_ts.replace(tzinfo=timezone.utc)
        else:
            last_ts = last_ts.astimezone(timezone.utc)

        now = datetime.now(timezone.utc)
        hours_since = (now - last_ts).total_seconds() / 3600

        # Resolve frequency: explicit config > ALL_FRED_SERIES annotation > default daily
        frequency = series.frequency
        if not frequency:
            try:
                from macro_mechanics.data_ingestion.unified_fetcher import ALL_FRED_SERIES
                frequency = ALL_FRED_SERIES.get(series.series_id, {}).get("freq")
            except ImportError:
                pass
        if not frequency:
            frequency = "d"

        min_refresh_hours = {
            "d": 6,
            "w": 72,
            "m": 14 * 24,
            "q": 45 * 24,
            "a": 350 * 24,
        }

        min_hours = min_refresh_hours.get(frequency.lower(), 6)
        should_refresh = hours_since >= min_hours

        if not should_refresh:
            logger.debug(
                "FRED sync: skipping {} (freq={}, last {:.0f}h ago, min={}h)",
                series.series_id,
                frequency,
                hours_since,
                min_hours,
            )

        return should_refresh

    def _determine_start(
        self,
        series: FREDSeriesConfig,
        user_start: Optional[datetime],
        refresh: bool,
        backfill_days_override: Optional[int],
    ) -> Optional[datetime]:
        now = datetime.now(timezone.utc)
        default_start = now - timedelta(
            days=backfill_days_override or self.fred_settings.backfill_days
        )

        if refresh:
            last_ts = self._storage.latest_macro_series_timestamp(series.series_id)
            if last_ts:
                # Normalize to UTC if timezone-naive
                if last_ts.tzinfo is None:
                    last_ts = last_ts.replace(tzinfo=timezone.utc)
                else:
                    last_ts = last_ts.astimezone(timezone.utc)
                
                # For quarterly data, fetch from the start of the next day
                # This ensures we get the next quarter's data (e.g., Q2 starts 2025-04-01)
                # Extract date, add 1 day, and set to midnight UTC
                next_date = (last_ts.date() + timedelta(days=1))
                return datetime.combine(next_date, datetime.min.time()).replace(tzinfo=timezone.utc)
            return default_start

        if user_start:
            return user_start

        return default_start

    def _select_series(self, series_ids: Optional[Sequence[str]]) -> List[FREDSeriesConfig]:
        if not series_ids:
            return self._series_configs
        selectable = {cfg.series_id.lower(): cfg for cfg in self._series_configs}
        result = []
        for series_id in series_ids:
            cfg = selectable.get(series_id.lower())
            if cfg:
                result.append(cfg)
        return result

    @staticmethod
    def _load_series_configs(raw_series: Iterable[dict | FREDSeriesConfig]) -> List[FREDSeriesConfig]:
        series_configs: List[FREDSeriesConfig] = []
        for entry in raw_series:
            if isinstance(entry, FREDSeriesConfig):
                series_configs.append(entry)
            else:
                series_configs.append(FREDSeriesConfig(**entry))
        return series_configs

