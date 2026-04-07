"""
Service for pre-calculating and storing market regime classifications in the database.

This service calculates regimes once per day and stores them in the database,
avoiding expensive recalculations on every API request.
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional
import logging

from loguru import logger
import pandas as pd

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.database.models import MarketRegimeClassification
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from macro_mechanics.wealth_effect.models import calculate_market_regime
from macro_mechanics.wealth_effect.percentile_calculator import HistoricalPercentileCalculator
from macro_mechanics.wealth_effect.regime_persistence import RegimePersistenceTracker

logger = logging.getLogger(__name__)


class RegimeCalculatorService:
    """Service for calculating and storing market regime classifications."""
    
    def __init__(self, database_settings: DatabaseSettings):
        self.database_settings = database_settings
        self.data_provider = WealthEffectDataProvider(database_settings)
        self.percentile_calculator = HistoricalPercentileCalculator(
            database_settings=database_settings,
        )
    
    def calculate_and_store_regimes(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        force_recalculate: bool = False,
    ) -> int:
        """
        Calculate and store market regime classifications for a date range.
        
        Args:
            start_date: Start date (default: earliest available data)
            end_date: End date (default: today)
            force_recalculate: If True, recalculate even if already stored
        
        Returns:
            Number of regimes calculated/stored
        """
        # Get MOVE/TLT merged data
        df = self.data_provider.get_move_tlt_merged()
        if df is None or df.empty:
            logger.warning("No MOVE/TLT data available for regime calculation")
            return 0
        
        # Filter date range
        if start_date:
            df = df[df["Date"] >= start_date]
        if end_date:
            df = df[df["Date"] <= end_date]
        
        if df.empty:
            logger.warning("No data in specified date range")
            return 0
        
        logger.info(f"Calculating regimes for {len(df)} days (from {df['Date'].min()} to {df['Date'].max()})")
        
        # Get existing regimes from DB to avoid recalculating
        with marketdata_session_scope(self.database_settings) as session:
            existing_dates = set()
            if not force_recalculate:
                existing = session.query(MarketRegimeClassification.timestamp).all()
                existing_dates = {row[0].date() if hasattr(row[0], 'date') else row[0] for row in existing}
                logger.info(f"Found {len(existing_dates)} existing regime classifications in database")
        
        # Filter out already-calculated dates
        if not force_recalculate and existing_dates:
            df["date_only"] = pd.to_datetime(df["Date"]).dt.date
            df = df[~df["date_only"].isin(existing_dates)]
            df = df.drop(columns=["date_only"])
            logger.info(f"Filtered to {len(df)} days that need calculation")
        
        if df.empty:
            logger.info("All regimes already calculated. Use force_recalculate=True to recalculate.")
            return 0
        
        # Calculate regimes
        regimes_to_store = []
        processed = 0
        
        for _, row in df.iterrows():
            # Skip if correlation is missing (required for regime calculation)
            if pd.isna(row.get("correlation_20d")):
                continue
            
            try:
                # Extract inputs
                timestamp = datetime.combine(row["Date"], datetime.min.time()).replace(tzinfo=timezone.utc)
                move_index = float(row["move_index"]) if pd.notna(row["move_index"]) else 80.0
                fed_funds = float(row["fed_funds"]) if pd.notna(row.get("fed_funds")) else None
                yield_2y = float(row["yield_2y"]) if pd.notna(row.get("yield_2y")) else None
                correlation_20d = float(row["correlation_20d"])
                cpi_headline = float(row["cpi_headline_yoy"]) if pd.notna(row.get("cpi_headline_yoy")) else None
                cpi_core = float(row["cpi_core_yoy"]) if pd.notna(row.get("cpi_core_yoy")) else None
                spread_2y_10y = float(row["spread_2y_10y"]) if pd.notna(row.get("spread_2y_10y")) else None
                spread_3m_10y = float(row["spread_3m_10y"]) if pd.notna(row.get("spread_3m_10y")) else None
                vix = float(row["vix"]) if pd.notna(row.get("vix")) else None
                spy_return = float(row["spy_return"]) if pd.notna(row.get("spy_return")) else None
                
                # Calculate regime (use percentiles for recent data only)
                cutoff_date = datetime.now(timezone.utc) - timedelta(days=90)
                use_percentiles = timestamp >= cutoff_date
                
                regime_name, regime_description, confidence = calculate_market_regime(
                    move_index=move_index,
                    fed_funds=fed_funds,
                    yield_2y=yield_2y,
                    correlation_20d=correlation_20d,
                    cpi_headline_yoy=cpi_headline,
                    cpi_core_yoy=cpi_core,
                    spread_2y_10y=spread_2y_10y,
                    spread_3m_10y=spread_3m_10y,
                    vix=vix,
                    spy_return=spy_return,
                    include_confidence=True,
                    percentile_calculator=self.percentile_calculator if use_percentiles else None,
                    timestamp=timestamp,
                    use_percentiles=use_percentiles,
                )
                
                # Create indicators snapshot
                indicators_snapshot = {
                    "move_index": move_index,
                    "vix": vix,
                    "fed_funds": fed_funds,
                    "yield_2y": yield_2y,
                    "correlation_20d": correlation_20d,
                    "cpi_headline_yoy": cpi_headline,
                    "cpi_core_yoy": cpi_core,
                    "spread_2y_10y": spread_2y_10y,
                    "spread_3m_10y": spread_3m_10y,
                    "spy_return": spy_return,
                }
                
                # Create regime classification record
                regime = MarketRegimeClassification(
                    timestamp=timestamp,
                    regime_name=regime_name,
                    regime_description=regime_description,
                    confidence=confidence,
                    move_index=move_index,
                    vix=vix,
                    fed_funds=fed_funds,
                    yield_2y=yield_2y,
                    correlation_20d=correlation_20d,
                    cpi_headline_yoy=cpi_headline,
                    cpi_core_yoy=cpi_core,
                    spread_2y_10y=spread_2y_10y,
                    spread_3m_10y=spread_3m_10y,
                    spy_return=spy_return,
                    indicators_snapshot=indicators_snapshot,
                    calculated_at=datetime.now(timezone.utc),
                )
                
                regimes_to_store.append(regime)
                processed += 1
                
                # Batch insert every 100 records
                if len(regimes_to_store) >= 100:
                    self._store_regimes(regimes_to_store)
                    regimes_to_store = []
                    logger.info(f"Processed {processed}/{len(df)} regimes...")
            
            except Exception as e:
                logger.error(f"Error calculating regime for {row['Date']}: {e}")
                continue
        
        # Store remaining regimes
        if regimes_to_store:
            self._store_regimes(regimes_to_store)
        
        logger.info(f"✅ Calculated and stored {processed} regime classifications")
        return processed
    
    def _store_regimes(self, regimes: List[MarketRegimeClassification]) -> None:
        """Store regimes in database (upsert)."""
        with marketdata_session_scope(self.database_settings) as session:
            from sqlalchemy.dialects.postgresql import insert
            
            # Convert to dict for bulk insert
            records = []
            for regime in regimes:
                records.append({
                    "timestamp": regime.timestamp,
                    "regime_name": regime.regime_name,
                    "regime_description": regime.regime_description,
                    "confidence": regime.confidence,
                    "move_index": regime.move_index,
                    "vix": regime.vix,
                    "fed_funds": regime.fed_funds,
                    "yield_2y": regime.yield_2y,
                    "correlation_20d": regime.correlation_20d,
                    "cpi_headline_yoy": regime.cpi_headline_yoy,
                    "cpi_core_yoy": regime.cpi_core_yoy,
                    "spread_2y_10y": regime.spread_2y_10y,
                    "spread_3m_10y": regime.spread_3m_10y,
                    "spy_return": regime.spy_return,
                    "indicators_snapshot": regime.indicators_snapshot,
                    "metadata_json": regime.metadata_json,
                    "calculated_at": regime.calculated_at,
                })
            
            if records:
                stmt = insert(MarketRegimeClassification).values(records)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["timestamp"],
                    set_={
                        "regime_name": stmt.excluded.regime_name,
                        "regime_description": stmt.excluded.regime_description,
                        "confidence": stmt.excluded.confidence,
                        "move_index": stmt.excluded.move_index,
                        "vix": stmt.excluded.vix,
                        "fed_funds": stmt.excluded.fed_funds,
                        "yield_2y": stmt.excluded.yield_2y,
                        "correlation_20d": stmt.excluded.correlation_20d,
                        "cpi_headline_yoy": stmt.excluded.cpi_headline_yoy,
                        "cpi_core_yoy": stmt.excluded.cpi_core_yoy,
                        "spread_2y_10y": stmt.excluded.spread_2y_10y,
                        "spread_3m_10y": stmt.excluded.spread_3m_10y,
                        "spy_return": stmt.excluded.spy_return,
                        "indicators_snapshot": stmt.excluded.indicators_snapshot,
                        "metadata_json": stmt.excluded.metadata_json,
                        "calculated_at": stmt.excluded.calculated_at,
                        "updated_at": datetime.now(timezone.utc),
                    }
                )
                session.execute(stmt)
                session.commit()
    
    def get_latest_regime_date(self) -> Optional[datetime]:
        """Get the date of the latest stored regime."""
        with marketdata_session_scope(self.database_settings) as session:
            latest = (
                session.query(MarketRegimeClassification.timestamp)
                .order_by(MarketRegimeClassification.timestamp.desc())
                .first()
            )
            return latest[0] if latest else None
    
    def update_incremental(self) -> int:
        """
        Update regimes for new days only (incremental update).
        
        This is the method to call daily to keep regimes up-to-date.
        """
        latest_date = self.get_latest_regime_date()
        
        if latest_date:
            # Calculate from day after latest
            start_date = latest_date + timedelta(days=1)
            logger.info(f"Incremental update: calculating from {start_date.date()}")
        else:
            # First run: calculate all
            start_date = None
            logger.info("First run: calculating all historical regimes")
        
        return self.calculate_and_store_regimes(start_date=start_date)

