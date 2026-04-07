"""
Test SPY 2004 data across multiple dates to find when data is available.
"""

import requests
from datetime import datetime, timedelta

API_KEY = "6955dd1f6655f0.98131939"
BASE_URL = "https://eodhd.com/api/intraday"

def test_multiple_dates_2004():
    """Test multiple dates throughout 2004."""
    
    print("="*70)
    print("TESTING SPY 1-MINUTE DATA ACROSS 2004")
    print("="*70)
    print()
    
    # Test dates throughout 2004 (first trading day of each month)
    test_dates = [
        datetime(2004, 1, 2, 9, 30),   # Jan 2 (Jan 1 was holiday)
        datetime(2004, 2, 2, 9, 30),   # Feb 2
        datetime(2004, 3, 1, 9, 30),   # Mar 1
        datetime(2004, 4, 1, 9, 30),   # Apr 1
        datetime(2004, 5, 3, 9, 30),   # May 3
        datetime(2004, 6, 1, 9, 30),   # Jun 1
        datetime(2004, 7, 1, 9, 30),   # Jul 1
        datetime(2004, 8, 2, 9, 30),   # Aug 2
        datetime(2004, 9, 1, 9, 30),   # Sep 1
        datetime(2004, 10, 1, 9, 30),  # Oct 1
        datetime(2004, 11, 1, 9, 30),  # Nov 1
        datetime(2004, 12, 1, 9, 30), # Dec 1
    ]
    
    symbol = "SPY.US"
    results = []
    
    for test_date in test_dates:
        from_ts = int(test_date.timestamp())
        to_ts = int((test_date + timedelta(hours=6, minutes=30)).timestamp())  # 9:30 to 16:00
        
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
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list) and len(data) > 0:
                    results.append({'date': test_date.date(), 'bars': len(data), 'status': 'OK'})
                    print(f"{test_date.date():12} - {len(data):4} bars [OK]")
                else:
                    results.append({'date': test_date.date(), 'bars': 0, 'status': 'NO DATA'})
                    print(f"{test_date.date():12} - No data")
            else:
                results.append({'date': test_date.date(), 'bars': 0, 'status': f'ERROR {response.status_code}'})
                print(f"{test_date.date():12} - Error {response.status_code}")
        except Exception as e:
            results.append({'date': test_date.date(), 'bars': 0, 'status': f'EXCEPTION: {e}'})
            print(f"{test_date.date():12} - Exception: {e}")
    
    print()
    print("="*70)
    print("SUMMARY")
    print("="*70)
    
    ok_dates = [r for r in results if r['status'] == 'OK']
    if ok_dates:
        first_ok = min(ok_dates, key=lambda x: x['date'])
        print(f"First date with data: {first_ok['date']} ({first_ok['bars']} bars)")
        print(f"Total dates with data: {len(ok_dates)}/{len(results)}")
    else:
        print("No data found for any date in 2004")
        print()
        print("Possible reasons:")
        print("1. SPY 1-minute data may not be available in 2004 despite documentation")
        print("2. Data might only be available from a later year (e.g., 2015+)")
        print("3. Try testing with TLT.US to confirm 2004 data works for other tickers")

if __name__ == "__main__":
    test_multiple_dates_2004()

