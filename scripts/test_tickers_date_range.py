"""
Test ticker availability across multiple years to find when data starts.

Tests key years: 2000, 2002, 2005, 2010
One API call per ticker per year.
"""

import sys
sys.path.insert(0, 'src')

from datetime import datetime
from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.config import Config

# Tickers to test (prioritize critical ones)
TICKERS = {
    'SPY': 'SPY.US',
    'TLT': 'TLT.US',  # Critical - 49% missing
    'QQQ': 'QQQ.US',
    'IWM': 'IWM.US',
    'XLK': 'XLK.US',
    'XLY': 'XLY.US',
    'XLF': 'XLF.US',
    'GLD': 'GLD.US',
}

# Test years
TEST_YEARS = [2000, 2002, 2005, 2010]

def get_first_trading_day(year):
    """Get first trading day of year (Jan 3 or 4 typically)."""
    # Simple: Jan 3 is usually first trading day
    return datetime(year, 1, 3, 9, 30), datetime(year, 1, 3, 16, 0)

def test_ticker_availability():
    """Test each ticker across multiple years."""
    config = Config()
    provider = EODHDDataProvider(config.eodhd.api_key)
    
    print("="*70)
    print("TICKER AVAILABILITY TEST - MULTI-YEAR")
    print("="*70)
    print(f"Tickers: {len(TICKERS)}")
    print(f"Test years: {TEST_YEARS}")
    print(f"Total API calls: {len(TICKERS) * len(TEST_YEARS)}")
    print()
    
    results = {}
    
    for symbol, eodhd_symbol in TICKERS.items():
        results[symbol] = {
            'eodhd_symbol': eodhd_symbol,
            'first_available_year': None,
        }
        
        print(f"{symbol} ({eodhd_symbol}):")
        
        for year in TEST_YEARS:
            test_start, test_end = get_first_trading_day(year)
            
            try:
                df = provider.get_intraday_data(
                    eodhd_symbol,
                    test_start,
                    test_end,
                    interval='5m',
                )
                
                if df is not None and len(df) > 0:
                    first_date = df['date'].min()
                    print(f"  {year}: [OK] Available - First bar: {first_date}")
                    if results[symbol]['first_available_year'] is None:
                        results[symbol]['first_available_year'] = year
                    break  # Found data, no need to test later years
                else:
                    print(f"  {year}: [NO DATA]")
                    
            except Exception as e:
                print(f"  {year}: [ERROR] {str(e)[:50]}")
        
        if results[symbol]['first_available_year'] is None:
            print(f"  -> Not available in any tested year")
        else:
            print(f"  -> First available: {results[symbol]['first_available_year']}")
        
        print()
    
    print("="*70)
    print("SUMMARY")
    print("="*70)
    
    available = {k: v for k, v in results.items() if v['first_available_year'] is not None}
    not_available = {k: v for k, v in results.items() if v['first_available_year'] is None}
    
    print(f"Available: {len(available)}/{len(TICKERS)}")
    if available:
        print("\nTickers with data:")
        for symbol, data in sorted(available.items(), key=lambda x: x[1]['first_available_year']):
            print(f"  {symbol:6s} - First available: {data['first_available_year']}")
    
    if not_available:
        print(f"\nNot available in tested years: {len(not_available)}")
        for symbol in not_available:
            print(f"  {symbol}")
    
    print()
    print("="*70)
    print("RECOMMENDATION")
    print("="*70)
    
    if available:
        # Find the earliest year where we have data
        earliest_year = min(v['first_available_year'] for v in available.values())
        print(f"Start harvesting from {earliest_year} for available tickers")
        print(f"\nTickers to harvest from {earliest_year}:")
        for symbol, data in sorted(available.items(), key=lambda x: x[1]['first_available_year']):
            if data['first_available_year'] <= earliest_year + 1:  # Allow 1 year buffer
                print(f"  {symbol}")
    else:
        print("No tickers available in tested years. May need to test later dates.")
    
    return results


if __name__ == "__main__":
    results = test_ticker_availability()
    sys.exit(0 if any(v['first_available_year'] for v in results.values()) else 1)

