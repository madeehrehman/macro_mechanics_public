"""
EODHD (End-Of-Day Historical Data) API Integration

Provides market data from EODHD API to fill gaps in IBKR data.
Primary method: Intraday 5-minute bars (1990-2024).
"""

from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.eodhd.data_harvester import EODHDDataHarvester

__all__ = [
    "EODHDDataProvider",
    "EODHDDataHarvester",
]

