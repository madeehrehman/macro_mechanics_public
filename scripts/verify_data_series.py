"""
Quick verification script to check what data series are in the database.

Usage:
    python verify_data_series.py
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


def check_series(series_id: str, source: str = "yfinance") -> dict:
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
    """Check all required series."""
    print("\n" + "=" * 80)
    print("DATA SERIES VERIFICATION")
    print("=" * 80)
    
    required_series = {
        'Commodities': [
            'HG=F_CLOSE',  # Copper
            'CL=F_CLOSE',  # Oil
            'GC=F_CLOSE',  # Gold
        ],
        'Crypto': [
            'BTC-USD_CLOSE',  # Bitcoin
        ],
        'Sector ETFs': [
            'XLY_CLOSE',  # Consumer Discretionary
            'XLP_CLOSE',  # Consumer Staples
            'XLK_CLOSE',  # Technology
            'XLF_CLOSE',  # Financials
            'XLU_CLOSE',  # Utilities
            'XLI_CLOSE',  # Industrials
            'XME_CLOSE',  # Metals & Mining
            'RSP_CLOSE',  # Equal-Weight S&P 500
        ],
        'Existing (for reference)': [
            'SPY_CLOSE',  # S&P 500
            'TLT_CLOSE',  # Treasury Bonds
            '^VIX_CLOSE',  # VIX
            '^MOVE_CLOSE',  # MOVE
        ]
    }
    
    all_found = True
    total = 0
    found = 0
    
    for category, series_list in required_series.items():
        print(f"\n{category}:")
        print("-" * 80)
        
        for series_id in series_list:
            total += 1
            stats = check_series(series_id)
            
            if stats['exists']:
                found += 1
                days = (stats['max_date'] - stats['min_date']).days if stats['min_date'] and stats['max_date'] else 0
                print(f"  ✓ {series_id:20s} | {stats['count']:6,} rows | "
                      f"{stats['min_date'].strftime('%Y-%m-%d') if stats['min_date'] else 'N/A':10s} to "
                      f"{stats['max_date'].strftime('%Y-%m-%d') if stats['max_date'] else 'N/A':10s} "
                      f"({days:4d} days)")
            else:
                all_found = False
                print(f"  ✗ {series_id:20s} | NOT FOUND")
    
    print("\n" + "=" * 80)
    print(f"SUMMARY: {found}/{total} series found")
    print("=" * 80)
    
    if all_found:
        print("\n✓ All required series are in the database!")
    else:
        print(f"\n⚠ Missing {total - found} series. Run 'python fetch_and_verify_new_data.py' to fetch them.")
    
    return all_found


if __name__ == "__main__":
    main()

