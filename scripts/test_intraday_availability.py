"""
Test when intraday data becomes available - test recent years.
"""

import sys
sys.path.insert(0, 'src')

from datetime import datetime
from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.config import Config

def test_year(symbol, year, month=1, day=2):
    """Test if data exists for a specific date."""
    provider = EODHDDataProvider(Config().eodhd.api_key)
    
    test_start = datetime(year, month, day, 9, 30)
    test_end = datetime(year, month, day, 16, 0)
    
    df = provider.get_intraday_data(symbol, test_start, test_end, interval='5m')
    
    if df is not None and len(df) > 0:
        return True, df['date'].min()
    return False, None

# Test critical tickers with recent dates
TICKERS = ['SPY.US', 'TLT.US']

print("="*70)
print("TESTING INTRADAY DATA AVAILABILITY")
print("="*70)
print("Testing years 2015-2024 to find when data starts...")
print()

for symbol in TICKERS:
    print(f"{symbol}:")
    found_any = False
    for year in range(2024, 2014, -1):  # Test backwards from 2024
        available, first_date = test_year(symbol, year)
        if available:
            print(f"  {year}: [OK] Available - First bar: {first_date}")
            found_any = True
        else:
            if found_any:
                print(f"  {year}: [NO DATA]")
    
    if not found_any:
        print(f"  No data found in 2015-2024")
    print()

print("="*70)
print("NOTE: EODHD intraday data may only be available for recent years.")
print("For historical data (2000-2010), we may need to use EOD (end-of-day) endpoint.")
print("="*70)
