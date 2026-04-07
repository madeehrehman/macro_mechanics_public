"""Check and fetch missing data for Dec 27-31, 2025."""

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text
import pandas as pd

def check_missing_dates():
    """Check which dates are missing from Dec 25 to Dec 31."""
    config = Config()
    
    print("=" * 60)
    print("CHECKING MISSING DATA: Dec 25-31, 2025")
    print("=" * 60)
    print()
    
    # Expected trading days (excluding weekends)
    expected_dates = [
        date(2025, 12, 25),  # Thursday (Christmas - market closed)
        date(2025, 12, 26),  # Friday
        date(2025, 12, 27),  # Saturday (weekend)
        date(2025, 12, 28),  # Sunday (weekend)
        date(2025, 12, 29),  # Monday
        date(2025, 12, 30),  # Tuesday
        date(2025, 12, 31),  # Wednesday
    ]
    
    # Filter to trading days (exclude weekends and holidays)
    trading_days = [d for d in expected_dates if d.weekday() < 5]  # Mon-Fri
    # Dec 25 is Christmas (market closed), Dec 26 is Friday (should be open)
    trading_days = [d for d in trading_days if d != date(2025, 12, 25)]
    
    print(f"Expected trading days: {[str(d) for d in trading_days]}")
    print()
    
    # Check MOVE data
    print("MOVE Index Data:")
    print("-" * 60)
    with marketdata_session_scope(config.database) as session:
        session.execute(text(f"SET search_path TO {config.database.marketdata_schema}"))
        
        for d in trading_days:
            result = session.execute(text("""
                SELECT timestamp, value
                FROM macro_series_values
                WHERE series_id = 'MOVE' AND DATE(timestamp) = :date
            """), {"date": d})
            row = result.fetchone()
            if row:
                print(f"  {d}: MOVE = {row[1]:.1f}")
            else:
                print(f"  {d}: [MISSING]")
    
    print()
    
    # Check TLT data
    print("TLT Price Data:")
    print("-" * 60)
    with marketdata_session_scope(config.database) as session:
        session.execute(text(f"SET search_path TO {config.database.marketdata_schema}"))
        
        for d in trading_days:
            result = session.execute(text("""
                SELECT date, close
                FROM ibkr_price_data
                WHERE symbol = 'TLT' AND DATE(date) = :date
            """), {"date": d})
            row = result.fetchone()
            if row:
                print(f"  {d}: TLT = ${row[1]:.2f}")
            else:
                print(f"  {d}: [MISSING]")
    
    print()
    
    # Check SPY data
    print("SPY Price Data:")
    print("-" * 60)
    with marketdata_session_scope(config.database) as session:
        session.execute(text(f"SET search_path TO {config.database.marketdata_schema}"))
        
        for d in trading_days:
            result = session.execute(text("""
                SELECT date, close
                FROM ibkr_price_data
                WHERE symbol = 'SPY' AND DATE(date) = :date
            """), {"date": d})
            row = result.fetchone()
            if row:
                print(f"  {d}: SPY = ${row[1]:.2f}")
            else:
                print(f"  {d}: [MISSING]")
    
    print()
    
    # Check regime data
    print("Regime Classifications:")
    print("-" * 60)
    with marketdata_session_scope(config.database) as session:
        session.execute(text(f"SET search_path TO {config.database.marketdata_schema}"))
        
        for d in trading_days:
            result = session.execute(text("""
                SELECT date, regime, confidence
                FROM rule_based_regimes
                WHERE date = :date
            """), {"date": d})
            row = result.fetchone()
            if row:
                print(f"  {d}: {row[1]} (conf={row[2]:.1f}%)")
            else:
                print(f"  {d}: [MISSING]")
    
    print()
    print("=" * 60)
    print("DATA SOURCES & RECOMMENDATION")
    print("=" * 60)
    print("Data Sources:")
    print("  - MOVE Index: yfinance (Yahoo Finance) -> MacroSeriesValue table")
    print("  - TLT/SPY/VIX: IBKR -> ibkr_price_data table")
    print()
    print("To fetch missing data:")
    print("  1. MOVE Index (yfinance):")
    print("     python -m macro_mechanics.data_ingestion.unified_fetcher")
    print("     OR")
    print("     from macro_mechanics.wealth_effect.populate_market_data import populate_market_data_to_db")
    print("     populate_market_data_to_db(config.database, period='30d')")
    print()
    print("  2. TLT/SPY/VIX (IBKR):")
    print("     python -m macro_mechanics.ibkr.data_harvester --update")
    print()
    print("  3. Regime Update (auto-runs on API startup, or manually):")
    print("     from macro_mechanics.wealth_effect.regime_precompute import incremental_update_rule_based")
    print("     incremental_update_rule_based(config.database)")

if __name__ == "__main__":
    check_missing_dates()

