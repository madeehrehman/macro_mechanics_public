"""Test script to check latest data availability for Liquidity Map."""

import sys
from datetime import date, datetime
from pathlib import Path
import pandas as pd

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from macro_mechanics.wealth_effect.regime_precompute import get_rule_based_regimes
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

def check_latest_data():
    """Check latest dates for MOVE, TLT, SPY, and regime data."""
    config = Config()
    
    print("=" * 60)
    print("LIQUIDITY MAP DATA AVAILABILITY CHECK")
    print("=" * 60)
    print()
    
    # Check market data (MOVE/TLT/SPY)
    print("Market Data (MOVE/TLT/SPY):")
    print("-" * 60)
    provider = WealthEffectDataProvider(config.database)
    market_df = provider.get_move_tlt_merged()
    
    if market_df is not None and not market_df.empty:
        market_df["Date"] = market_df["Date"].apply(
            lambda x: x.date() if isinstance(x, datetime) else x
        )
        latest_market = market_df["Date"].max()
        earliest_market = market_df["Date"].min()
        total_days = len(market_df)
        
        print(f"  [OK] Data available: {total_days} days")
        print(f"  Date range: {earliest_market} to {latest_market}")
        print(f"  Latest date: {latest_market}")
        
        # Check last 10 days
        print(f"\n  Last 10 days:")
        market_df_sorted = market_df.sort_values("Date", ascending=False).head(10)
        for _, row in market_df_sorted.iterrows():
            move = row.get("move_index")
            tlt = row.get("tlt_close")
            spy = row.get("spy_close")
            move_str = f"{move:.1f}" if move is not None and not pd.isna(move) else "N/A"
            tlt_str = f"${tlt:.2f}" if tlt is not None and not pd.isna(tlt) else "N/A"
            spy_str = f"${spy:.2f}" if spy is not None and not pd.isna(spy) else "N/A"
            print(f"    {row['Date']}: MOVE={move_str}, TLT={tlt_str}, SPY={spy_str}")
    else:
        print("  [ERROR] No market data available")
    
    print()
    
    # Check regime data
    print("Pre-computed Regimes:")
    print("-" * 60)
    regimes_df = get_rule_based_regimes(config.database)
    
    if regimes_df is not None and not regimes_df.empty:
        regimes_df["date"] = regimes_df["date"].apply(
            lambda x: x.date() if isinstance(x, datetime) else x
        )
        latest_regime = regimes_df["date"].max()
        earliest_regime = regimes_df["date"].min()
        total_regimes = len(regimes_df)
        
        print(f"  [OK] Regimes available: {total_regimes} days")
        print(f"  Date range: {earliest_regime} to {latest_regime}")
        print(f"  Latest regime date: {latest_regime}")
        
        # Check last 10 days
        print(f"\n  Last 10 regime classifications:")
        regimes_df_sorted = regimes_df.sort_values("date", ascending=False).head(10)
        for _, row in regimes_df_sorted.iterrows():
            move_val = row.get('move_index')
            vix_val = row.get('vix')
            move_str = f"{move_val:.1f}" if move_val and not pd.isna(move_val) else "N/A"
            vix_str = f"{vix_val:.2f}" if vix_val and not pd.isna(vix_val) else "N/A"
            print(f"    {row['date']}: {row['regime']} (conf={row['confidence']:.1f}%, MOVE={move_str}, VIX={vix_str})")
    else:
        print("  [ERROR] No regime data available")
    
    print()
    
    # Check database directly for latest dates
    print("Database Direct Check:")
    print("-" * 60)
    
    with marketdata_session_scope(config.database) as session:
        session.execute(text(f"SET search_path TO {config.database.marketdata_schema}"))
        
        # Check MOVE data
        result = session.execute(text("""
            SELECT MAX(DATE(timestamp)) as latest_date, COUNT(*) as count
            FROM macro_series_values
            WHERE series_id = 'MOVE'
        """))
        move_row = result.fetchone()
        if move_row and move_row[0]:
            print(f"  MOVE Index: Latest = {move_row[0]}, Total records = {move_row[1]}")
        else:
            print(f"  MOVE Index: [ERROR] No data")
        
        # Check TLT data
        result = session.execute(text("""
            SELECT MAX(date) as latest_date, COUNT(*) as count
            FROM ibkr_price_data
            WHERE symbol = 'TLT'
        """))
        tlt_row = result.fetchone()
        if tlt_row and tlt_row[0]:
            print(f"  TLT (IBKR): Latest = {tlt_row[0]}, Total records = {tlt_row[1]}")
        else:
            print(f"  TLT (IBKR): [ERROR] No data")
        
        # Check TLT from EODHD
        result = session.execute(text("""
            SELECT MAX(DATE(date)) as latest_date, COUNT(*) as count
            FROM eodhd_price_data
            WHERE symbol = 'TLT' AND bar_size = '1 day'
        """))
        tlt_eodhd_row = result.fetchone()
        if tlt_eodhd_row and tlt_eodhd_row[0]:
            print(f"  TLT (EODHD): Latest = {tlt_eodhd_row[0]}, Total records = {tlt_eodhd_row[1]}")
        else:
            print(f"  TLT (EODHD): [ERROR] No data")
        
        # Check SPY data
        result = session.execute(text("""
            SELECT MAX(date) as latest_date, COUNT(*) as count
            FROM ibkr_price_data
            WHERE symbol = 'SPY'
        """))
        spy_row = result.fetchone()
        if spy_row and spy_row[0]:
            print(f"  SPY (IBKR): Latest = {spy_row[0]}, Total records = {spy_row[1]}")
        else:
            print(f"  SPY (IBKR): [ERROR] No data")
        
        # Check rule_based_regimes table
        result = session.execute(text("""
            SELECT MAX(date) as latest_date, COUNT(*) as count
            FROM rule_based_regimes
        """))
        regime_row = result.fetchone()
        if regime_row and regime_row[0]:
            print(f"  rule_based_regimes: Latest = {regime_row[0]}, Total records = {regime_row[1]}")
        else:
            print(f"  rule_based_regimes: [ERROR] No data")
    
    print()
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    today = date.today()
    print(f"Today's date: {today}")
    
    if market_df is not None and not market_df.empty:
        days_behind = (today - latest_market).days
        if days_behind > 0:
            print(f"[WARNING] Market data is {days_behind} days behind (latest: {latest_market})")
        else:
            print(f"[OK] Market data is up to date")
    
    if regimes_df is not None and not regimes_df.empty:
        days_behind = (today - latest_regime).days
        if days_behind > 0:
            print(f"[WARNING] Regime data is {days_behind} days behind (latest: {latest_regime})")
        else:
            print(f"[OK] Regime data is up to date")

if __name__ == "__main__":
    check_latest_data()

