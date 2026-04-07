"""Simple script to fetch market data using UnifiedDataFetcher."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from macro_mechanics.config import Config
from macro_mechanics.data_ingestion.unified_fetcher import UnifiedDataFetcher

def main():
    """Fetch all market data."""
    print("=" * 60)
    print("FETCHING MARKET DATA (yfinance)")
    print("=" * 60)
    print()
    
    config = Config()
    fetcher = UnifiedDataFetcher(config)
    
    # Fetch last 30 days to get recent data (Dec 29-31)
    # This will also update any missing historical data
    result = fetcher.fetch_all(days_back=30, force_refresh=False)
    
    print()
    print("=" * 60)
    print("FETCH COMPLETE")
    print("=" * 60)
    print(f"Duration: {result.duration_seconds:.1f}s")
    print(f"Total rows: {result.total_rows:,}")
    print(f"FRED rows: {result.fred_rows_fetched:,}")
    print(f"yfinance rows: {result.yfinance_rows_fetched:,}")
    print(f"Shiller rows: {result.shiller_rows_fetched:,}")
    
    if result.fred_errors:
        print(f"\nFRED errors: {len(result.fred_errors)}")
        for error in result.fred_errors[:3]:
            print(f"  - {error}")
    
    if result.yfinance_errors:
        print(f"\nyfinance errors: {len(result.yfinance_errors)}")
        for error in result.yfinance_errors[:3]:
            print(f"  - {error}")
    
    if result.success:
        print("\n[OK] All data fetched successfully!")
    else:
        print("\n[WARNING] Some errors occurred. Check logs above.")

if __name__ == "__main__":
    main()

