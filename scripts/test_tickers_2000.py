"""
Test which tickers have data available in January 2000.

Single API call per ticker to check availability.
"""

import sys
sys.path.insert(0, 'src')

from datetime import datetime
from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.config import Config

# Tickers to test
TICKERS = {
    'SPY': 'SPY.US',
    'QQQ': 'QQQ.US',
    'IWM': 'IWM.US',
    'RSP': 'RSP.US',
    'TLT': 'TLT.US',
    'IEF': 'IEF.US',
    'SHY': 'SHY.US',
    'LQD': 'LQD.US',
    'HYG': 'HYG.US',
    'XLK': 'XLK.US',
    'XLY': 'XLY.US',
    'XLP': 'XLP.US',
    'XLU': 'XLU.US',
    'XLI': 'XLI.US',
    'XLF': 'XLF.US',
    'XLE': 'XLE.US',
    'XLV': 'XLV.US',
    'XLB': 'XLB.US',
    'XME': 'XME.US',
    'GLD': 'GLD.US',
    'USO': 'USO.US',
    'CPER': 'CPER.US',
    'DBA': 'DBA.US',
}

def test_ticker_availability():
    """Test each ticker for January 2000 data availability."""
    config = Config()
    provider = EODHDDataProvider(config.eodhd.api_key)
    
    # Test date: January 3, 2000 (first trading day of 2000)
    test_start = datetime(2000, 1, 3, 9, 30)
    test_end = datetime(2000, 1, 3, 16, 0)
    
    print("="*70)
    print("TICKER AVAILABILITY TEST - JANUARY 2000")
    print("="*70)
    print(f"Test date: {test_start.date()} (first trading day of 2000)")
    print(f"API calls: {len(TICKERS)} (one per ticker)")
    print()
    
    results = {
        'available': [],
        'not_available': [],
        'errors': [],
    }
    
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
                # Check if we got actual data (not just empty response)
                first_date = df['date'].min()
                print(f"[OK] Available - First bar: {first_date}")
                results['available'].append({
                    'symbol': symbol,
                    'eodhd_symbol': eodhd_symbol,
                    'first_date': first_date,
                })
            else:
                print(f"[NO DATA] Not available in Jan 2000")
                results['not_available'].append({
                    'symbol': symbol,
                    'eodhd_symbol': eodhd_symbol,
                })
                
        except Exception as e:
            print(f"[ERROR] {str(e)[:50]}")
            results['errors'].append({
                'symbol': symbol,
                'eodhd_symbol': eodhd_symbol,
                'error': str(e),
            })
    
    print()
    print("="*70)
    print("SUMMARY")
    print("="*70)
    print(f"Available in Jan 2000: {len(results['available'])}/{len(TICKERS)}")
    print(f"Not available: {len(results['not_available'])}/{len(TICKERS)}")
    print(f"Errors: {len(results['errors'])}/{len(TICKERS)}")
    print()
    
    if results['available']:
        print("Tickers with data in Jan 2000:")
        for item in results['available']:
            print(f"  - {item['symbol']:6s} ({item['eodhd_symbol']:10s}) - First bar: {item['first_date']}")
    
    if results['not_available']:
        print()
        print("Tickers NOT available in Jan 2000:")
        for item in results['not_available']:
            print(f"  - {item['symbol']:6s} ({item['eodhd_symbol']:10s})")
    
    if results['errors']:
        print()
        print("Tickers with errors:")
        for item in results['errors']:
            print(f"  - {item['symbol']:6s} ({item['eodhd_symbol']:10s}) - {item['error']}")
    
    print()
    print("="*70)
    print("RECOMMENDATION")
    print("="*70)
    if results['available']:
        print(f"Start harvesting from 2000-01-01 for {len(results['available'])} tickers")
        print("Tickers to harvest:")
        print("  " + ", ".join([item['symbol'] for item in results['available']]))
    else:
        print("No tickers available in Jan 2000. Try testing with a later date (e.g., 2002).")
    
    return results


if __name__ == "__main__":
    results = test_ticker_availability()
    sys.exit(0 if len(results['available']) > 0 else 1)

