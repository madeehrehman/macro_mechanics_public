"""
Script to populate market regime classifications in the database.

This should be run:
1. Once initially to backfill all historical regimes
2. Daily (via cron/scheduler) to update new regimes incrementally

Usage:
    # Initial backfill (all historical data)
    python -m macro_mechanics.wealth_effect.populate_regimes
    
    # Incremental update (only new days)
    python -m macro_mechanics.wealth_effect.populate_regimes --incremental
    
    # Force recalculate all
    python -m macro_mechanics.wealth_effect.populate_regimes --force
"""

import argparse
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from loguru import logger
from macro_mechanics.config import Config
from macro_mechanics.database.session import init_marketdata_db
from macro_mechanics.wealth_effect.regime_calculator_service import RegimeCalculatorService

logger.remove()
logger.add(sys.stderr, level="INFO")


def main():
    parser = argparse.ArgumentParser(description="Populate market regime classifications")
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Only calculate regimes for new days (incremental update)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force recalculate all regimes (even if already stored)",
    )
    args = parser.parse_args()
    
    print("=" * 80)
    print("Market Regime Classification Population")
    print("=" * 80)
    print()
    
    # Initialize config and database
    config = Config()
    init_marketdata_db(config.database)
    
    # Create service
    service = RegimeCalculatorService(config.database)
    
    if args.incremental:
        print("Mode: Incremental update (only new days)")
        print("-" * 80)
        count = service.update_incremental()
    elif args.force:
        print("Mode: Force recalculate all regimes")
        print("-" * 80)
        count = service.calculate_and_store_regimes(force_recalculate=True)
    else:
        print("Mode: Initial backfill (all historical data)")
        print("-" * 80)
        print("This will calculate regimes for all available historical data.")
        print("This may take several minutes...")
        print()
        count = service.calculate_and_store_regimes()
    
    print()
    print("=" * 80)
    print(f"✅ Complete: {count} regime classifications stored")
    print("=" * 80)
    print()
    
    # Show latest date
    latest = service.get_latest_regime_date()
    if latest:
        print(f"Latest regime date: {latest.date()}")
    else:
        print("No regimes stored yet.")
    print()


if __name__ == "__main__":
    main()

