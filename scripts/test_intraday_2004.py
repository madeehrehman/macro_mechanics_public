"""
Test 5-minute intraday data for February 10, 2004.
Testing: TLT, SPY, XLE, XLF
"""

import sys
sys.path.insert(0, 'src')

from datetime import datetime
from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.config import Config

# Tickers to test
TICKERS = {
    'TLT': 'TLT.US',
    'SPY': 'SPY.US',
    'XLE': 'XLE.US',
    'XLF': 'XLF.US',
}

def test_intraday_2004():
    """Test 5-minute intraday data for Feb 10, 2004."""
    config = Config()
    provider = EODHDDataProvider(config.eodhd.api_key)
    
    # Test date: February 10, 2004 (Tuesday - trading day)
    test_start = datetime(2004, 2, 10, 9, 30)
    test_end = datetime(2004, 2, 10, 16, 0)
    
    print("="*70)
    print("TESTING 5-MINUTE INTRADAY DATA - FEBRUARY 10, 2004")
    print("="*70)
    print(f"Test date: {test_start.date()}")
    print(f"Time range: {test_start.time()} to {test_end.time()}")
    print(f"Interval: 5m")
    print(f"Tickers: {len(TICKERS)}")
    print(f"API calls: {len(TICKERS)} (one per ticker)")
    print()
    
    results = {}
    
    for symbol, eodhd_symbol in TICKERS.items():
        print(f"Testing {symbol} ({eodhd_symbol})...", end=" ")
        
        try:
            df = provider.get_intraday_data(
                eodhd_symbol,
                test_start,
                test_end,
                interval='5m',
            )
            
            if df is not None and len(df) > 0:
                first_date = df['date'].min()
                last_date = df['date'].max()
                print(f"[OK] Available!")
                print(f"      Bars: {len(df)}")
                print(f"      First: {first_date}")
                print(f"      Last:  {last_date}")
                print(f"      Sample close: {df.iloc[0]['close']:.2f}")
                results[symbol] = {
                    'available': True,
                    'bars': len(df),
                    'first_date': first_date,
                    'last_date': last_date,
                }
            else:
                print(f"[NO DATA]")
                results[symbol] = {
                    'available': False,
                    'bars': 0,
                }
                
        except Exception as e:
            print(f"[ERROR] {str(e)[:50]}")
            results[symbol] = {
                'available': False,
                'error': str(e),
            }
        
        print()
    
    print("="*70)
    print("SUMMARY")
    print("="*70)
    
    available = [s for s, r in results.items() if r.get('available', False)]
    not_available = [s for s, r in results.items() if not r.get('available', False)]
    
    print(f"Available: {len(available)}/{len(TICKERS)}")
    if available:
        print(f"  {', '.join(available)}")
        for symbol in available:
            r = results[symbol]
            print(f"    {symbol}: {r['bars']} bars from {r['first_date']} to {r['last_date']}")
    
    print(f"\nNot available: {len(not_available)}/{len(TICKERS)}")
    if not_available:
        print(f"  {', '.join(not_available)}")
    
    print()
    print("="*70)
    print("CONCLUSION")
    print("="*70)
    
    if len(available) > 0:
        print(f"[OK] 5-minute intraday data IS available for {len(available)} ticker(s) on Feb 10, 2004")
        print("   (This contradicts the web search that said 5-min is only from Oct 2020)")
    else:
        print("[NO DATA] 5-minute intraday data is NOT available for Feb 10, 2004")
        print("   (Confirms web search: 5-min only from Oct 2020)")
        print("   Note: 1-minute data might be available from 2004, but not 5-minute")
    
    return results


if __name__ == "__main__":
    results = test_intraday_2004()
    sys.exit(0 if any(r.get('available', False) for r in results.values()) else 1)

