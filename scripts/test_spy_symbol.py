"""
Test SPY symbol format and data availability.
Check if SPY has 1-minute data in different years.
"""

import sys
sys.path.insert(0, 'src')

from datetime import datetime
from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.config import Config

def test_spy_symbols():
    """Test different SPY symbol formats."""
    config = Config()
    provider = EODHDDataProvider(config.eodhd.api_key)
    
    # Test dates
    test_dates = [
        (datetime(2004, 2, 10, 9, 30), datetime(2004, 2, 10, 16, 0), "2004"),
        (datetime(2010, 2, 10, 9, 30), datetime(2010, 2, 10, 16, 0), "2010"),
        (datetime(2015, 2, 10, 9, 30), datetime(2015, 2, 10, 16, 0), "2015"),
        (datetime(2020, 2, 10, 9, 30), datetime(2020, 2, 10, 16, 0), "2020"),
    ]
    
    # Symbol formats to test
    symbol_formats = [
        "SPY.US",
        "SPY",
        "SPY.ARCA",  # ARCA exchange
    ]
    
    print("="*70)
    print("TESTING SPY SYMBOL FORMATS AND DATA AVAILABILITY")
    print("="*70)
    print()
    
    for symbol_format in symbol_formats:
        print(f"Testing symbol format: {symbol_format}")
        print("-" * 70)
        
        for test_start, test_end, year in test_dates:
            try:
                df = provider.get_intraday_data(
                    symbol=symbol_format,
                    start_datetime=test_start,
                    end_datetime=test_end,
                    interval='1m'
                )
                
                if df is not None and len(df) > 0:
                    print(f"  [{year}] {symbol_format}: {len(df)} bars - [OK]")
                else:
                    print(f"  [{year}] {symbol_format}: No data")
            except Exception as e:
                print(f"  [{year}] {symbol_format}: Error - {e}")
        
        print()
    
    print("="*70)
    print("RECOMMENDATION")
    print("="*70)
    print("If SPY.US doesn't work, try:")
    print("  1. Check EODHD documentation for correct US ETF format")
    print("  2. Test with a later date (2010+) to see if data exists")
    print("  3. Consider using EOD (end-of-day) data instead for 2004")

if __name__ == "__main__":
    test_spy_symbols()

