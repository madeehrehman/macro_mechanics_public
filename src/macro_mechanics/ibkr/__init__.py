"""IBKR connection module for Macro Mechanics.

For RL training data expansion, we can harvest historical data from IBKR.
This provides:
- Longer history (10+ years for most ETFs)
- More granular data (intraday if needed)
- Reliable institutional-grade data

USAGE:
    # From command line:
    python -m macro_mechanics.ibkr.data_harvester --years 10 --bar-size "1 day"
    
    # From Python:
    from macro_mechanics.ibkr.data_harvester import IBKRDataHarvester
    harvester = IBKRDataHarvester(port=7497)  # 7497=paper, 7496=live
    harvester.connect()
    data = harvester.harvest_all(duration="10 Y")
    harvester.disconnect()

REQUIREMENTS:
    pip install ib_insync
    TWS or IB Gateway running with API enabled (port 7497 for paper)
"""

from .data_harvester import IBKRDataHarvester, INSTRUMENTS, InstrumentConfig, INTRADAY_INSTRUMENTS
from .intraday_features import (
    IntradayState,
    IntradayBar,
    IntradayFeatureExtractor,
    TIME_WEIGHTS,
    INTRADAY_FEATURE_NAMES,
    create_intraday_augmented_state,
)
from .market_data_provider import IBKRMarketDataProvider

__all__ = [
    # Data harvesting
    "IBKRDataHarvester", 
    "INSTRUMENTS", 
    "InstrumentConfig",
    "INTRADAY_INSTRUMENTS",
    # Market data provider (replaces Yahoo Finance)
    "IBKRMarketDataProvider",
    # Intraday features
    "IntradayState",
    "IntradayBar", 
    "IntradayFeatureExtractor",
    "TIME_WEIGHTS",
    "INTRADAY_FEATURE_NAMES",
    "create_intraday_augmented_state",
]
