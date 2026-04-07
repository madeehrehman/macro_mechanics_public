"""
Test EOD (end-of-day) endpoint for historical data availability.
"""

import sys
sys.path.insert(0, 'src')

from datetime import date
from macro_mechanics.config import Config
import requests
import pandas as pd

def test_eod_endpoint(symbol, start_date, end_date):
    """Test EOD endpoint for historical data."""
    config = Config()
    
    url = f"https://eodhistoricaldata.com/api/eod/{symbol}"
    params = {
        'api_token': config.eodhd.api_key,
        'from': start_date.strftime('%Y-%m-%d'),
        'to': end_date.strftime('%Y-%m-%d'),
        'period': 'd',  # daily
        'fmt': 'json',
    }
    
    response = requests.get(url, params=params, timeout=30)
    
    if response.status_code == 200:
        data = response.json()
        if isinstance(data, list) and len(data) > 0:
            df = pd.DataFrame(data)
            return True, df
        else:
            return False, None
    else:
        print(f"Error {response.status_code}: {response.text[:200]}")
        return False, None

print("="*70)
print("TESTING EOD (END-OF-DAY) ENDPOINT")
print("="*70)
print("Testing historical data availability (2000-2024)...")
print()

# Test SPY and TLT
test_symbols = ['SPY.US', 'TLT.US']
test_dates = [
    (date(2000, 1, 1), date(2000, 1, 31)),  # Jan 2000
    (date(2002, 7, 1), date(2002, 7, 31)),  # July 2002 (TLT launch)
    (date(2010, 1, 1), date(2010, 1, 31)),  # Jan 2010
    (date(2020, 1, 1), date(2020, 1, 31)),  # Jan 2020
]

for symbol in test_symbols:
    print(f"{symbol}:")
    for start, end in test_dates:
        available, df = test_eod_endpoint(symbol, start, end)
        if available:
            print(f"  {start.year}-{start.month:02d}: [OK] {len(df)} days available")
            print(f"    Date range: {df['date'].min()} to {df['date'].max()}")
        else:
            print(f"  {start.year}-{start.month:02d}: [NO DATA]")
    print()

print("="*70)
print("CONCLUSION")
print("="*70)
print("If EOD endpoint has historical data, we can:")
print("1. Use EOD endpoint for 2000-2023 (daily bars)")
print("2. Use intraday endpoint for 2024+ (5-minute bars)")
print("3. Aggregate intraday to daily when available")
print("="*70)

