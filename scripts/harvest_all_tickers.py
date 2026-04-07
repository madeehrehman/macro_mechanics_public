"""
Harvest all tickers using launch dates and priorities.

Strategy:
- 1-minute intraday data from 2004-01-01 (EODHD availability)
- Use max(launch_date, 2004-01-01) as start date
- 120-day rolling windows to minimize API calls
- Priority-based ordering (CRITICAL → HIGH → MEDIUM → LOW)
- Resume capability (skip already-harvested data)
"""

import sys
sys.path.insert(0, 'src')

from datetime import date
from typing import Dict, List, Tuple
from macro_mechanics.eodhd.data_harvester import EODHDDataHarvester

# Ticker configuration with launch dates and priorities
# BASELINE: Use 2015-01-01 as start date for all tickers (verified working date)
# This ensures consistent data availability across all tickers
BASELINE_START_DATE = date(2015, 1, 1)

TICKER_CONFIG = {
    # CRITICAL Priority
    "SPY": {"launch_date": date(1993, 1, 22), "start_date": BASELINE_START_DATE, "priority": "CRITICAL", "description": "S&P 500 ETF"},
    "TLT": {"launch_date": date(2002, 7, 22), "start_date": date(2004, 1, 1), "priority": "CRITICAL", "description": "20+ Year Treasury Bond ETF", "status": "COMPLETE", "note": "Already harvested from 2004"},
    "XLK": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "CRITICAL", "description": "Technology Sector ETF"},
    "XLY": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "CRITICAL", "description": "Consumer Discretionary ETF"},
    "XLP": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "CRITICAL", "description": "Consumer Staples ETF"},
    "XLU": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "CRITICAL", "description": "Utilities ETF"},
    "XLF": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "CRITICAL", "description": "Financials ETF"},
    
    # HIGH Priority
    "QQQ": {"launch_date": date(1999, 3, 10), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Nasdaq 100 ETF"},
    "IWM": {"launch_date": date(2000, 5, 22), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Russell 2000 ETF"},
    "XLI": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Industrials ETF"},
    "XLE": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Energy ETF"},
    "XME": {"launch_date": date(2010, 6, 19), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Metals & Mining ETF"},
    "IEF": {"launch_date": date(2002, 7, 22), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "7-10 Year Treasury Bond ETF"},
    "GLD": {"launch_date": date(2004, 11, 18), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Gold ETF"},
    "USO": {"launch_date": date(2006, 4, 10), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Oil ETF"},
    "BTC-USD": {"launch_date": date(2009, 1, 3), "start_date": BASELINE_START_DATE, "priority": "HIGH", "description": "Bitcoin USD"},
    
    # MEDIUM Priority
    "RSP": {"launch_date": date(2003, 4, 7), "start_date": BASELINE_START_DATE, "priority": "MEDIUM", "description": "Equal Weight S&P 500 ETF"},
    "XLV": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "MEDIUM", "description": "Healthcare ETF"},
    "XLB": {"launch_date": date(1998, 12, 16), "start_date": BASELINE_START_DATE, "priority": "MEDIUM", "description": "Materials ETF"},
    "SHY": {"launch_date": date(2002, 7, 22), "start_date": BASELINE_START_DATE, "priority": "MEDIUM", "description": "1-3 Year Treasury Bond ETF"},
    "LQD": {"launch_date": date(2002, 7, 22), "start_date": BASELINE_START_DATE, "priority": "MEDIUM", "description": "Investment Grade Corporate Bond ETF"},
    "HYG": {"launch_date": date(2007, 4, 4), "start_date": BASELINE_START_DATE, "priority": "MEDIUM", "description": "High Yield Corporate Bond ETF"},
    "CPER": {"launch_date": date(2011, 11, 15), "start_date": BASELINE_START_DATE, "priority": "MEDIUM", "description": "Copper ETF"},
    
    # LOW Priority
    "DBA": {"launch_date": date(2007, 1, 19), "start_date": BASELINE_START_DATE, "priority": "LOW", "description": "Agriculture ETF"},
    "EEM": {"launch_date": date(2003, 4, 7), "start_date": BASELINE_START_DATE, "priority": "LOW", "description": "Emerging Markets ETF"},
    "EFA": {"launch_date": date(2001, 8, 14), "start_date": BASELINE_START_DATE, "priority": "LOW", "description": "EAFE ETF"},
    "FXI": {"launch_date": date(2011, 3, 29), "start_date": BASELINE_START_DATE, "priority": "LOW", "description": "China ETF"},
}

# Priority order for harvesting
PRIORITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]

# End date for all tickers
END_DATE = date(2025, 12, 31)

# 1-minute intraday data chunk size (max API limit)
CHUNK_DAYS = 120


def get_tickers_by_priority(priority: str) -> List[str]:
    """Get tickers by priority level."""
    return [
        ticker for ticker, config in TICKER_CONFIG.items()
        if config["priority"] == priority
    ]


def print_harvest_plan():
    """Print the harvest plan."""
    print("="*80)
    print("EODHD 1-MINUTE INTRADAY DATA HARVEST PLAN")
    print("="*80)
    print()
    print(f"Strategy: 120-day rolling windows (max API limit)")
    print(f"Interval: 1-minute")
    print(f"Baseline Start Date: {BASELINE_START_DATE} (verified working date)")
    print(f"End Date: {END_DATE}")
    print()
    print("Note: Using 2015-01-01 as baseline ensures consistent data availability")
    print("      across all tickers. TLT already harvested from 2004.")
    print()
    
    total_tickers = len(TICKER_CONFIG)
    completed = sum(1 for c in TICKER_CONFIG.values() if c.get("status") == "COMPLETE")
    remaining = total_tickers - completed
    
    print(f"Total Tickers: {total_tickers}")
    print(f"Completed: {completed}")
    print(f"Remaining: {remaining}")
    print()
    
    for priority in PRIORITY_ORDER:
        tickers = get_tickers_by_priority(priority)
        if not tickers:
            continue
        
        print(f"{priority} Priority ({len(tickers)} tickers):")
        print("-" * 80)
        for ticker in sorted(tickers):
            config = TICKER_CONFIG[ticker]
            status = config.get("status", "PENDING")
            start = config["start_date"]
            launch = config["launch_date"]
            
            if status == "COMPLETE":
                print(f"  {ticker:12} - {config['description']:50} [COMPLETE]")
            else:
                print(f"  {ticker:12} - {config['description']:50} [{start} to {END_DATE}]")
        print()


def harvest_tickers(priorities: List[str] = None, skip_completed: bool = True):
    """
    Harvest tickers by priority.
    
    Args:
        priorities: List of priorities to harvest (default: all)
        skip_completed: Skip tickers marked as COMPLETE
    """
    if priorities is None:
        priorities = PRIORITY_ORDER
    
    harvester = EODHDDataHarvester()
    
    total_harvested = 0
    total_skipped = 0
    total_errors = 0
    
    for priority in priorities:
        tickers = get_tickers_by_priority(priority)
        if not tickers:
            continue
        
        print("="*80)
        print(f"HARVESTING {priority} PRIORITY TICKERS")
        print("="*80)
        print()
        
        for ticker in sorted(tickers):
            config = TICKER_CONFIG[ticker]
            
            # Skip if already completed
            if skip_completed and config.get("status") == "COMPLETE":
                print(f"[SKIP] {ticker} - Already complete")
                total_skipped += 1
                continue
            
            start_date = config["start_date"]
            description = config["description"]
            
            print(f"[{priority}] {ticker} - {description}")
            print(f"  Date range: {start_date} to {END_DATE}")
            print(f"  Launch date: {config['launch_date']}")
            print()
            
            try:
                harvester.harvest_intraday_data(
                    symbols=[ticker],
                    start_date=start_date,
                    end_date=END_DATE,
                    interval='1m',
                    chunk_days=CHUNK_DAYS,
                    resume=True,
                )
                print(f"  [OK] {ticker} harvest complete")
                total_harvested += 1
                print()
                
            except Exception as e:
                print(f"  [ERROR] {ticker} harvest failed: {e}")
                total_errors += 1
                print()
                # Continue with next ticker
                continue
    
    print("="*80)
    print("HARVEST SUMMARY")
    print("="*80)
    print(f"Harvested: {total_harvested}")
    print(f"Skipped: {total_skipped}")
    print(f"Errors: {total_errors}")
    print("="*80)


def main():
    """Main harvest routine."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Harvest EODHD 1-minute intraday data")
    parser.add_argument(
        "--priority",
        choices=PRIORITY_ORDER,
        help="Harvest only this priority level"
    )
    parser.add_argument(
        "--priorities",
        nargs="+",
        choices=PRIORITY_ORDER,
        help="Harvest these priority levels"
    )
    parser.add_argument(
        "--tickers",
        nargs="+",
        help="Harvest specific tickers (e.g., SPY TLT XLK)"
    )
    parser.add_argument(
        "--plan",
        action="store_true",
        help="Show harvest plan and exit"
    )
    parser.add_argument(
        "--no-skip",
        action="store_true",
        help="Don't skip completed tickers"
    )
    
    args = parser.parse_args()
    
    # Show plan and exit
    if args.plan:
        print_harvest_plan()
        return
    
    # Harvest specific tickers
    if args.tickers:
        harvester = EODHDDataHarvester()
        for ticker in args.tickers:
            if ticker not in TICKER_CONFIG:
                print(f"[ERROR] Unknown ticker: {ticker}")
                continue
            
            config = TICKER_CONFIG[ticker]
            print(f"Harvesting {ticker} ({config['description']})...")
            harvester.harvest_intraday_data(
                symbols=[ticker],
                start_date=config["start_date"],
                end_date=END_DATE,
                interval='1m',
                chunk_days=CHUNK_DAYS,
                resume=True,
            )
        return
    
    # Determine priorities to harvest
    priorities = None
    if args.priority:
        priorities = [args.priority]
    elif args.priorities:
        priorities = args.priorities
    
    # Show plan first
    print_harvest_plan()
    print()
    
    # Confirm before starting
    if not args.no_skip:
        response = input("Start harvesting? (y/n): ").strip().lower()
        if response != 'y':
            print("Cancelled.")
            return
    
    # Harvest
    harvest_tickers(priorities=priorities, skip_completed=not args.no_skip)


if __name__ == "__main__":
    main()

