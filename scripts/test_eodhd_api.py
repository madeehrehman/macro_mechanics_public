"""
Test EODHD API Access

Quick test script to verify API key and data fetching.
"""

import sys
sys.path.insert(0, 'src')

from datetime import datetime, date
from macro_mechanics.eodhd.data_provider import EODHDDataProvider

# API Key
API_KEY = "6955dd1f6655f0.98131939"

def test_basic_access():
    """Test basic API access."""
    print("="*70)
    print("EODHD API ACCESS TEST")
    print("="*70)
    print(f"\nAPI Key: {API_KEY[:20]}...")
    
    provider = EODHDDataProvider(API_KEY)
    
    # Test 1: Single day, single symbol
    print("\n1. Testing single day fetch (SPY, 2024-01-02)...")
    test_date = datetime(2024, 1, 2, 9, 30)
    end_date = datetime(2024, 1, 2, 16, 0)
    
    df = provider.get_intraday_data('SPY.US', test_date, end_date, interval='5m')
    
    if df is not None and len(df) > 0:
        print(f"   [OK] Success! Fetched {len(df)} bars")
        print(f"   First bar: {df.iloc[0]['date']} | Close: {df.iloc[0]['close']:.2f}")
        print(f"   Last bar:  {df.iloc[-1]['date']} | Close: {df.iloc[-1]['close']:.2f}")
    else:
        print("   [FAIL] Failed - no data returned")
        return False
    
    # Test 2: Date range (one week)
    print("\n2. Testing date range (SPY, 2024-01-02 to 2024-01-05)...")
    start = datetime(2024, 1, 2, 9, 30)
    end = datetime(2024, 1, 5, 16, 0)
    
    df = provider.get_intraday_data('SPY.US', start, end, interval='5m')
    
    if df is not None and len(df) > 0:
        print(f"   [OK] Success! Fetched {len(df)} bars")
        print(f"   Date range: {df['date'].min()} to {df['date'].max()}")
        print(f"   Expected: ~234 bars (3 days × 78 bars/day)")
        print(f"   Actual: {len(df)} bars")
    else:
        print("   [FAIL] Failed - no data returned")
        return False
    
    # Test 3: Critical ticker - TLT
    print("\n3. Testing TLT (critical - fills 49% gap)...")
    # Test with recent date first (TLT might not exist in 1990)
    start = datetime(2024, 1, 2, 9, 30)
    end = datetime(2024, 1, 2, 16, 0)
    
    df = provider.get_intraday_data('TLT.US', start, end, interval='5m')
    
    if df is not None and len(df) > 0:
        print(f"   [OK] TLT accessible! Fetched {len(df)} bars")
    else:
        print("   [WARN] TLT not accessible (might need different format)")
    
    # Test 4: Historical depth (1990)
    print("\n4. Testing historical depth (SPY, 1990-01-02)...")
    start = datetime(1990, 1, 2, 9, 30)
    end = datetime(1990, 1, 2, 16, 0)
    
    df = provider.get_intraday_data('SPY.US', start, end, interval='5m')
    
    if df is not None and len(df) > 0:
        print(f"   [OK] Historical data available! Fetched {len(df)} bars from 1990")
    else:
        print("   [WARN] No data for 1990 (SPY might not exist yet - started 1993)")
        # Try 1993 instead
        start = datetime(1993, 1, 29, 9, 30)  # SPY inception
        end = datetime(1993, 1, 29, 16, 0)
        df = provider.get_intraday_data('SPY.US', start, end, interval='5m')
        if df is not None and len(df) > 0:
            print(f"   [OK] SPY data available from 1993 (inception date)")
    
    # Test 5: Verify end date (Dec 31, 2024)
    print("\n5. Testing end date (SPY, 2024-12-31)...")
    start = datetime(2024, 12, 31, 9, 30)
    end = datetime(2024, 12, 31, 16, 0)
    
    df = provider.get_intraday_data('SPY.US', start, end, interval='5m')
    
    if df is not None and len(df) > 0:
        print(f"   [OK] End date accessible! Fetched {len(df)} bars for Dec 31, 2024")
    else:
        print("   [WARN] No data for Dec 31, 2024 (might be holiday or future date)")
    
    print("\n" + "="*70)
    print("API TEST COMPLETE")
    print("="*70)
    
    return True


if __name__ == "__main__":
    success = test_basic_access()
    sys.exit(0 if success else 1)

