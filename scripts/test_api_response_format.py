"""
Test API response format to understand why we're not getting data.
"""

import sys
sys.path.insert(0, 'src')

from datetime import datetime
from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.config import Config
import json

def test_response():
    """Test API response format."""
    config = Config()
    provider = EODHDDataProvider(config.eodhd.api_key)
    
    # Test with 2024 (we know this works)
    print("Testing 2024 (known working date)...")
    test_start = datetime(2024, 1, 2, 9, 30)
    test_end = datetime(2024, 1, 2, 16, 0)
    
    df = provider.get_intraday_data('SPY.US', test_start, test_end, interval='5m')
    print(f"2024 result: {df is not None}, rows: {len(df) if df is not None else 0}")
    if df is not None and len(df) > 0:
        print(f"  First date: {df['date'].min()}")
        print(f"  Columns: {df.columns.tolist()}")
        print(f"  Sample row:\n{df.head(1)}")
    
    print("\n" + "="*70)
    print("Testing 2002 (should have data but not returning)...")
    
    # Test with 2002
    test_start = datetime(2002, 7, 22, 9, 30)  # TLT launch date
    test_end = datetime(2002, 7, 22, 16, 0)
    
    # Make direct API call to see raw response
    endpoint = "/intraday/TLT.US"
    from_timestamp = int(test_start.timestamp())
    to_timestamp = int(test_end.timestamp())
    
    import requests
    url = f"https://eodhistoricaldata.com/api{endpoint}"
    params = {
        'api_token': config.eodhd.api_key,
        'interval': '5m',
        'from': from_timestamp,
        'to': to_timestamp,
        'fmt': 'json',
    }
    
    print(f"Request: {url}")
    print(f"Params: from={from_timestamp} ({test_start}), to={to_timestamp} ({test_end})")
    
    response = requests.get(url, params=params, timeout=30)
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"Response type: {type(data)}")
        if isinstance(data, list):
            print(f"Response length: {len(data)}")
            if len(data) > 0:
                print(f"First item: {json.dumps(data[0], indent=2, default=str)}")
            else:
                print("Empty list - no data for this date")
        else:
            print(f"Response: {json.dumps(data, indent=2, default=str)[:500]}")
    else:
        print(f"Error: {response.text[:200]}")

if __name__ == "__main__":
    test_response()

