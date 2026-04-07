"""
Harvest 1-minute intraday data using 120-day rolling windows.

Minimizes API calls by using maximum allowed range (120 days) per request.
"""

import sys
sys.path.insert(0, 'src')

from datetime import date
from macro_mechanics.eodhd.data_harvester import EODHDDataHarvester

def main():
    """Harvest 1-minute intraday data."""
    print("="*70)
    print("EODHD 1-MINUTE INTRADAY DATA HARVEST")
    print("="*70)
    print("Strategy: 120-day rolling windows (max API limit)")
    print("Interval: 1-minute (available from 2004)")
    print("Date range: 2004-01-01 to 2025-12-31")
    print()
    
    harvester = EODHDDataHarvester()
    
    # Critical symbols - start with TLT (49% missing)
    print("Phase 1: Critical symbols (TLT - 49% missing)")
    print("-" * 70)
    
    harvester.harvest_intraday_data(
        symbols=['TLT'],
        start_date=date(2004, 1, 1),  # 1-minute data starts from 2004
        end_date=date(2025, 12, 31),
        interval='1m',  # 1-minute bars
        chunk_days=120,  # Maximum allowed (minimizes API calls)
        resume=True,
    )
    
    print()
    print("="*70)
    print("HARVEST COMPLETE")
    print("="*70)
    print()
    print("Note: 1-minute bars will be aggregated to daily bars")
    print("      for use in the RL training pipeline.")

if __name__ == "__main__":
    main()

