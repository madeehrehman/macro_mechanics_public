"""Unified data ingestion module for Macro Mechanics.

This module provides a single entry point for fetching and persisting
all data required by the three dashboard features:
- Economic Plumbing
- Wealth Effect
- Money Supply

Data sources:
- FRED API: ~40 economic series
- Yahoo Finance: MOVE, VIX, TLT, IEF, SHY, SPY
- Shiller Data (Yale): Historical P/E ratios
"""

from .unified_fetcher import UnifiedDataFetcher, DataIngestionResult

__all__ = ["UnifiedDataFetcher", "DataIngestionResult"]

