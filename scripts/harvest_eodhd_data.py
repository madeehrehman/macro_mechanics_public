"""
Harvest EODHD data for critical symbols.

Starts with TLT (49% missing) and then expands to other symbols.
"""

import sys
sys.path.insert(0, 'src')

from datetime import date
from macro_mechanics.eodhd.data_harvester import EODHDDataHarvester

def main():
    """Harvest EODHD data."""
    print("="*70)
    print("EODHD DATA HARVEST")
    print("="*70)
    print()
    
    harvester = EODHDDataHarvester()
    
    # Phase 1: Critical symbols (TLT - 49% missing)
    print("Phase 1: Critical symbols (TLT)")
    print("-" * 70)
    
    harvester.harvest_intraday_data(
        symbols=['TLT'],
        start_date=date(1990, 1, 1),
        end_date=date(2024, 12, 31),
        interval='5m',
        chunk_days=30,
        resume=True,
    )
    
    print()
    print("="*70)
    print("HARVEST COMPLETE")
    print("="*70)

if __name__ == "__main__":
    main()

