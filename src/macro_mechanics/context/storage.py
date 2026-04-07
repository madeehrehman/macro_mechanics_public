"""Database persistence helpers for the context + live signal pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Sequence, Optional

from loguru import logger
from sqlalchemy import desc
from sqlalchemy.dialects.postgresql import insert

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.context.models import (
    ContextSnapshotPayload,
    MacroSeriesPayload,
    SignalEventPayload,
)
from macro_mechanics.database.models import (
    ContextSnapshot,
    LiveSignalEvent,
    MacroSeriesValue,
    TreasurySpreadSnapshot,
    TreasuryLiquiditySummary,
)
from macro_mechanics.database.session import marketdata_session_scope


class ContextStorage:
    """Persists context tape snapshots and signal events to Postgres."""

    def __init__(self, settings: DatabaseSettings):
        self.settings = settings

    def persist_snapshots(self, snapshots: Sequence[ContextSnapshotPayload]) -> int:
        """Bulk insert normalized context snapshots."""
        if not snapshots:
            return 0

        records = [
            ContextSnapshot(
                timestamp=payload.timestamp,
                feature_name=payload.feature_name,
                symbol=payload.symbol,
                metric=payload.metric,
                value=payload.value,
                source=payload.source,
                metadata_json=payload.metadata or None,
            )
            for payload in snapshots
        ]

        with marketdata_session_scope(self.settings) as session:
            session.bulk_save_objects(records)

        logger.debug(f"Persisted {len(records)} context snapshots")
        return len(records)

    def persist_signal_events(self, events: Sequence[SignalEventPayload]) -> int:
        """Bulk insert signal triggers for pseudo-forward tracking."""
        if not events:
            return 0

        records = [
            LiveSignalEvent(
                signal_name=evt.signal_name,
                ticker=evt.ticker,
                direction=evt.direction,
                regime=evt.regime,
                probability=evt.probability,
                expected_move=evt.expected_move,
                horizon_minutes=evt.horizon_minutes,
                option_contract=evt.option_contract,
                status=evt.status,
                metadata_json=evt.metadata or None,
                created_at=evt.created_at,
            )
            for evt in events
        ]

        with marketdata_session_scope(self.settings) as session:
            session.bulk_save_objects(records)

        logger.debug(f"Persisted {len(records)} signal events")
        return len(records)

    def persist_macro_series(self, records: Sequence[MacroSeriesPayload]) -> int:
        """Upsert macro series observations (e.g., FRED data)."""
        if not records:
            return 0

        values = []
        for payload in records:
            # Normalize timestamp to UTC and remove timezone info for consistent storage
            # This ensures timezone-aware timestamps from FRED are stored consistently
            # with timezone-naive timestamps already in the database
            timestamp = payload.timestamp
            if timestamp.tzinfo is not None:
                # Convert to UTC and remove timezone info
                timestamp = timestamp.astimezone(timezone.utc).replace(tzinfo=None)
            
            values.append({
                "series_id": payload.series_id,
                "series_name": payload.series_name,
                "timestamp": timestamp,
                "value": payload.value,
                "units": payload.units,
                "source": payload.source,
                "metadata_json": payload.metadata or None,
            })

        stmt = insert(MacroSeriesValue).values(values)
        stmt = stmt.on_conflict_do_nothing(index_elements=["series_id", "timestamp"])

        with marketdata_session_scope(self.settings) as session:
            result = session.execute(stmt)

        rowcount = result.rowcount if result else 0
        logger.debug(f"Persisted {rowcount} macro series rows")
        return rowcount

    def latest_macro_series_timestamp(self, series_id: str) -> Optional[datetime]:
        """Fetch the latest stored timestamp for a macro series."""
        with marketdata_session_scope(self.settings) as session:
            row = (
                session.query(MacroSeriesValue.timestamp)
                    .filter(MacroSeriesValue.series_id == series_id)
                    .order_by(desc(MacroSeriesValue.timestamp))
                    .limit(1)
                    .first()
            )
            if row:
                return row[0]
        return None

    # ============================================
    # Treasury Spread Persistence Methods
    # ============================================

    def persist_treasury_spread_snapshot(
        self,
        timestamp: datetime,
        symbol: str,
        instrument_type: str,
        instrument_name: str,
        tenor: Optional[int],
        bid: Optional[float],
        ask: Optional[float],
        last: Optional[float],
        volume: Optional[int],
        spread_ticks: Optional[float],
        spread_bps: Optional[float],
        spread_cents: Optional[float] = None,
        liquidity_status: Optional[str] = None,
    ) -> int:
        """Persist a single Treasury spread snapshot."""
        record = TreasurySpreadSnapshot(
            timestamp=timestamp,
            symbol=symbol,
            instrument_type=instrument_type,
            instrument_name=instrument_name,
            tenor=tenor,
            bid=bid,
            ask=ask,
            last=last,
            volume=volume,
            spread_ticks=spread_ticks,
            spread_bps=spread_bps,
            spread_cents=spread_cents,
            liquidity_status=liquidity_status,
            source="ibkr",
        )

        with marketdata_session_scope(self.settings) as session:
            session.add(record)

        logger.debug(f"Persisted Treasury spread: {symbol} @ {timestamp}, spread={spread_bps}bps")
        return 1

    def persist_treasury_liquidity_summary(
        self,
        timestamp: datetime,
        futures_spreads: Dict[str, Dict],
        etf_spreads: Dict[str, Dict],
        liquidity_status: str,
    ) -> int:
        """
        Persist Treasury liquidity summary and individual spread snapshots.
        
        Args:
            timestamp: Snapshot timestamp
            futures_spreads: Dict of futures symbol -> spread data
            etf_spreads: Dict of ETF symbol -> spread data
            liquidity_status: Overall liquidity assessment ('flowing', 'tight', 'stressed')
        
        Returns:
            Number of records persisted
        """
        records_persisted = 0

        # Calculate aggregate metrics
        futures_bps = [s.get("spread_bps") for s in futures_spreads.values() if s.get("spread_bps")]
        etf_bps = [s.get("spread_bps") for s in etf_spreads.values() if s.get("spread_bps")]

        avg_futures_spread = sum(futures_bps) / len(futures_bps) if futures_bps else None
        avg_etf_spread = sum(etf_bps) / len(etf_bps) if etf_bps else None
        max_futures_spread = max(futures_bps) if futures_bps else None
        max_etf_spread = max(etf_bps) if etf_bps else None

        # Persist summary
        summary = TreasuryLiquiditySummary(
            timestamp=timestamp,
            avg_futures_spread_bps=avg_futures_spread,
            avg_etf_spread_bps=avg_etf_spread,
            max_futures_spread_bps=max_futures_spread,
            max_etf_spread_bps=max_etf_spread,
            liquidity_status=liquidity_status,
            futures_count=len(futures_spreads),
            etf_count=len(etf_spreads),
            futures_data=futures_spreads,
            etf_data=etf_spreads,
            source="ibkr",
        )

        with marketdata_session_scope(self.settings) as session:
            session.add(summary)
            records_persisted += 1

        # Persist individual spread snapshots
        for symbol, data in futures_spreads.items():
            self.persist_treasury_spread_snapshot(
                timestamp=timestamp,
                symbol=symbol,
                instrument_type="futures",
                instrument_name=data.get("name"),
                tenor=data.get("tenor"),
                bid=data.get("bid"),
                ask=data.get("ask"),
                last=data.get("last"),
                volume=data.get("volume"),
                spread_ticks=data.get("spread_ticks"),
                spread_bps=data.get("spread_bps"),
                liquidity_status=liquidity_status,
            )
            records_persisted += 1

        for symbol, data in etf_spreads.items():
            self.persist_treasury_spread_snapshot(
                timestamp=timestamp,
                symbol=symbol,
                instrument_type="etf",
                instrument_name=data.get("name"),
                tenor=data.get("tenor"),
                bid=data.get("bid"),
                ask=data.get("ask"),
                last=data.get("last"),
                volume=data.get("volume"),
                spread_ticks=None,  # ETFs don't use ticks
                spread_bps=data.get("spread_bps"),
                spread_cents=data.get("spread_cents"),
                liquidity_status=liquidity_status,
            )
            records_persisted += 1

        logger.info(
            f"Persisted Treasury liquidity: {liquidity_status}, "
            f"{len(futures_spreads)} futures, {len(etf_spreads)} ETFs, "
            f"avg_futures={avg_futures_spread:.2f}bps" if avg_futures_spread else ""
        )
        return records_persisted

    def get_treasury_liquidity_history(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 1000,
    ) -> List[Dict]:
        """
        Fetch historical Treasury liquidity summaries.
        
        Args:
            start_date: Start of date range (default: 30 days ago)
            end_date: End of date range (default: now)
            limit: Maximum records to return
        
        Returns:
            List of liquidity summary dicts
        """
        from datetime import timedelta

        if end_date is None:
            end_date = datetime.now(timezone.utc)
        if start_date is None:
            start_date = end_date - timedelta(days=30)

        with marketdata_session_scope(self.settings) as session:
            query = (
                session.query(TreasuryLiquiditySummary)
                .filter(TreasuryLiquiditySummary.timestamp >= start_date)
                .filter(TreasuryLiquiditySummary.timestamp <= end_date)
                .order_by(desc(TreasuryLiquiditySummary.timestamp))
                .limit(limit)
            )
            results = query.all()

        return [
            {
                "timestamp": r.timestamp.isoformat(),
                "avg_futures_spread_bps": r.avg_futures_spread_bps,
                "avg_etf_spread_bps": r.avg_etf_spread_bps,
                "max_futures_spread_bps": r.max_futures_spread_bps,
                "max_etf_spread_bps": r.max_etf_spread_bps,
                "liquidity_status": r.liquidity_status,
                "futures_count": r.futures_count,
                "etf_count": r.etf_count,
            }
            for r in results
        ]

    def get_treasury_spread_history(
        self,
        symbol: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 1000,
    ) -> List[Dict]:
        """
        Fetch historical spread data for a specific Treasury instrument.
        
        Args:
            symbol: Instrument symbol (e.g., 'ZN', 'TLT')
            start_date: Start of date range
            end_date: End of date range
            limit: Maximum records to return
        
        Returns:
            List of spread snapshot dicts
        """
        from datetime import timedelta

        if end_date is None:
            end_date = datetime.now(timezone.utc)
        if start_date is None:
            start_date = end_date - timedelta(days=30)

        with marketdata_session_scope(self.settings) as session:
            query = (
                session.query(TreasurySpreadSnapshot)
                .filter(TreasurySpreadSnapshot.symbol == symbol)
                .filter(TreasurySpreadSnapshot.timestamp >= start_date)
                .filter(TreasurySpreadSnapshot.timestamp <= end_date)
                .order_by(desc(TreasurySpreadSnapshot.timestamp))
                .limit(limit)
            )
            results = query.all()

        return [
            {
                "timestamp": r.timestamp.isoformat(),
                "symbol": r.symbol,
                "instrument_type": r.instrument_type,
                "bid": r.bid,
                "ask": r.ask,
                "last": r.last,
                "volume": r.volume,
                "spread_bps": r.spread_bps,
                "spread_ticks": r.spread_ticks,
                "liquidity_status": r.liquidity_status,
            }
            for r in results
        ]

    def latest_treasury_liquidity_timestamp(self) -> Optional[datetime]:
        """Get the timestamp of the most recent Treasury liquidity snapshot."""
        with marketdata_session_scope(self.settings) as session:
            row = (
                session.query(TreasuryLiquiditySummary.timestamp)
                .order_by(desc(TreasuryLiquiditySummary.timestamp))
                .limit(1)
                .first()
            )
            if row:
                return row[0]
        return None

