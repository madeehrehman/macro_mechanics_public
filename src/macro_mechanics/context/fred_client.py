"""HTTP client for retrieving macro series data from FRED."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import List, Optional

import httpx
from loguru import logger

# FRED rate limit: ~120 req/min. Retry backoff when we hit 429.
FRED_RATE_LIMIT_RETRY_ATTEMPTS = 4
FRED_RATE_LIMIT_INITIAL_WAIT_SEC = 30

from macro_mechanics.config import FREDSettings
from macro_mechanics.context.models import FREDSeriesConfig, MacroSeriesPayload


class FREDClient:
    """Lightweight wrapper around the FRED series observation API."""

    def __init__(self, settings: FREDSettings, http_client: Optional[httpx.Client] = None) -> None:
        self.settings = settings
        self._client = http_client or httpx.Client(timeout=settings.timeout_seconds)
        self._owns_client = http_client is None

    def fetch_observations(
        self,
        series: FREDSeriesConfig,
        start: datetime,
        end: Optional[datetime] = None,
    ) -> List[MacroSeriesPayload]:
        """
        Fetch observations for a given FRED series between start and end (inclusive).

        Empty values (".", "NaN") are skipped. Returns normalized payloads ready for storage.
        """
        if end is None:
            end = datetime.now(timezone.utc)

        params = {
            "series_id": series.series_id,
            "file_type": "json",
            "observation_start": start.strftime("%Y-%m-%d"),
            "observation_end": end.strftime("%Y-%m-%d"),
        }
        if series.frequency:
            params["frequency"] = series.frequency
        if series.units:
            params["units"] = series.units
        if series.transform:
            params["transform"] = series.transform
        if series.seasonal_adjustment:
            params["seasonal_adjustment"] = series.seasonal_adjustment
        if self.settings.api_key:
            params["api_key"] = self.settings.api_key

        url = f"{self.settings.base_url.rstrip('/')}/series/observations"
        
        # Log API key status (without exposing full key)
        api_key_status = "present" if self.settings.api_key else "MISSING"
        if self.settings.api_key:
            api_key_preview = f"{self.settings.api_key[:8]}...{self.settings.api_key[-4:]}" if len(self.settings.api_key) > 12 else "***"
        else:
            api_key_preview = "None"
        
        # Log request parameters for debugging (without exposing API key)
        safe_params = {k: v for k, v in params.items() if k != "api_key"}
        logger.debug(
            "FRED request for series '{}': params={}, API key {}",
            series.series_id,
            safe_params,
            api_key_status
        )
        
        last_exc = None
        for attempt in range(FRED_RATE_LIMIT_RETRY_ATTEMPTS):
            response = self._client.get(url, params=params)
            try:
                response.raise_for_status()
                last_exc = None
                break
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                message = exc.response.text
                status_code = exc.response.status_code

                if status_code == 429 and attempt < FRED_RATE_LIMIT_RETRY_ATTEMPTS - 1:
                    wait_sec = FRED_RATE_LIMIT_INITIAL_WAIT_SEC * (2**attempt)
                    logger.warning(
                        "FRED rate limit (429) for series '{}' - waiting {}s before retry {}/{}",
                        series.series_id,
                        wait_sec,
                        attempt + 2,
                        FRED_RATE_LIMIT_RETRY_ATTEMPTS,
                    )
                    time.sleep(wait_sec)
                    continue

                logger.error(
                    "FRED request failed for series '{}' (status={}): params={}, URL: {}",
                    series.series_id,
                    status_code,
                    safe_params,
                    url,
                )
                logger.error("FRED error response: {}", message[:500])

                if status_code == 403:
                    if not self.settings.api_key:
                        logger.error("  → CAUSE: FRED API key is missing. Set FRED_API_KEY environment variable.")
                    else:
                        is_cdn_block = "edgesuite.net" in message.lower() or "access denied" in message.lower()
                        if is_cdn_block:
                            logger.error("  → CAUSE: CDN/Network blocking detected (may be geographic or rate limiting)")
                            logger.error("  → ACTION: This may be a temporary CDN issue. Try again later.")
                        else:
                            logger.error("  → CAUSE: API key may be invalid, expired, or not activated.")
                            logger.error("  → ACTION: Verify your API key at https://fred.stlouisfed.org/docs/api/api_key.html")
                elif status_code == 500:
                    logger.error("  → CAUSE: FRED API Internal Server Error (transient - may be temporary)")
                    logger.error("  → ACTION: Try again later - this may be a temporary FRED API issue")
                elif status_code == 404:
                    logger.error("  → CAUSE: Series '{}' not found in FRED database", series.series_id)
                    logger.error("  → ACTION: Verify series ID at https://fred.stlouisfed.org/series/{}", series.series_id)
                elif status_code in (502, 503, 504):
                    logger.error("  → CAUSE: FRED API unavailable (status={}) - transient error", status_code)
                    logger.error("  → ACTION: Try again later - FRED API may be experiencing issues")
                elif status_code == 429:
                    logger.error("  → CAUSE: FRED rate limit exceeded (429). Retries exhausted.")
                    logger.error("  → ACTION: Wait a few minutes and run refresh again.")

                raise

        data = response.json()
        observations = data.get("observations", [])
        payloads: List[MacroSeriesPayload] = []

        for obs in observations:
            value_raw = obs.get("value")
            date_raw = obs.get("date")
            if not value_raw or value_raw in {".", "NaN"} or date_raw is None:
                continue

            try:
                value = float(value_raw)
            except ValueError:
                continue

            try:
                timestamp = datetime.strptime(date_raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                continue

            payloads.append(
                MacroSeriesPayload(
                    series_id=series.series_id,
                    series_name=series.name,
                    timestamp=timestamp,
                    value=value,
                    units=series.units,
                    metadata={
                        "frequency": series.frequency,
                        "transform": series.transform,
                        "seasonal_adjustment": series.seasonal_adjustment,
                        "raw": {
                            "realtime_start": obs.get("realtime_start"),
                            "realtime_end": obs.get("realtime_end"),
                        },
                    },
                )
            )

        if payloads:
            dates = [p.timestamp for p in payloads]
            logger.debug("FRED fetched {} rows for {} (range: {} to {})", 
                        len(payloads), series.series_id, 
                        min(dates).date(), max(dates).date())
        else:
            logger.debug("FRED fetched {} rows for {}", len(payloads), series.series_id)
        return payloads

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

