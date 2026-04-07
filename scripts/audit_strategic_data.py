"""
Audit Strategic Enhancement Data Availability

Checks what data series we have and what we need to fetch for:
1. CAPE Ratio & Fed Model Spread
2. Net Liquidity (Fed BS, TGA, RRP)
3. VXV/VIX Ratio & Skew Index
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import MacroSeriesValue
from sqlalchemy import func, distinct
from macro_mechanics.wealth_effect.historical_pe import get_extended_cape_data
from macro_mechanics.economic_plumbing.data_provider import EconomicPlumbingDataProvider


def audit_database_series():
    """Check what macro series are in the database."""
    print("=" * 70)
    print("DATABASE AUDIT: MACRO SERIES")
    print("=" * 70)
    
    config = Config()
    
    with marketdata_session_scope(config.database) as session:
        # Check MacroSeriesValue (FRED data)
        series = session.query(
            MacroSeriesValue.series_id,
            func.count(MacroSeriesValue.id).label('count'),
            func.min(MacroSeriesValue.timestamp).label('min_date'),
            func.max(MacroSeriesValue.timestamp).label('max_date')
        ).group_by(MacroSeriesValue.series_id).all()
        
        print(f"\nTotal unique FRED series: {len(series)}")
        print("\nRelevant series for strategic enhancements:")
        
        # Check for liquidity series
        liquidity_series = ['WALCL', 'WDTGAL', 'RRPONTSYD', 'DGS10']
        for s in sorted(series, key=lambda x: x.series_id):
            if any(ls in s.series_id for ls in liquidity_series) or 'LIQUIDITY' in s.series_id.upper():
                print(f"  ✓ {s.series_id}: {s.count:,} values, {s.min_date} to {s.max_date}")
        
        # Check CBOE indices (stored in MacroSeriesValue with source='cboe')
        print("\n" + "=" * 70)
        print("DATABASE AUDIT: CBOE INDICES")
        print("=" * 70)
        
        cboe_series = session.query(
            MacroSeriesValue.series_id,
            func.count(MacroSeriesValue.id).label('count'),
            func.min(MacroSeriesValue.timestamp).label('min_date'),
            func.max(MacroSeriesValue.timestamp).label('max_date')
        ).filter(
            MacroSeriesValue.source == 'cboe'
        ).group_by(MacroSeriesValue.series_id).all()
        
        print(f"\nTotal unique CBOE indices: {len(cboe_series)}")
        print("\nRelevant indices for strategic enhancements:")
        
        strategic_indices = ['VIX_INDEX', 'VIX3M_INDEX', 'VXV_INDEX', 'SKU_INDEX', 'SKEW_INDEX']
        found_indices = []
        for idx in sorted(cboe_series, key=lambda x: x.series_id):
            if any(si in idx.series_id for si in strategic_indices) or 'VIX' in idx.series_id or 'SKEW' in idx.series_id or 'SKU' in idx.series_id:
                print(f"  ✓ {idx.series_id}: {idx.count:,} values, {idx.min_date} to {idx.max_date}")
                found_indices.append(idx.series_id)
        
        missing_indices = [idx for idx in strategic_indices if not any(idx in found for found in found_indices)]
        if missing_indices:
            print(f"\n  ✗ Missing indices: {', '.join(missing_indices)}")
        
        return {
            'fred_series': {s.series_id: {'count': s.count, 'min': s.min_date, 'max': s.max_date} for s in series},
            'cboe_indices': {idx.series_id: {'count': idx.count, 'min': idx.min_date, 'max': idx.max_date} for idx in cboe_series},
            'missing_indices': missing_indices,
        }


def check_cape_data():
    """Check if CAPE data is available."""
    print("\n" + "=" * 70)
    print("CAPE RATIO DATA CHECK")
    print("=" * 70)
    
    try:
        cape_df = get_extended_cape_data(
            start_date=datetime(2016, 1, 1, tzinfo=timezone.utc),
            end_date=datetime.now(timezone.utc),
        )
        
        if not cape_df.empty:
            print(f"\n✓ CAPE data available: {len(cape_df)} months")
            print(f"  Date range: {cape_df['date'].min()} to {cape_df['date'].max()}")
            print(f"  Latest CAPE: {cape_df['pe10'].iloc[-1]:.2f}")
            print(f"  Has 10Y yield: {'rate_gs10' in cape_df.columns}")
            return True
        else:
            print("\n✗ No CAPE data available")
            return False
    except Exception as e:
        print(f"\n✗ Error fetching CAPE data: {e}")
        return False


def check_liquidity_data():
    """Check if liquidity data is available."""
    print("\n" + "=" * 70)
    print("LIQUIDITY DATA CHECK")
    print("=" * 70)
    
    config = Config()
    provider = EconomicPlumbingDataProvider(config.database)
    
    try:
        liq_df = provider.get_liquidity_data(
            start_date=datetime(2016, 1, 1, tzinfo=timezone.utc),
            end_date=datetime.now(timezone.utc),
        )
        
        if not liq_df.empty:
            print(f"\n✓ Liquidity data available: {len(liq_df)} data points")
            print(f"  Date range: {liq_df['timestamp'].min()} to {liq_df['timestamp'].max()}")
            
            required_cols = ['net_liquidity', 'fed_balance_sheet', 'tga', 'reverse_repo']
            available_cols = [col for col in required_cols if col in liq_df.columns]
            missing_cols = [col for col in required_cols if col not in liq_df.columns]
            
            print(f"\n  Available columns: {', '.join(available_cols)}")
            if missing_cols:
                print(f"  ✗ Missing columns: {', '.join(missing_cols)}")
            
            # Check for 4W ROC
            if 'net_liquidity' in liq_df.columns:
                liq_df = liq_df.sort_values('timestamp')
                liq_df['net_liquidity_4w_roc'] = liq_df['net_liquidity'].pct_change(periods=20) * 100
                print(f"  ✓ Can calculate 4W ROC (20-day periods)")
            
            return True
        else:
            print("\n✗ No liquidity data available")
            return False
    except Exception as e:
        print(f"\n✗ Error fetching liquidity data: {e}")
        import traceback
        traceback.print_exc()
        return False


def generate_data_gap_report():
    """Generate comprehensive report of what we have and what we need."""
    print("\n" + "=" * 70)
    print("STRATEGIC ENHANCEMENT DATA GAP ANALYSIS")
    print("=" * 70)
    
    # Task 1: Valuation Gravity
    print("\n1. VALUATION GRAVITY (Task 1):")
    print("   Required: CAPE Ratio, Fed Model Spread (Earnings Yield - 10Y Yield)")
    cape_available = check_cape_data()
    
    # Task 2: Liquidity Velocity
    print("\n2. LIQUIDITY VELOCITY (Task 2):")
    print("   Required: Net Liquidity, Fed Balance Sheet, TGA, RRP, 4W ROC")
    liq_available = check_liquidity_data()
    
    # Task 3: Volatility Surface
    print("\n3. VOLATILITY SURFACE (Task 3):")
    print("   Required: VXV/VIX Ratio (VIX3M/VIX), Skew Index")
    db_audit = audit_database_series()
    
    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    
    status = {
        "CAPE Ratio": "✓ Available" if cape_available else "✗ Need to fetch",
        "Fed Model Spread": "✓ Can calculate" if cape_available else "✗ Need CAPE first",
        "Net Liquidity": "✓ Available" if liq_available else "✗ Need to fetch",
        "Fed Balance Sheet": "✓ Available" if liq_available else "✗ Need to fetch",
        "TGA": "✓ Available" if liq_available else "✗ Need to fetch",
        "RRP": "✓ Available" if liq_available else "✗ Need to fetch",
        "VIX": "✓ Available" if any('VIX_INDEX' in idx for idx in db_audit['cboe_indices']) else "✗ Need to fetch",
        "VIX3M (VXV)": "✓ Available" if any('VIX3M' in idx for idx in db_audit['cboe_indices']) else "✗ Need to fetch",
        "Skew Index": "✓ Available" if any('SKEW' in idx or 'SKU' in idx for idx in db_audit['cboe_indices']) else "✗ Need to fetch",
    }
    
    for item, stat in status.items():
        print(f"  {stat} - {item}")
    
    # Action items
    print("\n" + "=" * 70)
    print("ACTION ITEMS")
    print("=" * 70)
    
    actions = []
    if not cape_available:
        actions.append("1. Fetch CAPE data (Shiller + multpl.com)")
    if not liq_available:
        actions.append("2. Fetch liquidity data (FRED: WALCL, WDTGAL, RRPONTSYD)")
    if not any('VIX3M' in idx for idx in db_audit['cboe_indices']):
        actions.append("3. Fetch VIX3M index data (CBOE)")
    if not any('SKEW' in idx or 'SKU' in idx for idx in db_audit['cboe_indices']):
        actions.append("4. Fetch Skew Index data (CBOE)")
    
    if actions:
        for action in actions:
            print(f"  {action}")
    else:
        print("  ✓ All required data is available!")
    
    return status, actions


if __name__ == "__main__":
    status, actions = generate_data_gap_report()
    print("\n" + "=" * 70)

