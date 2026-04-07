"""Verify that training data (MOVE, VIX, SPY, TLT) is available in database."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from macro_mechanics.config import Config
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import func as sql_func

def verify_training_data():
    """Check what market data exists in the database."""
    config = Config()
    
    print("=" * 80)
    print("Verifying Training Data in Database")
    print("=" * 80)
    print()
    
    # Check both formats (unified fetcher uses _CLOSE suffix, data provider uses simple names)
    series_to_check = {
        "MOVE": ["MOVE", "^MOVE_CLOSE", "MOVE_CLOSE"],
        "VIX": ["VIX", "^VIX_CLOSE", "VIX_CLOSE"],
        "SPY": ["SPY", "SPY_CLOSE"],
        "TLT": ["TLT", "TLT_CLOSE"],
    }
    
    with marketdata_session_scope(config.database) as session:
        for name, possible_ids in series_to_check.items():
            found = False
            for series_id in possible_ids:
                count = session.query(MacroSeriesValue).filter(
                    MacroSeriesValue.series_id == series_id
                ).count()
                
                if count > 0:
                    # Get date range
                    min_max = session.query(
                        sql_func.min(MacroSeriesValue.timestamp),
                        sql_func.max(MacroSeriesValue.timestamp)
                    ).filter(
                        MacroSeriesValue.series_id == series_id
                    ).first()
                    
                    if min_max and min_max[0] and min_max[1]:
                        min_date = min_max[0]
                        max_date = min_max[1]
                        print(f"[OK] {name}: {count} records (series_id: {series_id})")
                        print(f"     Date range: {min_date.date()} to {max_date.date()}")
                        found = True
                        break
            
            if not found:
                print(f"[MISSING] {name}: No data found (checked: {', '.join(possible_ids)})")
    
    print()
    print("=" * 80)
    print()
    
    # Check if data provider can access it
    print("Testing Data Provider Access...")
    print("-" * 80)
    
    from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
    
    provider = WealthEffectDataProvider(config.database)
    
    # Test each function
    tests = [
        ("MOVE", provider.get_move_index),
        ("VIX", provider.get_vix_index),
        ("SPY", provider.get_spy_data),
        ("TLT", provider.get_tlt_data),
    ]
    
    for name, func in tests:
        try:
            df = func(period="5y")
            if df is not None and not df.empty:
                print(f"[OK] {name}: {len(df)} rows available via data provider")
                print(f"     Date range: {df['Date'].min()} to {df['Date'].max()}")
            else:
                print(f"[EMPTY] {name}: Data provider returned empty/None")
        except Exception as e:
            print(f"[ERROR] {name}: {type(e).__name__}: {e}")
    
    print()
    print("=" * 80)

if __name__ == "__main__":
    verify_training_data()

