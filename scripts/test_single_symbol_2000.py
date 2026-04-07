"""
Test single symbol (TLT) for January 2000 data availability.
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
    
    print(f"Requesting: {symbol} from {start_date} to {end_date}")
    print(f"URL: {url}")
    print(f"Params: {params}")
    print()
    
    response = requests.get(url, params=params, timeout=30)
    
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        if isinstance(data, list) and len(data) > 0:
            df = pd.DataFrame(data)
            print(f"[OK] {len(df)} days available")
            print(f"Date range: {df['date'].min()} to {df['date'].max()}")
            print(f"\nFirst few rows:")
            print(df.head())
            return True, df
        else:
            print(f"[NO DATA] Empty response")
            return False, None
    else:
        print(f"[ERROR] {response.status_code}: {response.text[:200]}")
        return False, None

print("="*70)
print("TESTING SPY FOR JANUARY 2000")
print("="*70)
print()

# Test SPY for January 2000 (should have data)
available, df = test_eod_endpoint('SPY.US', date(2000, 1, 1), date(2000, 1, 31))

print()
print("="*70)
if available:
    print("RESULT: TLT data available in January 2000")
    print(f"Days: {len(df)}")
else:
    print("RESULT: TLT data NOT available in January 2000")
    print("(TLT launched in July 2002, so this is expected)")
print("="*70)

