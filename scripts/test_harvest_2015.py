"""
Test harvesting data from 2015 baseline start date.
Verify we can successfully fetch and save data.
"""

import sys
sys.path.insert(0, 'src')

from datetime import date
from macro_mechanics.eodhd.data_harvester import EODHDDataHarvester

def test_harvest_2015():
    """Test harvesting a small date range from 2015."""
    
    print("="*70)
    print("TEST HARVEST FROM 2015 BASELINE")
    print("="*70)
    print()
    
    harvester = EODHDDataHarvester()
    
    # Test with SPY - small date range (1 month) to verify it works
    test_symbol = 'SPY'
    start_date = date(2015, 1, 1)
    end_date = date(2015, 1, 31)  # Just January 2015
    
    print(f"Testing: {test_symbol}")
    print(f"Date range: {start_date} to {end_date}")
    print(f"Interval: 1-minute")
    print(f"Chunk size: 120 days")
    print()
    
    try:
        harvester.harvest_intraday_data(
            symbols=[test_symbol],
            start_date=start_date,
            end_date=end_date,
            interval='1m',
            chunk_days=120,
            resume=True,
        )
        print()
        print("="*70)
        print("[OK] Harvest test successful!")
        print("="*70)
        
        # Check database to verify data was saved
        from macro_mechanics.config import Config
        from macro_mechanics.database.session import get_marketdata_engine
        from macro_mechanics.database.models import MARKETDATA_SCHEMA
        from sqlalchemy import text
        import pandas as pd
        
        config = Config()
        engine = get_marketdata_engine(config.database)
        
        query = f"""
            SELECT COUNT(*) as count, MIN(date) as first, MAX(date) as last
            FROM {MARKETDATA_SCHEMA}.eodhd_price_data
            WHERE symbol = :symbol AND bar_size = '1 min'
            AND date >= :start_date AND date <= :end_date
        """
        
        result = pd.read_sql(
            text(query),
            engine,
            params={'symbol': test_symbol, 'start_date': start_date, 'end_date': end_date}
        )
        
        print()
        print("Database Verification:")
        print(f"  Bars saved: {result.iloc[0]['count']}")
        print(f"  Date range: {result.iloc[0]['first']} to {result.iloc[0]['last']}")
        
    except Exception as e:
        print()
        print("="*70)
        print(f"[ERROR] Harvest test failed: {e}")
        print("="*70)
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_harvest_2015()

