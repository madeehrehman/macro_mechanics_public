"""
Test 120-day fetch for 1-minute intraday data (2004).
Verify fetching and database persistence.
"""

import sys
sys.path.insert(0, 'src')

from datetime import date, datetime
from macro_mechanics.eodhd.data_harvester import EODHDDataHarvester
from macro_mechanics.config import Config
from macro_mechanics.database.session import get_marketdata_engine
from macro_mechanics.database.models import MARKETDATA_SCHEMA
from sqlalchemy import text
import pandas as pd

def test_120day_fetch():
    """Test fetching 120 days of 1-minute data and verify DB persistence."""
    print("="*70)
    print("TEST: 120-DAY FETCH AND DATABASE PERSISTENCE")
    print("="*70)
    print()
    
    # Test with TLT for 120 days starting Jan 1, 2004
    test_symbol = 'TLT'
    start_date = date(2004, 1, 1)
    end_date = date(2004, 4, 30)  # ~120 days (Jan + Feb + Mar + Apr)
    
    print(f"Symbol: {test_symbol}")
    print(f"Date range: {start_date} to {end_date}")
    print(f"Interval: 1-minute")
    print(f"Expected: ~120 days of data")
    print()
    
    # Initialize harvester
    harvester = EODHDDataHarvester()
    
    # Fetch data
    print("Step 1: Fetching data...")
    print("-" * 70)
    harvester.harvest_intraday_data(
        symbols=[test_symbol],
        start_date=start_date,
        end_date=end_date,
        interval='1m',
        chunk_days=120,  # Single 120-day chunk
        resume=False,  # Don't resume, start fresh for test
    )
    print()
    
    # Verify in database
    print("Step 2: Verifying database persistence...")
    print("-" * 70)
    
    config = Config()
    engine = get_marketdata_engine(config.database)
    
    query = f"""
        SELECT 
            COUNT(*) as total_bars,
            MIN(date) as first_bar,
            MAX(date) as last_bar,
            COUNT(DISTINCT date::date) as trading_days
        FROM {MARKETDATA_SCHEMA}.eodhd_price_data
        WHERE symbol = :symbol 
        AND bar_size = '1 min'
        AND date >= :start_date
        AND date <= :end_date
    """
    
    result = pd.read_sql(
        text(query), 
        engine, 
        params={
            'symbol': test_symbol,
            'start_date': datetime.combine(start_date, datetime.min.time()),
            'end_date': datetime.combine(end_date, datetime.max.time()),
        }
    )
    
    if len(result) > 0:
        row = result.iloc[0]
        total_bars = row['total_bars']
        first_bar = row['first_bar']
        last_bar = row['last_bar']
        trading_days = row['trading_days']
        
        print(f"[OK] Data found in database!")
        print(f"   Total bars: {total_bars:,}")
        print(f"   First bar: {first_bar}")
        print(f"   Last bar:  {last_bar}")
        print(f"   Trading days: {trading_days}")
        print()
        
        # Show sample data
        print("Step 3: Sample data from database...")
        print("-" * 70)
        
        sample_query = f"""
            SELECT date, open, high, low, close, volume
            FROM {MARKETDATA_SCHEMA}.eodhd_price_data
            WHERE symbol = :symbol 
            AND bar_size = '1 min'
            AND date >= :start_date
            AND date <= :end_date
            ORDER BY date
            LIMIT 10
        """
        
        sample = pd.read_sql(
            text(sample_query),
            engine,
            params={
                'symbol': test_symbol,
                'start_date': datetime.combine(start_date, datetime.min.time()),
                'end_date': datetime.combine(end_date, datetime.max.time()),
            }
        )
        
        print("First 10 bars:")
        print(sample.to_string(index=False))
        print()
        
        # Show last 10 bars
        last_query = f"""
            SELECT date, open, high, low, close, volume
            FROM {MARKETDATA_SCHEMA}.eodhd_price_data
            WHERE symbol = :symbol 
            AND bar_size = '1 min'
            AND date >= :start_date
            AND date <= :end_date
            ORDER BY date DESC
            LIMIT 10
        """
        
        last_sample = pd.read_sql(
            text(last_query),
            engine,
            params={
                'symbol': test_symbol,
                'start_date': datetime.combine(start_date, datetime.min.time()),
                'end_date': datetime.combine(end_date, datetime.max.time()),
            }
        )
        
        print("Last 10 bars:")
        print(last_sample.to_string(index=False))
        print()
        
        # Calculate expected vs actual
        print("Step 4: Data quality check...")
        print("-" * 70)
        
        # Expected: ~390 bars per trading day (6.5 hours * 60 minutes)
        # ~120 trading days = ~46,800 bars
        expected_bars_per_day = 390
        expected_total = trading_days * expected_bars_per_day
        
        print(f"Expected bars: ~{expected_total:,} ({trading_days} days × {expected_bars_per_day} bars/day)")
        print(f"Actual bars:   {total_bars:,}")
        print(f"Coverage:      {total_bars / expected_total * 100:.1f}%")
        print()
        
        if total_bars > 0:
            print("[OK] Test PASSED - Data fetched and persisted successfully!")
            return True
        else:
            print("[FAIL] Test FAILED - No data in database")
            return False
    else:
        print("[FAIL] No data found in database")
        return False


if __name__ == "__main__":
    success = test_120day_fetch()
    sys.exit(0 if success else 1)

