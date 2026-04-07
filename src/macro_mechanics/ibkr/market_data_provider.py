"""IBKR Market Data Provider - READ-ONLY from persisted database.

ARCHITECTURE:
- Data Harvester (data_harvester.py): Fetches from IBKR TWS API → persists to ibkr_price_data table
- This Provider (market_data_provider.py): Reads ONLY from ibkr_price_data table

This provider NEVER fetches live data. It only reads from the database.
Run the data harvester first to populate the database:
    python -m macro_mechanics.ibkr.data_harvester --years 25

Data Sources:
- ibkr_price_data table: SPY, TLT, VIX, GLD, USO, XLK, XLU, XLY, XLP, etc.
- FRED (via existing provider): Fed Funds, Yields, CPI, etc. (macro data stays with FRED)
"""

from __future__ import annotations

from datetime import datetime, date, timezone
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from loguru import logger
from sqlalchemy import create_engine, text


class IBKRMarketDataProvider:
    """Provides market data from IBKR database - replaces Yahoo Finance."""
    
    # Symbol mapping: Internal name -> IBKR symbol
    SYMBOL_MAP = {
        # Core indices
        "spy": "SPY",
        "qqq": "QQQ",
        "iwm": "IWM",
        "rsp": "RSP",  # Equal-weight S&P 500
        
        # Bonds
        "tlt": "TLT",
        "ief": "IEF",
        "shy": "SHY",
        "lqd": "LQD",  # Investment grade corporate
        "hyg": "HYG",  # High yield
        
        # Sectors
        "xlk": "XLK",  # Technology
        "xly": "XLY",  # Consumer Discretionary
        "xlp": "XLP",  # Consumer Staples
        "xlu": "XLU",  # Utilities
        "xli": "XLI",  # Industrials
        "xlf": "XLF",  # Financials
        "xle": "XLE",  # Energy
        "xlv": "XLV",  # Healthcare
        "xlb": "XLB",  # Materials
        "xme": "XME",  # Metals & Mining
        
        # Commodities
        "gld": "GLD",  # Gold
        "gold": "GLD",
        "uso": "USO",  # Oil
        "oil": "USO",
        "cper": "CPER",  # Copper
        "copper": "CPER",
        "dba": "DBA",  # Agriculture
        
        # Volatility
        "vix": "VIX",
        
        # International
        "eem": "EEM",  # Emerging Markets
        "efa": "EFA",  # EAFE
        "fxi": "FXI",  # China
    }
    
    def __init__(self, database_url: Optional[str] = None):
        """
        Initialize IBKR market data provider.
        
        Args:
            database_url: PostgreSQL connection string. If None, uses config.
        """
        self._engine = None
        self._database_url = database_url
        self._cache: Dict[str, pd.DataFrame] = {}
        self._cache_loaded = False
    
    @property
    def engine(self):
        """Lazy-load database engine."""
        if self._engine is None:
            if self._database_url:
                self._engine = create_engine(self._database_url)
            else:
                from macro_mechanics.config import Config
                config = Config()
                self._engine = create_engine(config.database.marketdata_url)
        return self._engine
    
    def _load_all_data(self) -> None:
        """Load all IBKR data into memory cache for fast access."""
        if self._cache_loaded:
            return
        
        try:
            from macro_mechanics.database.models import MARKETDATA_SCHEMA
            
            query = f"""
                SELECT symbol, date, open, high, low, close, volume
                FROM {MARKETDATA_SCHEMA}.ibkr_price_data
                WHERE bar_size = '1 day'
                ORDER BY symbol, date
            """
            
            df = pd.read_sql(text(query), self.engine)
            
            if len(df) > 0:
                # Convert date to datetime for consistency
                df['date'] = pd.to_datetime(df['date'])
                
                # Cache by symbol
                for symbol in df['symbol'].unique():
                    symbol_df = df[df['symbol'] == symbol].copy()
                    symbol_df = symbol_df.set_index('date').sort_index()
                    self._cache[symbol] = symbol_df
                
                logger.info(f"IBKR MarketData: Loaded {len(df):,} rows for {len(self._cache)} symbols")
                self._cache_loaded = True
            else:
                logger.warning("No IBKR data found in database")
                
        except Exception as e:
            logger.error(f"Failed to load IBKR data: {e}")
    
    def get_price_data(
        self,
        symbol: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.DataFrame]:
        """
        Get OHLCV price data for a symbol.
        
        Args:
            symbol: Symbol name (e.g., 'spy', 'tlt', 'xlk')
            start_date: Start date (optional)
            end_date: End date (optional)
        
        Returns:
            DataFrame with columns: open, high, low, close, volume
            Index: date (datetime)
        """
        self._load_all_data()
        
        # Map internal name to IBKR symbol
        ibkr_symbol = self.SYMBOL_MAP.get(symbol.lower(), symbol.upper())
        
        if ibkr_symbol not in self._cache:
            logger.warning(f"No IBKR data for symbol: {ibkr_symbol}")
            return None
        
        df = self._cache[ibkr_symbol].copy()
        
        # Filter date range
        if start_date:
            if isinstance(start_date, date) and not isinstance(start_date, datetime):
                start_date = datetime.combine(start_date, datetime.min.time())
            df = df[df.index >= pd.Timestamp(start_date)]
        
        if end_date:
            if isinstance(end_date, date) and not isinstance(end_date, datetime):
                end_date = datetime.combine(end_date, datetime.max.time())
            df = df[df.index <= pd.Timestamp(end_date)]
        
        return df
    
    def get_close_series(
        self,
        symbol: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.Series]:
        """Get just the close price as a Series."""
        df = self.get_price_data(symbol, start_date, end_date)
        if df is not None and 'close' in df.columns:
            return df['close']
        return None
    
    def get_spy_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.DataFrame]:
        """Get SPY data with daily returns - compatible with WealthEffectDataProvider."""
        df = self.get_price_data("SPY", start_date, end_date)
        if df is None:
            return None
        
        result = df[['close']].copy()
        result.columns = ['Close']
        result['Date'] = result.index
        result['daily_return'] = result['Close'].pct_change() * 100
        result = result.reset_index(drop=True)
        
        logger.debug(f"IBKR SPY: {len(result)} rows from {result['Date'].min()} to {result['Date'].max()}")
        return result[['Date', 'Close', 'daily_return']]
    
    def get_tlt_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.DataFrame]:
        """Get TLT data with daily returns - compatible with WealthEffectDataProvider."""
        df = self.get_price_data("TLT", start_date, end_date)
        if df is None:
            return None
        
        result = pd.DataFrame()
        result['Date'] = df.index
        result['Open'] = df['open'].values
        result['High'] = df['high'].values
        result['Low'] = df['low'].values
        result['Close'] = df['close'].values
        result['Volume'] = df['volume'].values
        result['daily_return'] = result['Close'].pct_change() * 100
        result['rolling_52w_low'] = result['Close'].rolling(window=252, min_periods=20).min()
        result['rolling_52w_high'] = result['Close'].rolling(window=252, min_periods=20).max()
        result = result.reset_index(drop=True)
        
        logger.debug(f"IBKR TLT: {len(result)} rows from {result['Date'].min()} to {result['Date'].max()}")
        return result
    
    def get_vix_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.DataFrame]:
        """Get VIX data - compatible with WealthEffectDataProvider."""
        df = self.get_price_data("VIX", start_date, end_date)
        if df is None:
            return None
        
        result = pd.DataFrame()
        result['Date'] = df.index
        result['vix'] = df['close'].values
        result = result.reset_index(drop=True)
        
        logger.debug(f"IBKR VIX: {len(result)} rows from {result['Date'].min()} to {result['Date'].max()}")
        return result
    
    def get_sector_data(
        self,
        sector: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.DataFrame]:
        """
        Get sector ETF data with price and momentum features.
        
        Args:
            sector: Sector ticker (e.g., 'xlk', 'xlu', 'xly')
        """
        df = self.get_price_data(sector, start_date, end_date)
        if df is None:
            return None
        
        sector_lower = sector.lower()
        
        result = pd.DataFrame()
        result['Date'] = df.index
        result[f'{sector_lower}_price'] = df['close'].values
        result[f'{sector_lower}_volume'] = df['volume'].values
        
        # Calculate momentum features
        close = df['close']
        result[f'{sector_lower}_momentum_5d'] = close.pct_change(5).values * 100
        result[f'{sector_lower}_momentum_20d'] = close.pct_change(20).values * 100
        result[f'{sector_lower}_rsi_14d'] = self._calculate_rsi(close, 14).values
        
        result = result.reset_index(drop=True)
        return result
    
    def get_commodity_data(
        self,
        commodity: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.DataFrame]:
        """
        Get commodity ETF data with price and momentum features.
        
        Args:
            commodity: Commodity name (e.g., 'gold', 'oil', 'copper')
        """
        df = self.get_price_data(commodity, start_date, end_date)
        if df is None:
            return None
        
        name = commodity.lower()
        
        result = pd.DataFrame()
        result['Date'] = df.index
        result[f'{name}_price'] = df['close'].values
        
        # Calculate momentum features
        close = df['close']
        result[f'{name}_momentum_20d'] = close.pct_change(20).values * 100
        result[f'{name}_velocity_zscore'] = self._calculate_velocity_zscore(close).values
        result[f'{name}_rsi_14d'] = self._calculate_rsi(close, 14).values
        
        result = result.reset_index(drop=True)
        return result
    
    def get_all_market_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get comprehensive market data merged on date.
        
        Returns DataFrame with:
        - SPY, TLT, VIX data
        - Sector ETF data (XLK, XLU, XLY, XLP, XLI, XLF, XME, RSP)
        - Commodity data (GLD, USO, CPER)
        """
        self._load_all_data()
        
        # Start with SPY as the base
        spy_df = self.get_spy_data(start_date, end_date)
        if spy_df is None:
            logger.error("No SPY data available from IBKR")
            return pd.DataFrame()
        
        result = spy_df.rename(columns={'Close': 'spy_close'})
        result['spy_momentum_20d'] = result['spy_close'].pct_change(20) * 100
        
        # Add TLT
        tlt_df = self.get_tlt_data(start_date, end_date)
        if tlt_df is not None:
            tlt_merge = tlt_df[['Date', 'Close']].rename(columns={'Close': 'tlt_close'})
            result = result.merge(tlt_merge, on='Date', how='left')
        
        # Add VIX
        vix_df = self.get_vix_data(start_date, end_date)
        if vix_df is not None:
            result = result.merge(vix_df, on='Date', how='left')
        
        # Add sectors
        sectors = ['xlk', 'xlu', 'xly', 'xlp', 'xli', 'xlf', 'xme', 'rsp']
        for sector in sectors:
            sector_df = self.get_sector_data(sector, start_date, end_date)
            if sector_df is not None:
                result = result.merge(sector_df, on='Date', how='left')
        
        # Add commodities
        commodities = ['gold', 'oil', 'copper']
        for commodity in commodities:
            comm_df = self.get_commodity_data(commodity, start_date, end_date)
            if comm_df is not None:
                result = result.merge(comm_df, on='Date', how='left')
        
        # Sort and forward-fill
        result = result.sort_values('Date').reset_index(drop=True)
        
        logger.info(f"IBKR All Market Data: {len(result)} rows, {len(result.columns)} columns")
        logger.info(f"Date range: {result['Date'].min()} to {result['Date'].max()}")
        
        return result
    
    def _calculate_rsi(self, series: pd.Series, period: int = 14) -> pd.Series:
        """Calculate RSI indicator."""
        delta = series.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        
        avg_gain = gain.rolling(window=period, min_periods=1).mean()
        avg_loss = loss.rolling(window=period, min_periods=1).mean()
        
        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))
        return rsi.fillna(50)
    
    def _calculate_velocity_zscore(self, series: pd.Series, window: int = 63) -> pd.Series:
        """Calculate velocity (rate of change) z-score."""
        returns = series.pct_change(5) * 100  # 5-day momentum
        mean = returns.rolling(window=window, min_periods=20).mean()
        std = returns.rolling(window=window, min_periods=20).std()
        zscore = (returns - mean) / std.replace(0, np.nan)
        return zscore.fillna(0).clip(-4, 4)
    
    def get_available_symbols(self) -> List[str]:
        """Get list of available symbols in database."""
        self._load_all_data()
        return list(self._cache.keys())
    
    def get_symbol_date_range(self, symbol: str) -> Optional[tuple]:
        """Get date range for a symbol."""
        self._load_all_data()
        ibkr_symbol = self.SYMBOL_MAP.get(symbol.lower(), symbol.upper())
        
        if ibkr_symbol not in self._cache:
            return None
        
        df = self._cache[ibkr_symbol]
        return (df.index.min(), df.index.max())

