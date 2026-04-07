"""
Comprehensive verification of ALL data series required for the RL agent environment.

This checks:
- FRED series (yields, CPI, Fed data, solvency metrics)
- yfinance series (commodities, crypto, sectors, indices)
- CBOE series (VXV, Skew)
- Shiller data (CAPE)
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

from datetime import datetime
from sqlalchemy import and_, func
from loguru import logger

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.data_ingestion.unified_fetcher import ALL_FRED_SERIES


def check_series(series_id: str, source: str = "fred") -> dict:
    """Check if a series exists and return stats."""
    config = Config()
    with marketdata_session_scope(config.database) as session:
        result = session.query(
            func.count(MacroSeriesValue.id).label('count'),
            func.min(MacroSeriesValue.timestamp).label('min_date'),
            func.max(MacroSeriesValue.timestamp).label('max_date'),
        ).filter(
            and_(
                MacroSeriesValue.series_id == series_id,
                MacroSeriesValue.source == source
            )
        ).first()
        
        return {
            'exists': result.count > 0 if result else False,
            'count': result.count if result else 0,
            'min_date': result.min_date if result and result.min_date else None,
            'max_date': result.max_date if result and result.max_date else None,
        }


def main():
    """Check all required series for the agent environment."""
    print("\n" + "=" * 80)
    print("COMPREHENSIVE AGENT DATA VERIFICATION")
    print("=" * 80)
    print("\nChecking ALL data series required for the RL agent environment...")
    
    # FRED Series (from unified_fetcher)
    fred_series = {
        'Yields': [
            ('DGS3MO', '3-Month Treasury'),
            ('DGS6MO', '6-Month Treasury'),
            ('DGS2', '2-Year Treasury'),
            ('DGS5', '5-Year Treasury'),
            ('DGS10', '10-Year Treasury'),
            ('DGS30', '30-Year Treasury'),
        ],
        'Fed & Rates': [
            ('DFF', 'Fed Funds Rate'),
            ('SOFR', 'SOFR Rate'),
            ('T10Y2Y', '10Y-2Y Spread'),
        ],
        'Inflation': [
            ('CPIAUCSL', 'CPI All Items'),
            ('CPILFESL', 'CPI Core'),
        ],
        'Solvency Metrics (Critical for Monster Growth)': [
            ('FYFSD', 'Federal Surplus/Deficit (Fiscal Impulse)'),
            # Note: TDSP (Household Debt Service Ratio) may be calculated or use a different series_id
            # The feature pipeline uses a default of 10.0 if not available
        ],
        'Economic Data': [
            ('GDPC1', 'Real GDP'),
            ('UNRATE', 'Unemployment Rate'),
        ],
        'Liquidity': [
            ('WALCL', 'Fed Balance Sheet'),
            ('WDTGAL', 'Treasury General Account'),
            ('RRPONTSYD', 'Reverse Repo'),
        ],
    }
    
    # yfinance Series
    yfinance_series = {
        'Market Indices': [
            ('SPY_CLOSE', 'S&P 500'),
            ('TLT_CLOSE', 'Treasury Bonds'),
            ('^VIX_CLOSE', 'VIX Index'),
            ('^MOVE_CLOSE', 'MOVE Index'),
        ],
        'Commodities': [
            ('HG=F_CLOSE', 'Copper'),
            ('CL=F_CLOSE', 'Crude Oil'),
            ('GC=F_CLOSE', 'Gold'),
        ],
        'Crypto': [
            ('BTC-USD_CLOSE', 'Bitcoin'),
        ],
        'Sector ETFs': [
            ('XLY_CLOSE', 'Consumer Discretionary'),
            ('XLP_CLOSE', 'Consumer Staples'),
            ('XLK_CLOSE', 'Technology'),
            ('XLF_CLOSE', 'Financials'),
            ('XLU_CLOSE', 'Utilities'),
            ('XLI_CLOSE', 'Industrials'),
            ('XME_CLOSE', 'Metals & Mining'),
            ('RSP_CLOSE', 'Equal-Weight S&P 500'),
        ],
    }
    
    # CBOE Series
    cboe_series = {
        'Volatility Surface': [
            ('VIX3M_INDEX', 'VXV (3-Month VIX)'),
            ('SKU_INDEX', 'Skew Index'),
        ],
    }
    
    # Shiller Data
    shiller_series = {
        'Valuation': [
            ('SHILLER_CAPE', 'Shiller CAPE Ratio'),
        ],
    }
    
    all_series = {
        'FRED Series': (fred_series, 'fred'),
        'YFinance Series': (yfinance_series, 'yfinance'),
        'CBOE Series': (cboe_series, 'cboe'),
        'Shiller Data': (shiller_series, 'shiller'),
    }
    
    total = 0
    found = 0
    missing_series = []
    
    for category_name, (series_dict, source) in all_series.items():
        print(f"\n{category_name}:")
        print("-" * 80)
        
        for subcategory, series_list in series_dict.items():
            print(f"\n  {subcategory}:")
            for series_id, description in series_list:
                total += 1
                stats = check_series(series_id, source=source)
                
                if stats['exists']:
                    found += 1
                    days = (stats['max_date'] - stats['min_date']).days if stats['min_date'] and stats['max_date'] else 0
                    print(f"    ✓ {series_id:20s} | {description:35s} | "
                          f"{stats['count']:6,} rows | "
                          f"{stats['min_date'].strftime('%Y-%m-%d') if stats['min_date'] else 'N/A':10s} to "
                          f"{stats['max_date'].strftime('%Y-%m-%d') if stats['max_date'] else 'N/A':10s} "
                          f"({days:4d} days)")
                else:
                    missing_series.append((series_id, description, source))
                    print(f"    ✗ {series_id:20s} | {description:35s} | NOT FOUND")
    
    print("\n" + "=" * 80)
    print(f"SUMMARY: {found}/{total} series found")
    print("=" * 80)
    
    if found == total:
        print("\n✓ ALL required series are in the database!")
        print("\n✅ READY TO TRAIN!")
    else:
        print(f"\n⚠ Missing {total - found} series:")
        print("\nMissing Series:")
        print("-" * 80)
        for series_id, description, source in missing_series:
            print(f"  - {series_id:20s} ({description}) - Source: {source}")
        print("\n⚠ Run 'python fetch_and_verify_new_data.py' to fetch missing data.")
        print("   Or use UnifiedDataFetcher to fetch all FRED series.")
    
    return found == total


if __name__ == "__main__":
    main()

