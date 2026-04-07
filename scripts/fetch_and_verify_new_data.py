"""
Fetch and Verify New Data Series (Commodities, Crypto, Sector ETFs)

This script:
1. Runs UnifiedDataFetcher to fetch all new tickers
2. Verifies each series is present in the database
3. Shows statistics (row counts, date ranges) for each series
4. Provides a summary report
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
from sqlalchemy import and_, func
from loguru import logger

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.data_ingestion.unified_fetcher import UnifiedDataFetcher, YFINANCE_TICKERS
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope


def verify_series_in_db(series_id: str, source: str = "yfinance") -> dict:
    """
    Verify a series exists in the database and return statistics.
    
    Returns:
        dict with keys: exists, row_count, min_date, max_date, latest_value
    """
    config = Config()
    with marketdata_session_scope(config.database) as session:
        # Check if series exists
        result = session.query(
            func.count(MacroSeriesValue.id).label('count'),
            func.min(MacroSeriesValue.timestamp).label('min_date'),
            func.max(MacroSeriesValue.timestamp).label('max_date'),
            func.max(MacroSeriesValue.value).label('latest_value')
        ).filter(
            and_(
                MacroSeriesValue.series_id == series_id,
                MacroSeriesValue.source == source
            )
        ).first()
        
        if result and result.count > 0:
            return {
                'exists': True,
                'row_count': result.count,
                'min_date': result.min_date,
                'max_date': result.max_date,
                'latest_value': result.latest_value,
            }
        else:
            return {
                'exists': False,
                'row_count': 0,
                'min_date': None,
                'max_date': None,
                'latest_value': None,
            }


def verify_all_new_series() -> dict:
    """
    Verify all new commodities, crypto, and sector ETF series.
    
    Returns:
        dict with verification results for each series
    """
    print("\n" + "=" * 80)
    print("VERIFYING NEW DATA SERIES IN DATABASE")
    print("=" * 80)
    
    # New series to verify
    new_series = {
        'Commodities': {
            'HG=F_CLOSE': 'Copper Futures',
            'CL=F_CLOSE': 'Crude Oil Futures',
            'GC=F_CLOSE': 'Gold Futures',
        },
        'Crypto': {
            'BTC-USD_CLOSE': 'Bitcoin USD',
        },
        'Sector ETFs': {
            'XLY_CLOSE': 'Consumer Discretionary',
            'XLP_CLOSE': 'Consumer Staples',
            'XLK_CLOSE': 'Technology',
            'XLF_CLOSE': 'Financials',
            'XLU_CLOSE': 'Utilities',
            'XLI_CLOSE': 'Industrials',
            'XME_CLOSE': 'Metals & Mining',
            'RSP_CLOSE': 'Equal-Weight S&P 500',
        }
    }
    
    results = {}
    total_series = 0
    verified_series = 0
    
    for category, series_dict in new_series.items():
        print(f"\n{category}:")
        print("-" * 80)
        category_results = {}
        
        for series_id, description in series_dict.items():
            total_series += 1
            stats = verify_series_in_db(series_id, source='yfinance')
            category_results[series_id] = stats
            
            if stats['exists']:
                verified_series += 1
                days_span = (stats['max_date'] - stats['min_date']).days if stats['min_date'] and stats['max_date'] else 0
                min_date_str = stats['min_date'].strftime('%Y-%m-%d') if stats['min_date'] else 'N/A'
                max_date_str = stats['max_date'].strftime('%Y-%m-%d') if stats['max_date'] else 'N/A'
                latest_str = f"{stats['latest_value']:.2f}" if stats['latest_value'] is not None else 'N/A'
                print(f"  ✓ {series_id:20s} | {description:30s} | "
                      f"Rows: {stats['row_count']:6,} | "
                      f"Range: {min_date_str:10s} to {max_date_str:10s} | "
                      f"({days_span:4d} days) | "
                      f"Latest: {latest_str}")
            else:
                print(f"  ✗ {series_id:20s} | {description:30s} | NOT FOUND IN DATABASE")
        
        results[category] = category_results
    
    print("\n" + "=" * 80)
    print(f"SUMMARY: {verified_series}/{total_series} series verified")
    print("=" * 80)
    
    return results, verified_series, total_series


def fetch_all_data(days_back: int = 365 * 10) -> dict:
    """
    Fetch all data using UnifiedDataFetcher.
    
    Args:
        days_back: Number of days of historical data to fetch
        
    Returns:
        DataIngestionResult as dict
    """
    print("\n" + "=" * 80)
    print("FETCHING ALL DATA (FRED + YFINANCE + SHILLER)")
    print("=" * 80)
    
    try:
        config = Config()
        fetcher = UnifiedDataFetcher(config)
        
        print(f"\nFetching {days_back} days of historical data...")
        print(f"New tickers to fetch:")
        print(f"  Commodities: HG=F, CL=F, GC=F")
        print(f"  Crypto: BTC-USD")
        print(f"  Sector ETFs: XLY, XLP, XLK, XLF, XLU, XLI, XME, RSP")
        print(f"\nTotal yfinance tickers: {len(YFINANCE_TICKERS)}")
        
        result = fetcher.fetch_all(days_back=days_back, force_refresh=False)
        
        print("\n" + "=" * 80)
        print("FETCH COMPLETE")
        print("=" * 80)
        print(f"Duration: {result.duration_seconds:.1f}s")
        print(f"Total rows fetched: {result.total_rows:,}")
        print(f"\nFRED:")
        print(f"  Series attempted: {result.fred_series_attempted}")
        print(f"  Series successful: {result.fred_series_success}")
        print(f"  Rows fetched: {result.fred_rows_fetched:,}")
        if result.fred_errors:
            print(f"  Errors: {len(result.fred_errors)}")
            for error in result.fred_errors[:5]:  # Show first 5 errors
                print(f"    - {error}")
        
        print(f"\nYFinance:")
        print(f"  Tickers attempted: {result.yfinance_tickers_attempted}")
        print(f"  Tickers successful: {result.yfinance_tickers_success}")
        print(f"  Rows fetched: {result.yfinance_rows_fetched:,}")
        if result.yfinance_errors:
            print(f"  Errors: {len(result.yfinance_errors)}")
            for error in result.yfinance_errors[:10]:  # Show first 10 errors
                print(f"    - {error}")
        
        print(f"\nShiller:")
        print(f"  Rows fetched: {result.shiller_rows_fetched:,}")
        if result.shiller_error:
            print(f"  Error: {result.shiller_error}")
        
        return result.to_dict()
        
    except Exception as e:
        logger.error(f"Failed to fetch data: {e}")
        raise


def main():
    """Main execution function."""
    print("\n" + "=" * 80)
    print("DATA INGESTION & VERIFICATION SCRIPT")
    print("=" * 80)
    print("\nThis script will:")
    print("1. Fetch all new data series (commodities, crypto, sector ETFs)")
    print("2. Verify all series are present in the database")
    print("3. Show statistics for each series")
    
    # Step 1: Verify current state
    print("\n" + "=" * 80)
    print("STEP 1: Checking current database state...")
    print("=" * 80)
    initial_results, initial_verified, initial_total = verify_all_new_series()
    
    if initial_verified == initial_total:
        print(f"\n✓ All {initial_total} series already exist in database!")
        response = input("\nDo you want to refresh the data anyway? (y/n): ").strip().lower()
        if response != 'y':
            print("\nSkipping data fetch. Exiting.")
            return
    else:
        print(f"\n⚠ Only {initial_verified}/{initial_total} series found. Fetching missing data...")
    
    # Step 2: Fetch data
    print("\n" + "=" * 80)
    print("STEP 2: Fetching data...")
    print("=" * 80)
    try:
        fetch_result = fetch_all_data(days_back=365 * 10)  # 10 years
        
        if not fetch_result.get('success', False):
            print("\n⚠ Some errors occurred during data fetch. Check logs above.")
    except Exception as e:
        print(f"\n✗ Data fetch failed: {e}")
        print("Continuing with verification anyway...")
    
    # Step 3: Verify final state
    print("\n" + "=" * 80)
    print("STEP 3: Verifying final database state...")
    print("=" * 80)
    final_results, final_verified, final_total = verify_all_new_series()
    
    # Step 4: Summary
    print("\n" + "=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)
    print(f"Initial state: {initial_verified}/{initial_total} series")
    print(f"Final state:   {final_verified}/{final_total} series")
    
    if final_verified == final_total:
        print(f"\n✓ SUCCESS: All {final_total} series are now in the database!")
        print("\nNext steps:")
        print("1. Run the feature pipeline to calculate momentum, Z-scores, and RSI")
        print("2. Rebuild the training dataset with new features")
        print("3. Train the DQN agent with expanded state space")
    else:
        print(f"\n⚠ WARNING: {final_total - final_verified} series are still missing.")
        print("Check the errors above and verify:")
        print("  - Internet connection")
        print("  - yfinance library is installed")
        print("  - Database connection is working")
        print("  - Ticker symbols are correct")
    
    print("\n" + "=" * 80)


if __name__ == "__main__":
    main()

