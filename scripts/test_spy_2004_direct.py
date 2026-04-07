"""
Test SPY 2004 data using direct API call to verify format.
"""

import requests
from datetime import datetime

API_KEY = "6955dd1f6655f0.98131939"
BASE_URL = "https://eodhd.com/api/intraday"

def test_direct_api_call():
    """Test direct API call with different formats."""
    
    # Test dates for 2004
    from_timestamp = int(datetime(2004, 2, 10, 9, 30).timestamp())
    to_timestamp = int(datetime(2004, 2, 10, 16, 0).timestamp())
    
    print("="*70)
    print("TESTING DIRECT EODHD API CALL FOR SPY (2004)")
    print("="*70)
    print()
    print(f"From timestamp: {from_timestamp} ({datetime.fromtimestamp(from_timestamp)})")
    print(f"To timestamp: {to_timestamp} ({datetime.fromtimestamp(to_timestamp)})")
    print()
    
    # Test different symbol formats
    symbol_formats = [
        "SPY.US",
        "SPY",
    ]
    
    for symbol in symbol_formats:
        print(f"Testing: {symbol}")
        print("-" * 70)
        
        # Method 1: With from/to timestamps
        url1 = f"{BASE_URL}/{symbol}"
        params1 = {
            'api_token': API_KEY,
            'interval': '1m',
            'from': from_timestamp,
            'to': to_timestamp,
            'fmt': 'json'
        }
        
        print(f"URL: {url1}")
        print(f"Params: {params1}")
        
        try:
            response = requests.get(url1, params=params1, timeout=30)
            print(f"Status Code: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list) and len(data) > 0:
                    print(f"[OK] Got {len(data)} bars")
                    print(f"First bar: {data[0]}")
                    print(f"Last bar: {data[-1]}")
                elif isinstance(data, dict):
                    print(f"Response (dict): {data}")
                    if 'data' in data:
                        print(f"Data array length: {len(data.get('data', []))}")
                else:
                    print(f"[NO DATA] Response: {data}")
            else:
                print(f"[ERROR] Status {response.status_code}: {response.text[:200]}")
        except Exception as e:
            print(f"[ERROR] Exception: {e}")
        
        print()
        
        # Method 2: Without from/to (should get last 120 days, but we want 2004)
        # Skip this for 2004 since we need specific dates
        
    print("="*70)
    print("RECOMMENDATION")
    print("="*70)
    print("If no data for 2004, possible reasons:")
    print("1. SPY data might not be available for that specific date")
    print("2. Try a different date in 2004 (e.g., later in the year)")
    print("3. Check if SPY was actively traded on that date")
    print("4. Verify the symbol format is correct for 2004")

if __name__ == "__main__":
    test_direct_api_call()

