"""
Compile comprehensive list of all tickers needed for EODHD data ingestion.
Categorize by type and search for launch dates.
"""

import sys
sys.path.insert(0, 'src')

from datetime import date
from typing import Dict, List, Tuple
import pandas as pd

# Comprehensive ticker list from codebase analysis
TICKERS = {
    # Core Equity ETFs
    "Core Equity": {
        "SPY": {"description": "S&P 500 ETF", "priority": "CRITICAL"},
        "QQQ": {"description": "Nasdaq 100 ETF", "priority": "HIGH"},
        "IWM": {"description": "Russell 2000 ETF", "priority": "HIGH"},
        "RSP": {"description": "Equal Weight S&P 500 ETF", "priority": "MEDIUM"},
    },
    
    # Sector ETFs (SPDR Select Sector ETFs)
    "Sector ETFs": {
        "XLK": {"description": "Technology Sector ETF", "priority": "CRITICAL"},
        "XLY": {"description": "Consumer Discretionary ETF", "priority": "CRITICAL"},
        "XLP": {"description": "Consumer Staples ETF", "priority": "CRITICAL"},
        "XLU": {"description": "Utilities ETF", "priority": "CRITICAL"},
        "XLI": {"description": "Industrials ETF", "priority": "HIGH"},
        "XLF": {"description": "Financials ETF", "priority": "CRITICAL"},
        "XLE": {"description": "Energy ETF", "priority": "HIGH"},
        "XLV": {"description": "Healthcare ETF", "priority": "MEDIUM"},
        "XLB": {"description": "Materials ETF", "priority": "MEDIUM"},
        "XME": {"description": "Metals & Mining ETF", "priority": "HIGH"},
    },
    
    # Treasury/Bond ETFs
    "Treasury/Bond ETFs": {
        "TLT": {"description": "20+ Year Treasury Bond ETF", "priority": "CRITICAL"},
        "IEF": {"description": "7-10 Year Treasury Bond ETF", "priority": "HIGH"},
        "SHY": {"description": "1-3 Year Treasury Bond ETF", "priority": "MEDIUM"},
        "LQD": {"description": "Investment Grade Corporate Bond ETF", "priority": "MEDIUM"},
        "HYG": {"description": "High Yield Corporate Bond ETF", "priority": "MEDIUM"},
    },
    
    # Commodity ETFs
    "Commodity ETFs": {
        "GLD": {"description": "Gold ETF", "priority": "HIGH"},
        "USO": {"description": "Oil ETF", "priority": "HIGH"},
        "CPER": {"description": "Copper ETF", "priority": "MEDIUM"},
        "DBA": {"description": "Agriculture ETF", "priority": "LOW"},
    },
    
    # Crypto
    "Crypto": {
        "BTC-USD": {"description": "Bitcoin USD", "priority": "HIGH"},
    },
    
    # International ETFs
    "International ETFs": {
        "EEM": {"description": "Emerging Markets ETF", "priority": "LOW"},
        "EFA": {"description": "EAFE (Europe, Asia, Far East) ETF", "priority": "LOW"},
        "FXI": {"description": "China ETF", "priority": "LOW"},
    },
}

def print_ticker_list():
    """Print formatted ticker list."""
    print("="*80)
    print("COMPREHENSIVE TICKER LIST FOR EODHD DATA INGESTION")
    print("="*80)
    print()
    
    total_tickers = 0
    for category, tickers in TICKERS.items():
        print(f"{category}:")
        print("-" * 80)
        for ticker, info in tickers.items():
            print(f"  {ticker:12} - {info['description']:50} [{info['priority']}]")
            total_tickers += 1
        print()
    
    print("="*80)
    print(f"TOTAL TICKERS: {total_tickers}")
    print("="*80)
    print()
    
    # Priority breakdown
    priority_counts = {}
    for category, tickers in TICKERS.items():
        for ticker, info in tickers.items():
            priority = info['priority']
            priority_counts[priority] = priority_counts.get(priority, 0) + 1
    
    print("Priority Breakdown:")
    for priority in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]:
        count = priority_counts.get(priority, 0)
        print(f"  {priority:10}: {count:2} tickers")
    print()
    
    return TICKERS

def get_all_tickers_flat() -> List[str]:
    """Get flat list of all tickers."""
    all_tickers = []
    for category, tickers in TICKERS.items():
        all_tickers.extend(tickers.keys())
    return sorted(all_tickers)

def get_tickers_by_priority(priority: str) -> List[str]:
    """Get tickers by priority level."""
    tickers = []
    for category, ticker_dict in TICKERS.items():
        for ticker, info in ticker_dict.items():
            if info['priority'] == priority:
                tickers.append(ticker)
    return sorted(tickers)

if __name__ == "__main__":
    tickers = print_ticker_list()
    
    print("All Tickers (flat list):")
    print(", ".join(get_all_tickers_flat()))
    print()
    
    print("CRITICAL Priority Tickers:")
    print(", ".join(get_tickers_by_priority("CRITICAL")))
    print()
    
    print("Next: Search web for launch dates of each ticker")

