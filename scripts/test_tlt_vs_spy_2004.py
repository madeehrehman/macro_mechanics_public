"""
Compare TLT vs SPY data availability in 2004.
Verify our implementation works correctly.
"""

import requests
from datetime import datetime

API_KEY = "6955dd1f6655f0.98131939"
BASE_URL = "https://eodhd.com/api/intraday"

def test_tlt_vs_spy():
    """Test TLT and SPY in 2004."""
    
    print("="*70)
    print("COMPARING TLT vs SPY DATA AVAILABILITY IN 2004")
    print("="*70)
    print()
    
    # Test date: Feb 10, 2004 (same date we tested before)
    test_date = datetime(2004, 2, 10, 9, 30)
    from_ts = int(test_date.timestamp())
    to_ts = int(datetime(2004, 2, 10, 16, 0).timestamp())
    
    symbols = ['TLT.US', 'SPY.US']
    
    for symbol in symbols:
        print(f"Testing: {symbol}")
        print("-" * 70)
        
        url = f"{BASE_URL}/{symbol}"
        params = {
            'api_token': API_KEY,
            'interval': '1m',
            'from': from_ts,
            'to': to_ts,
            'fmt': 'json'
        }
        
        try:
            response = requests.get(url, params=params, timeout=30)
            print(f"Status Code: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list) and len(data) > 0:
                    print(f"[OK] Got {len(data)} bars")
                    print(f"First bar sample: {data[0] if len(data) > 0 else 'N/A'}")
                else:
                    print(f"[NO DATA] Empty response: {data}")
            else:
                print(f"[ERROR] Status {response.status_code}: {response.text[:200]}")
        except Exception as e:
            print(f"[ERROR] Exception: {e}")
        
        print()
    
    print("="*70)
    print("CONCLUSION")
    print("="*70)
    print("If TLT.US works but SPY.US doesn't:")
    print("  - Our implementation is correct")
    print("  - SPY 1-minute data is simply not available in 2004")
    print("  - Despite documentation saying 'US stocks from 2004',")
    print("    individual tickers may have different availability")
    print()
    print("Recommendation: Update harvest script to use 2015-01-01 for SPY")

if __name__ == "__main__":
    test_tlt_vs_spy()

