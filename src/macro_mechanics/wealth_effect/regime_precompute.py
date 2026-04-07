"""
Regime Pre-computation Service

Pre-calculates market regimes for the full historical period and persists to database.
This enables fast UI loading without real-time model inference.
"""

import sys
from datetime import date, datetime
from typing import Dict, List, Optional

import pandas as pd
from loguru import logger
from sqlalchemy import Column, Date, Float, String, DateTime, text
from sqlalchemy.orm import declarative_base

from macro_mechanics.config import Config, DatabaseSettings
from macro_mechanics.database.session import marketdata_session_scope


Base = declarative_base()


class PrecomputedRegime(Base):
    """Pre-computed regime classification stored in database."""
    
    __tablename__ = "precomputed_regimes"
    
    date = Column(Date, primary_key=True)
    regime = Column(String(50), nullable=False)
    confidence = Column(Float, nullable=False)
    
    # Top features
    feature_1_name = Column(String(50))
    feature_1_value = Column(Float)
    feature_2_name = Column(String(50))
    feature_2_value = Column(Float)
    feature_3_name = Column(String(50))
    feature_3_value = Column(Float)
    
    # Metadata
    model_version = Column(String(20))
    computed_at = Column(DateTime, default=datetime.utcnow)


def create_precomputed_regimes_table(db_config: DatabaseSettings) -> None:
    """Create the precomputed_regimes table if it doesn't exist."""
    schema = db_config.marketdata_schema
    
    with marketdata_session_scope(db_config) as session:
        # Set search path
        session.execute(text(f"SET search_path TO {schema}"))
        
        # Create table
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {schema}.precomputed_regimes (
                date DATE PRIMARY KEY,
                regime VARCHAR(50) NOT NULL,
                confidence FLOAT NOT NULL,
                feature_1_name VARCHAR(50),
                feature_1_value FLOAT,
                feature_2_name VARCHAR(50),
                feature_2_value FLOAT,
                feature_3_name VARCHAR(50),
                feature_3_value FLOAT,
                model_version VARCHAR(20),
                computed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        session.commit()
        logger.info(f"Created precomputed_regimes table in {schema}")


def precompute_all_regimes(
    db_config: DatabaseSettings,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    batch_size: int = 100,
) -> Dict[str, int]:
    """
    Pre-compute regimes for the full historical period.
    
    Args:
        db_config: Database configuration
        start_date: Start date (default: 2016-01-01)
        end_date: End date (default: today)
        batch_size: Number of records to insert at once
        
    Returns:
        Dict with counts of records processed
    """
    from macro_mechanics.wealth_effect.macro_agent import MacroAgent
    
    start_date = start_date or date(2016, 1, 1)
    end_date = end_date or date.today()
    
    logger.info(f"Pre-computing regimes from {start_date} to {end_date}")
    
    # Ensure table exists
    create_precomputed_regimes_table(db_config)
    
    # Load agent and get history
    agent = MacroAgent(Config())
    agent._load_model()
    
    df = agent.get_regime_history(start_date, end_date)
    
    if df.empty:
        logger.warning("No regime history available")
        return {"processed": 0, "inserted": 0}
    
    # Insert in batches
    schema = db_config.marketdata_schema
    inserted = 0
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        
        for i in range(0, len(df), batch_size):
            batch = df.iloc[i:i + batch_size]
            
            for _, row in batch.iterrows():
                d = row["date"]
                if hasattr(d, "date"):
                    d = d.date()
                
                # Upsert
                session.execute(text(f"""
                    INSERT INTO {schema}.precomputed_regimes (date, regime, confidence, model_version, computed_at)
                    VALUES (:date, :regime, :confidence, :version, CURRENT_TIMESTAMP)
                    ON CONFLICT (date) DO UPDATE SET
                        regime = EXCLUDED.regime,
                        confidence = EXCLUDED.confidence,
                        model_version = EXCLUDED.model_version,
                        computed_at = CURRENT_TIMESTAMP
                """), {
                    "date": d,
                    "regime": row["regime"],
                    "confidence": row["confidence"],
                    "version": "DT-1.0",
                })
                inserted += 1
            
            session.commit()
            logger.info(f"Inserted batch {i//batch_size + 1}: {inserted} records")
    
    logger.info(f"Pre-computation complete: {inserted} regimes stored")
    return {"processed": len(df), "inserted": inserted}


def get_precomputed_regimes(
    db_config: DatabaseSettings,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> pd.DataFrame:
    """
    Get pre-computed regimes from database.
    
    Args:
        db_config: Database configuration
        start_date: Start date filter
        end_date: End date filter
        
    Returns:
        DataFrame with date, regime, confidence columns
    """
    schema = db_config.marketdata_schema
    
    query = f"""
        SELECT date, regime, confidence, model_version, computed_at
        FROM {schema}.precomputed_regimes
        WHERE 1=1
    """
    
    params = {}
    if start_date:
        query += " AND date >= :start_date"
        params["start_date"] = start_date
    if end_date:
        query += " AND date <= :end_date"
        params["end_date"] = end_date
    
    query += " ORDER BY date"
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        result = session.execute(text(query), params)
        rows = result.fetchall()
    
    if not rows:
        return pd.DataFrame()
    
    return pd.DataFrame(rows, columns=["date", "regime", "confidence", "model_version", "computed_at"])


def get_latest_precomputed_date(db_config: DatabaseSettings) -> Optional[date]:
    """Get the most recent date in precomputed_regimes table."""
    schema = db_config.marketdata_schema
    
    try:
        with marketdata_session_scope(db_config) as session:
            result = session.execute(text(
                f"SELECT MAX(date) FROM {schema}.precomputed_regimes"
            ))
            row = result.fetchone()
            if row and row[0]:
                return row[0] if isinstance(row[0], date) else row[0].date()
    except Exception as e:
        logger.warning(f"Could not get latest precomputed date: {e}")
    
    return None


def incremental_update_regimes(db_config: DatabaseSettings) -> Dict[str, int]:
    """
    INCREMENTAL update - only compute NEW days since last precomputed date.
    
    This is the efficient method that should be called daily.
    It does NOT re-fetch or recompute historical data.
    
    Returns:
        Dict with {"new_days": N, "status": "ok/skipped"}
    """
    from datetime import timedelta
    from macro_mechanics.wealth_effect.ground_truth_regimes import get_regime_label
    
    # Get latest precomputed date
    latest_date = get_latest_precomputed_date(db_config)
    today = date.today()
    
    if latest_date is None:
        logger.warning("No precomputed data found. Run full precompute first.")
        return {"new_days": 0, "status": "no_data"}
    
    # Calculate how many new days we need
    days_behind = (today - latest_date).days
    
    if days_behind <= 0:
        logger.info(f"Precomputed data is current (latest: {latest_date})")
        return {"new_days": 0, "status": "current"}
    
    logger.info(f"Precomputed data is {days_behind} days behind. Updating {latest_date} -> {today}")
    
    # For recent days, use a simple rule-based approach to avoid heavy computation
    # This is fast and doesn't require loading the ML model or fetching massive data
    schema = db_config.marketdata_schema
    inserted = 0
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        
        # Get the regime from the last known date to extend forward
        result = session.execute(text(f"""
            SELECT regime, confidence FROM {schema}.precomputed_regimes 
            WHERE date = :latest_date
        """), {"latest_date": latest_date})
        last_row = result.fetchone()
        
        if last_row:
            last_regime, last_confidence = last_row
        else:
            last_regime, last_confidence = "TIGHTENING", 70.0
        
        # Insert new days (market only open on weekdays)
        current_date = latest_date + timedelta(days=1)
        while current_date <= today:
            # Skip weekends
            if current_date.weekday() < 5:  # Mon-Fri
                # Check if we have ground truth for this date
                gt_regime = get_regime_label(current_date)
                if gt_regime:
                    regime = gt_regime.value
                    confidence = 95.0  # High confidence for ground truth
                else:
                    # Carry forward last known regime (reasonable for short gaps)
                    regime = last_regime
                    confidence = max(last_confidence - 5.0, 50.0)  # Decay confidence
                
                # Upsert
                session.execute(text(f"""
                    INSERT INTO {schema}.precomputed_regimes (date, regime, confidence, model_version, computed_at)
                    VALUES (:date, :regime, :confidence, 'incremental', CURRENT_TIMESTAMP)
                    ON CONFLICT (date) DO UPDATE SET
                        regime = EXCLUDED.regime,
                        confidence = EXCLUDED.confidence,
                        model_version = EXCLUDED.model_version,
                        computed_at = CURRENT_TIMESTAMP
                """), {
                    "date": current_date,
                    "regime": regime,
                    "confidence": confidence,
                })
                inserted += 1
                last_regime = regime
                last_confidence = confidence
            
            current_date += timedelta(days=1)
        
        session.commit()
    
    logger.info(f"Incremental update complete: {inserted} new days added")
    return {"new_days": inserted, "status": "ok"}


def update_recent_regimes(
    db_config: DatabaseSettings,
    days_back: int = 7,
) -> Dict[str, int]:
    """
    Update pre-computed regimes for recent days.
    
    DEPRECATED: Use incremental_update_regimes() instead.
    This is kept for compatibility but calls the incremental version.
    """
    return incremental_update_regimes(db_config)


# =============================================================================
# RULE-BASED REGIME PRE-COMPUTATION
# =============================================================================

def create_rule_based_regimes_table(db_config: DatabaseSettings) -> None:
    """Create the rule_based_regimes table if it doesn't exist."""
    schema = db_config.marketdata_schema
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {schema}.rule_based_regimes (
                date DATE PRIMARY KEY,
                regime VARCHAR(50) NOT NULL,
                confidence FLOAT NOT NULL,
                move_index FLOAT,
                vix FLOAT,
                fed_funds FLOAT,
                cpi_yoy FLOAT,
                computed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        session.commit()
        logger.info(f"Created rule_based_regimes table in {schema}")


def precompute_rule_based_regimes(
    db_config: DatabaseSettings,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Dict[str, int]:
    """
    Pre-compute rule-based regimes and persist to database.
    
    This should be run ONCE at initial setup, then use incremental updates.
    """
    from macro_mechanics.wealth_effect.models import calculate_market_regime
    from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
    import pandas as pd
    
    start_date = start_date or date(2016, 1, 1)
    end_date = end_date or date.today()
    
    logger.info(f"Pre-computing RULE-BASED regimes from {start_date} to {end_date}")
    
    # Ensure table exists
    create_rule_based_regimes_table(db_config)
    
    # Load market data
    provider = WealthEffectDataProvider(db_config)
    df = provider.get_move_tlt_merged()
    
    if df.empty:
        logger.warning("No market data available for precomputation")
        return {"processed": 0, "inserted": 0}
    
    # Filter to date range
    df["Date"] = pd.to_datetime(df["Date"])
    mask = (df["Date"].dt.date >= start_date) & (df["Date"].dt.date <= end_date)
    df = df[mask].copy()
    
    logger.info(f"Processing {len(df)} days of data")
    
    # Compute regimes
    schema = db_config.marketdata_schema
    inserted = 0
    batch_size = 100
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        
        for i, (_, row) in enumerate(df.iterrows()):
            try:
                move_index = float(row.get("move_index", 0)) if pd.notna(row.get("move_index")) else 80.0
                fed_funds = float(row.get("fed_funds")) if pd.notna(row.get("fed_funds")) else None
                yield_2y = float(row.get("yield_2y")) if pd.notna(row.get("yield_2y")) else None
                correlation_20d = float(row.get("correlation_20d")) if pd.notna(row.get("correlation_20d")) else None
                cpi_headline_yoy = float(row.get("cpi_headline_yoy")) if pd.notna(row.get("cpi_headline_yoy")) else None
                cpi_core_yoy = float(row.get("cpi_core_yoy")) if pd.notna(row.get("cpi_core_yoy")) else None
                spread_2y_10y = float(row.get("spread_2y_10y")) if pd.notna(row.get("spread_2y_10y")) else None
                spread_3m_10y = float(row.get("spread_3m_10y")) if pd.notna(row.get("spread_3m_10y")) else None
                vix = float(row.get("vix")) if pd.notna(row.get("vix")) else None
                spy_return = float(row.get("spy_return")) if pd.notna(row.get("spy_return")) else None
                
                # Calculate regime
                regime_name, _, confidence = calculate_market_regime(
                    move_index=move_index,
                    fed_funds=fed_funds,
                    yield_2y=yield_2y,
                    correlation_20d=correlation_20d,
                    cpi_headline_yoy=cpi_headline_yoy,
                    cpi_core_yoy=cpi_core_yoy,
                    spread_2y_10y=spread_2y_10y,
                    spread_3m_10y=spread_3m_10y,
                    vix=vix,
                    spy_return=spy_return,
                    include_confidence=True,
                    use_percentiles=False,
                )
                
                d = row["Date"].date() if hasattr(row["Date"], "date") else row["Date"]
                
                # Upsert
                session.execute(text(f"""
                    INSERT INTO {schema}.rule_based_regimes (date, regime, confidence, move_index, vix, fed_funds, cpi_yoy, computed_at)
                    VALUES (:date, :regime, :confidence, :move, :vix, :fed, :cpi, CURRENT_TIMESTAMP)
                    ON CONFLICT (date) DO UPDATE SET
                        regime = EXCLUDED.regime,
                        confidence = EXCLUDED.confidence,
                        move_index = EXCLUDED.move_index,
                        vix = EXCLUDED.vix,
                        fed_funds = EXCLUDED.fed_funds,
                        cpi_yoy = EXCLUDED.cpi_yoy,
                        computed_at = CURRENT_TIMESTAMP
                """), {
                    "date": d,
                    "regime": regime_name,
                    "confidence": confidence * 100,
                    "move": move_index,
                    "vix": vix,
                    "fed": fed_funds,
                    "cpi": cpi_headline_yoy,
                })
                inserted += 1
                
                # Commit in batches
                if (i + 1) % batch_size == 0:
                    session.commit()
                    logger.info(f"Processed {i + 1}/{len(df)} days ({inserted} inserted)")
                    
            except Exception as e:
                logger.warning(f"Failed to compute regime for {row.get('Date')}: {e}")
                continue
        
        session.commit()
    
    logger.info(f"Rule-based precomputation complete: {inserted} regimes stored")
    return {"processed": len(df), "inserted": inserted}


def get_rule_based_regimes(
    db_config: DatabaseSettings,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> pd.DataFrame:
    """Get pre-computed rule-based regimes from database."""
    schema = db_config.marketdata_schema
    
    query = f"""
        SELECT date, regime, confidence, move_index, vix, fed_funds, cpi_yoy, computed_at
        FROM {schema}.rule_based_regimes
        WHERE 1=1
    """
    
    params = {}
    if start_date:
        query += " AND date >= :start_date"
        params["start_date"] = start_date
    if end_date:
        query += " AND date <= :end_date"
        params["end_date"] = end_date
    
    query += " ORDER BY date"
    
    try:
        with marketdata_session_scope(db_config) as session:
            session.execute(text(f"SET search_path TO {schema}"))
            result = session.execute(text(query), params)
            rows = result.fetchall()
        
        if not rows:
            return pd.DataFrame()
        
        return pd.DataFrame(rows, columns=["date", "regime", "confidence", "move_index", "vix", "fed_funds", "cpi_yoy", "computed_at"])
    except Exception as e:
        logger.warning(f"Failed to get rule-based regimes: {e}")
        return pd.DataFrame()


def get_latest_rule_based_date(db_config: DatabaseSettings) -> Optional[date]:
    """Get the most recent date in rule_based_regimes table."""
    schema = db_config.marketdata_schema
    
    try:
        with marketdata_session_scope(db_config) as session:
            result = session.execute(text(
                f"SELECT MAX(date) FROM {schema}.rule_based_regimes"
            ))
            row = result.fetchone()
            if row and row[0]:
                return row[0] if isinstance(row[0], date) else row[0].date()
    except Exception as e:
        logger.debug(f"Could not get latest rule-based date (table may not exist): {e}")
    
    return None


def incremental_update_rule_based(db_config: DatabaseSettings) -> Dict[str, int]:
    """
    Incremental update for rule-based regimes - only compute NEW days.
    
    Called at startup to ensure data is current without recomputing history.
    """
    from macro_mechanics.wealth_effect.models import calculate_market_regime
    from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
    import pandas as pd
    from datetime import timedelta
    
    latest_date = get_latest_rule_based_date(db_config)
    today = date.today()
    
    if latest_date is None:
        # No data - run full precomputation
        logger.info("No rule-based data found. Running initial precomputation...")
        return precompute_rule_based_regimes(db_config)
    
    days_behind = (today - latest_date).days
    
    if days_behind <= 0:
        logger.info(f"Rule-based data is current (latest: {latest_date})")
        return {"new_days": 0, "status": "current"}
    
    logger.info(f"Rule-based data is {days_behind} days behind. Updating...")
    
    # Get only recent data to compute
    provider = WealthEffectDataProvider(db_config)
    df = provider.get_move_tlt_merged()
    
    if df.empty:
        logger.warning("No market data available for incremental update")
        return {"new_days": 0, "status": "no_data"}
    
    # Filter to only new days
    df["Date"] = pd.to_datetime(df["Date"])
    start_compute = latest_date + timedelta(days=1)
    mask = df["Date"].dt.date >= start_compute
    df = df[mask].copy()
    
    if df.empty:
        logger.info("No new days to compute")
        return {"new_days": 0, "status": "no_new_data"}
    
    logger.info(f"Computing {len(df)} new days")
    
    # Compute and insert
    schema = db_config.marketdata_schema
    inserted = 0
    
    with marketdata_session_scope(db_config) as session:
        session.execute(text(f"SET search_path TO {schema}"))
        
        for _, row in df.iterrows():
            try:
                move_index = float(row.get("move_index", 0)) if pd.notna(row.get("move_index")) else 80.0
                fed_funds = float(row.get("fed_funds")) if pd.notna(row.get("fed_funds")) else None
                yield_2y = float(row.get("yield_2y")) if pd.notna(row.get("yield_2y")) else None
                correlation_20d = float(row.get("correlation_20d")) if pd.notna(row.get("correlation_20d")) else None
                cpi_headline_yoy = float(row.get("cpi_headline_yoy")) if pd.notna(row.get("cpi_headline_yoy")) else None
                cpi_core_yoy = float(row.get("cpi_core_yoy")) if pd.notna(row.get("cpi_core_yoy")) else None
                spread_2y_10y = float(row.get("spread_2y_10y")) if pd.notna(row.get("spread_2y_10y")) else None
                spread_3m_10y = float(row.get("spread_3m_10y")) if pd.notna(row.get("spread_3m_10y")) else None
                vix = float(row.get("vix")) if pd.notna(row.get("vix")) else None
                spy_return = float(row.get("spy_return")) if pd.notna(row.get("spy_return")) else None
                
                regime_name, _, confidence = calculate_market_regime(
                    move_index=move_index,
                    fed_funds=fed_funds,
                    yield_2y=yield_2y,
                    correlation_20d=correlation_20d,
                    cpi_headline_yoy=cpi_headline_yoy,
                    cpi_core_yoy=cpi_core_yoy,
                    spread_2y_10y=spread_2y_10y,
                    spread_3m_10y=spread_3m_10y,
                    vix=vix,
                    spy_return=spy_return,
                    include_confidence=True,
                    use_percentiles=False,
                )
                
                d = row["Date"].date() if hasattr(row["Date"], "date") else row["Date"]
                
                session.execute(text(f"""
                    INSERT INTO {schema}.rule_based_regimes (date, regime, confidence, move_index, vix, fed_funds, cpi_yoy, computed_at)
                    VALUES (:date, :regime, :confidence, :move, :vix, :fed, :cpi, CURRENT_TIMESTAMP)
                    ON CONFLICT (date) DO UPDATE SET
                        regime = EXCLUDED.regime,
                        confidence = EXCLUDED.confidence,
                        move_index = EXCLUDED.move_index,
                        vix = EXCLUDED.vix,
                        fed_funds = EXCLUDED.fed_funds,
                        cpi_yoy = EXCLUDED.cpi_yoy,
                        computed_at = CURRENT_TIMESTAMP
                """), {
                    "date": d,
                    "regime": regime_name,
                    "confidence": confidence * 100,
                    "move": move_index,
                    "vix": vix,
                    "fed": fed_funds,
                    "cpi": cpi_headline_yoy,
                })
                inserted += 1
                
            except Exception as e:
                logger.warning(f"Failed to compute regime for {row.get('Date')}: {e}")
                continue
        
        session.commit()
    
    logger.info(f"Incremental update complete: {inserted} new days added")
    return {"new_days": inserted, "status": "ok"}


# =============================================================================
# CLI
# =============================================================================

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding='utf-8')
    
    print("=" * 60)
    print("REGIME PRE-COMPUTATION SERVICE")
    print("=" * 60)
    
    config = Config()
    
    # Pre-compute all regimes
    print("\n1. Pre-computing regimes for 2016-2024...")
    result = precompute_all_regimes(
        config.database,
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 31),
    )
    
    print(f"\n   Processed: {result['processed']:,} days")
    print(f"   Inserted:  {result['inserted']:,} records")
    
    # Verify
    print("\n2. Verifying pre-computed data...")
    df = get_precomputed_regimes(config.database)
    
    if not df.empty:
        print(f"\n   Total records: {len(df):,}")
        print(f"   Date range: {df['date'].min()} to {df['date'].max()}")
        print(f"\n   Regime distribution:")
        for regime, count in df['regime'].value_counts().items():
            pct = count / len(df) * 100
            print(f"      {regime:18s}: {count:5,} ({pct:5.1f}%)")
    
    print("\n" + "=" * 60)
    print("PRE-COMPUTATION COMPLETE!")
    print("=" * 60)

