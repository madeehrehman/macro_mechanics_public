"""Feature Engineering Pipeline for Market Regime Classification.

This module creates the feature matrix used for training the regime classifier.
Features are designed based on research into what drives market regimes:

Primary Features (6):
1. move_percentile     - MOVE Index percentile (1Y lookback) - bond stress
2. vix_percentile      - VIX percentile (1Y lookback) - equity stress  
3. cpi_yoy             - CPI Year-over-Year % - inflation level
4. curve_10y2y         - 10Y-2Y Treasury spread - yield curve shape
5. fed_funds           - Fed Funds Rate - policy stance
6. spy_tlt_corr        - SPY-TLT 20D correlation - cross-asset regime

Derived Features (6):
7. move_vix_ratio      - MOVE/VIX - bond vs equity stress balance
8. hy_spread_change    - HY OAS 20D change - credit dynamics
9. curve_slope_change  - 10Y-2Y 20D change - curve dynamics
10. cpi_momentum       - CPI 3M change - inflation direction
11. real_rate          - Fed Funds - CPI YoY - policy tightness
12. vix_acceleration   - VIX percentile 5D change - fear momentum
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from loguru import logger
from sqlalchemy import and_

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from macro_mechanics.wealth_effect.fed_sentiment_provider import FedSentimentProvider
from macro_mechanics.wealth_effect.ground_truth_regimes import (
    GROUND_TRUTH_REGIMES,
    MarketRegime,
    get_regime_label,
    get_regime_action_index,  # 8-to-6 regime mapping
)
from macro_mechanics.wealth_effect.historical_pe import get_extended_cape_data
from macro_mechanics.economic_plumbing.data_provider import EconomicPlumbingDataProvider
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.ibkr import IBKRMarketDataProvider
from sqlalchemy import and_

# Wavelet features for temporal decomposition
try:
    from macro_mechanics.wealth_effect.wavelet_features import (
        WaveletFeatureEngineer,
        WAVELET_FEATURE_COLUMNS,
        PYWT_AVAILABLE,
    )
except ImportError:
    PYWT_AVAILABLE = False
    WaveletFeatureEngineer = None
    WAVELET_FEATURE_COLUMNS = []

# Intraday wavelet features (5-min bars)
try:
    from macro_mechanics.wealth_effect.intraday_wavelet_features import (
        IntradayWaveletEngineer,
        INTRADAY_WAVELET_FEATURES,
        add_intraday_wavelet_features,
    )
    INTRADAY_WAVELET_AVAILABLE = PYWT_AVAILABLE
except ImportError:
    INTRADAY_WAVELET_AVAILABLE = False
    IntradayWaveletEngineer = None
    INTRADAY_WAVELET_FEATURES = []
    add_intraday_wavelet_features = None


@dataclass
class FeatureConfig:
    """Configuration for feature engineering."""
    
    # Percentile lookback windows (in trading days, ~252 = 1 year)
    move_percentile_window: int = 252
    vix_percentile_window: int = 252
    
    # Momentum/change windows
    correlation_window: int = 20
    spread_change_window: int = 20
    cpi_momentum_window: int = 3  # months
    vix_acceleration_window: int = 5
    
    # Percentile thresholds for features
    high_vol_percentile: float = 80.0
    low_vol_percentile: float = 20.0


class RegimeFeaturePipeline:
    """
    Build feature matrix for regime classification.
    
    Combines structured data from:
    - IBKR: All market data (SPY, TLT, VIX, sectors, commodities)
    - FRED: Macro data (Fed Funds, yields, CPI, etc.)
    
    IBKR data replaces Yahoo Finance for superior coverage (2001+) and reliability.
    """
    
    def __init__(
        self,
        database_settings: DatabaseSettings,
        config: Optional[FeatureConfig] = None,
        include_fed_sentiment: bool = True,
        include_strategic_features: bool = True,
    ):
        self.database_settings = database_settings
        self.data_provider = WealthEffectDataProvider(database_settings)
        self.ibkr_provider = IBKRMarketDataProvider()  # IBKR replaces yfinance
        self.config = config or FeatureConfig()
        self.include_fed_sentiment = include_fed_sentiment
        self.include_strategic_features = include_strategic_features
        self.fed_sentiment_provider = None
        if include_fed_sentiment:
            self.fed_sentiment_provider = FedSentimentProvider(database_settings)
        self.liquidity_provider = None
        if include_strategic_features:
            self.liquidity_provider = EconomicPlumbingDataProvider(database_settings)
        
    def build_feature_matrix(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        include_labels: bool = True,
    ) -> pd.DataFrame:
        """
        Build the complete feature matrix for training/inference.
        
        Args:
            start_date: Start of date range (default: 2016-01-01)
            end_date: End of date range (default: today)
            include_labels: Whether to include ground truth regime labels
            
        Returns:
            DataFrame with columns:
            - date: The date
            - [12 feature columns]
            - regime (if include_labels=True): Ground truth label
        """
        if start_date is None:
            start_date = date(2016, 1, 1)
        if end_date is None:
            end_date = date.today()
            
        logger.info(f"Building feature matrix from {start_date} to {end_date}")
        
        # Step 1: Fetch raw data
        df_raw = self._fetch_raw_data(start_date, end_date)
        if df_raw.empty:
            logger.error("No raw data available")
            return pd.DataFrame()
        
        logger.info(f"Fetched {len(df_raw)} rows of raw data")
        
        # Step 2: Engineer features
        df_features = self._engineer_features(df_raw)
        
        # Step 2.5: Add Fed sentiment features if enabled
        if self.include_fed_sentiment and self.fed_sentiment_provider:
            df_features = self._add_fed_sentiment_features(df_features, start_date, end_date)
        
        # Step 2.6: Add strategic enhancement features if enabled
        if self.include_strategic_features:
            df_features = self._add_strategic_features(df_features, start_date, end_date)
        
        # Step 2.7: Add commodities/crypto early warning sensors
        df_features = self._add_commodities_crypto_features(df_features, start_date, end_date)
        
        # Step 2.8: Add sector rotation features
        df_features = self._add_sector_rotation_features(df_features, start_date, end_date)
        
        # Step 2.9: Add variance-preserving features (252-day Z-scores, 1-year deltas)
        df_features = self._add_variance_preserving_features(df_features)
        
        # Step 2.10: Add wavelet decomposition features (temporal multi-scale analysis)
        df_features = self._add_wavelet_features(df_features)
        
        # Step 2.11: Add intraday wavelet features (5-min bar decomposition)
        df_features = self._add_intraday_wavelet_features(df_features, start_date, end_date)
        
        # Step 3: Add ground truth labels if requested
        if include_labels:
            df_features = self._add_ground_truth_labels(df_features)
        
        # Step 4: Clean up - drop rows with NaN in critical features
        # Note: spy_tlt_corr removed from critical list because TLT data only goes back to 2016
        # This allows using the full dataset from 2001 (where VIX starts in 2005)
        critical_features = [
            'vix_percentile',  # VIX available from 2005
            'cpi_yoy',         # CPI from FRED, available back to 1950s
            'curve_10y2y',     # Treasury yields, available back to 1960s
            'fed_funds',       # Fed Funds, available back to 1950s
        ]
        # Note: move_percentile removed - MOVE only from ~2003
        # Note: spy_tlt_corr removed - TLT only from 2016
        available_critical = [f for f in critical_features if f in df_features.columns]
        
        before_drop = len(df_features)
        df_features = df_features.dropna(subset=available_critical)
        dropped = before_drop - len(df_features)
        if dropped > 0:
            logger.info(f"Dropped {dropped} rows with missing critical features")
        
        logger.info(f"Final feature matrix: {len(df_features)} rows, {len(df_features.columns)} columns")
        
        return df_features
    
    def _fetch_raw_data(
        self,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """
        Fetch all raw data needed for feature engineering.
        
        Returns merged DataFrame with columns from multiple sources.
        """
        # Convert to datetime for data provider
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())
        
        # Get MOVE/TLT/SPY/VIX merged data
        df_market = self.data_provider.get_move_tlt_merged()
        if df_market is None or df_market.empty:
            logger.warning("No MOVE/TLT data available")
            return pd.DataFrame()
        
        # Ensure Date column is date type
        if 'Date' in df_market.columns:
            df_market['Date'] = pd.to_datetime(df_market['Date']).dt.date
        
        # Get regime data (Fed Funds, CPI, yields)
        df_regime = self.data_provider.get_regime_data(start_dt, end_dt)
        if df_regime is None or df_regime.empty:
            logger.warning("No regime data available")
            return pd.DataFrame()
        
        # Ensure Date column is date type
        if 'Date' in df_regime.columns:
            df_regime['Date'] = pd.to_datetime(df_regime['Date']).dt.date
        
        # Merge on Date
        df_merged = pd.merge(
            df_market,
            df_regime,
            on='Date',
            how='outer',
        )
        
        # Filter date range
        df_merged = df_merged[
            (df_merged['Date'] >= start_date) &
            (df_merged['Date'] <= end_date)
        ]
        
        df_merged = df_merged.sort_values('Date').reset_index(drop=True)
        
        logger.info(f"Raw data columns: {list(df_merged.columns)}")
        logger.info(f"Raw data date range: {df_merged['Date'].min()} to {df_merged['Date'].max()}")
        
        return df_merged
    
    def _engineer_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Engineer all features from raw data.
        
        Args:
            df: Raw data DataFrame
            
        Returns:
            DataFrame with engineered features
        """
        df = df.copy()
        
        # Rename date column for consistency
        if 'Date' in df.columns:
            df = df.rename(columns={'Date': 'date'})
        
        # Handle duplicate columns from merge (prefer _x version, or _y if _x not available)
        # This handles cases like fed_funds_x, fed_funds_y from double merge
        for base_col in ['fed_funds', 'yield_3m', 'yield_6m', 'yield_2y', 'yield_5y', 'yield_10y', 'yield_30y',
                         'cpi_headline_yoy', 'cpi_core_yoy', 'spread_2y_3m', 'spread_2y_6m', 'spread_2y_5y',
                         'spread_2y_10y', 'spread_2y_30y', 'spread_5y_2y', 'spread_5y_10y', 'spread_5y_30y',
                         'spread_10y_3m', 'spread_10y_6m', 'spread_10y_2y', 'spread_10y_5y', 'spread_10y_30y',
                         'spread_30y_10y', 'spread_30y_5y', 'spread_30y_2y', 'spread_3m_10y']:
            col_x = f'{base_col}_x'
            col_y = f'{base_col}_y'
            
            if col_x in df.columns and base_col not in df.columns:
                df[base_col] = df[col_x]
            elif col_y in df.columns and base_col not in df.columns:
                df[base_col] = df[col_y]
        
        # =================================================================
        # PRIMARY FEATURES
        # =================================================================
        
        # 1. MOVE Percentile (rolling 1Y)
        if 'move_index' in df.columns:
            df['move_percentile'] = df['move_index'].rolling(
                window=self.config.move_percentile_window,
                min_periods=50  # Require at least 50 days
            ).apply(lambda x: (x.iloc[-1] > x[:-1]).sum() / len(x[:-1]) * 100, raw=False)
        else:
            logger.warning("move_index not found in data")
            df['move_percentile'] = np.nan
        
        # 2. VIX Percentile (rolling 1Y)
        if 'vix' in df.columns:
            df['vix_percentile'] = df['vix'].rolling(
                window=self.config.vix_percentile_window,
                min_periods=50
            ).apply(lambda x: (x.iloc[-1] > x[:-1]).sum() / len(x[:-1]) * 100, raw=False)
        else:
            logger.warning("vix not found in data")
            df['vix_percentile'] = np.nan
        
        # 3. CPI YoY - already calculated in data provider
        if 'cpi_headline_yoy' in df.columns:
            df['cpi_yoy'] = df['cpi_headline_yoy']
        else:
            logger.warning("cpi_headline_yoy not found in data")
            df['cpi_yoy'] = np.nan
        
        # 4. Yield Curve 10Y-2Y Spread
        if 'yield_10y' in df.columns and 'yield_2y' in df.columns:
            df['curve_10y2y'] = df['yield_10y'] - df['yield_2y']
        elif 'spread_2y_10y' in df.columns:
            # Reverse the sign (data has 2y-10y, we want 10y-2y)
            df['curve_10y2y'] = -df['spread_2y_10y']
        else:
            logger.warning("Yield spread data not found")
            df['curve_10y2y'] = np.nan
        
        # 4b. Yield Curve 10Y-3M Spread (NY Fed preferred recession predictor)
        # Estrella & Mishkin (1996): 10Y-3M has best recession prediction power
        if 'yield_10y' in df.columns and 'yield_3m' in df.columns:
            df['curve_10y3m'] = df['yield_10y'] - df['yield_3m']
        else:
            # Fallback to 10y-2y if 3M not available
            df['curve_10y3m'] = df.get('curve_10y2y', np.nan)
        
        # 5. Fed Funds Rate
        if 'fed_funds' in df.columns:
            # Already have it
            pass
        else:
            logger.warning("fed_funds not found in data")
            df['fed_funds'] = np.nan
        
        # 6. SPY-TLT Correlation (20D rolling)
        if 'correlation_20d' in df.columns:
            df['spy_tlt_corr'] = df['correlation_20d']
        elif 'spy_return' in df.columns and 'tlt_return' in df.columns:
            df['spy_tlt_corr'] = df['spy_return'].rolling(
                window=self.config.correlation_window,
                min_periods=10
            ).corr(df['tlt_return'])
        else:
            logger.warning("Correlation data not found")
            df['spy_tlt_corr'] = np.nan
        
        # =================================================================
        # DERIVED FEATURES
        # =================================================================
        
        # 7. MOVE/VIX Ratio - high = bond stress dominates
        if 'move_index' in df.columns and 'vix' in df.columns:
            # Normalize MOVE (typically 50-150) and VIX (typically 10-50)
            df['move_vix_ratio'] = df['move_index'] / df['vix'].replace(0, np.nan)
        else:
            df['move_vix_ratio'] = np.nan
        
        # 8. HY Spread Change (20D) - would need HY data, use proxy
        # For now, use MOVE change as proxy for credit stress
        if 'move_index' in df.columns:
            df['hy_spread_change'] = df['move_index'].diff(
                periods=self.config.spread_change_window
            )
        else:
            df['hy_spread_change'] = np.nan
        
        # 8b. HY Spread Level (approximation from MOVE)
        # MOVE ~80 ≈ HY spread ~4% (normal)
        # MOVE ~120 ≈ HY spread ~5.5% (elevated)
        # MOVE ~180 ≈ HY spread ~8% (stress)
        # Linear approximation: hy_spread ≈ 2.0 + (MOVE - 50) * 0.04
        if 'move_index' in df.columns:
            df['hy_spread'] = 2.0 + (df['move_index'] - 50) * 0.04
            df['hy_spread'] = df['hy_spread'].clip(lower=2.5, upper=12.0)
        else:
            df['hy_spread'] = 4.0  # Default normal spread
        
        # 9. Curve Slope Change (20D)
        if 'curve_10y2y' in df.columns:
            df['curve_slope_change'] = df['curve_10y2y'].diff(
                periods=self.config.spread_change_window
            )
        else:
            df['curve_slope_change'] = np.nan
        
        # 10. CPI Momentum (3M change) - need to be careful with monthly data
        if 'cpi_yoy' in df.columns:
            # Approximate 3 months = ~63 trading days
            df['cpi_momentum'] = df['cpi_yoy'].diff(periods=63)
        else:
            df['cpi_momentum'] = np.nan
        
        # 11. Real Rate (Fed Funds - CPI YoY)
        if 'fed_funds' in df.columns and 'cpi_yoy' in df.columns:
            df['real_rate'] = df['fed_funds'] - df['cpi_yoy']
        else:
            df['real_rate'] = np.nan
        
        # 12. VIX Acceleration (5D percentile change)
        if 'vix_percentile' in df.columns:
            df['vix_acceleration'] = df['vix_percentile'].diff(
                periods=self.config.vix_acceleration_window
            )
        else:
            df['vix_acceleration'] = np.nan
        
        # =================================================================
        # SELECT FINAL FEATURES
        # =================================================================
        
        feature_columns = [
            'date',
            # Primary features
            'move_percentile',
            'vix_percentile', 
            'cpi_yoy',
            'curve_10y2y',
            'curve_10y3m',          # NEW: NY Fed recession predictor
            'fed_funds',
            'spy_tlt_corr',
            # Derived features
            'move_vix_ratio',
            'hy_spread_change',
            'hy_spread',            # NEW: HY spread level (from MOVE proxy)
            'curve_slope_change',
            'cpi_momentum',
            'real_rate',
            'vix_acceleration',
            # STRATEGIC ENHANCEMENT: Valuation Gravity (Task 1)
            'cape_ratio',
            'fed_model_spread',
            # STRATEGIC ENHANCEMENT: Liquidity Velocity (Task 2)
            'net_liquidity',
            'net_liquidity_4w_roc',
            'fed_balance_sheet',
            'tga_balance',
            'rrp_balance',
            # STRATEGIC ENHANCEMENT: Volatility Surface (Task 3)
            'vxv_vix_ratio',
            'skew_index',
            # Raw values (for reference/debugging)
            'move_index',
            'vix',
            'yield_10y',
            'yield_2y',
            'yield_3m',             # NEW: 3M yield for curve_10y3m
            # Returns (needed for RL environment rewards)
            'spy_return',
            'tlt_return',
        ]
        
        # Only keep columns that exist
        available_columns = [c for c in feature_columns if c in df.columns]
        df_features = df[available_columns].copy()
        
        logger.info(f"Engineered features: {list(df_features.columns)}")
        
        return df_features
    
    def _add_fed_sentiment_features(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """
        Add Fed sentiment features to the feature matrix.
        
        Args:
            df: Feature DataFrame with 'date' column
            start_date: Start of date range
            end_date: End of date range
            
        Returns:
            DataFrame with added Fed sentiment columns
        """
        if not self.fed_sentiment_provider:
            logger.warning("Fed sentiment provider not available")
            # Add default/neutral values
            df['fed_hawkish_score'] = 0.0
            df['fed_rate_direction'] = 0.0
            df['fed_inflation_concern'] = 0.0
            return df
        
        try:
            # Get aggregated sentiment
            sentiment_df = self.fed_sentiment_provider.get_aggregated_sentiment(
                start_date=start_date,
                end_date=end_date,
                window_days=30,
            )
            
            if sentiment_df.empty:
                logger.warning("No Fed sentiment data available - using defaults")
                df['fed_hawkish_score'] = 0.0
                df['fed_rate_direction'] = 0.0
                df['fed_inflation_concern'] = 0.0
                return df
            
            # Ensure date column is date type
            if 'date' in sentiment_df.columns:
                sentiment_df['date'] = pd.to_datetime(sentiment_df['date']).dt.date
            
            # Merge on date
            df = pd.merge(
                df,
                sentiment_df[['date', 'hawkish_score', 'rate_direction', 'inflation_concern']],
                on='date',
                how='left',
            )
            
            # Rename columns
            df = df.rename(columns={
                'hawkish_score': 'fed_hawkish_score',
                'rate_direction': 'fed_rate_direction',
                'inflation_concern': 'fed_inflation_concern',
            })
            
            # Fill NaN with defaults (no sentiment data available)
            df['fed_hawkish_score'] = df['fed_hawkish_score'].fillna(0.0)
            df['fed_rate_direction'] = df['fed_rate_direction'].fillna(0.0)
            df['fed_inflation_concern'] = df['fed_inflation_concern'].fillna(0.0)
            
            logger.info(f"Added Fed sentiment features: {df[['fed_hawkish_score', 'fed_rate_direction', 'fed_inflation_concern']].notna().sum().sum()} values")
            
        except Exception as e:
            logger.error(f"Failed to add Fed sentiment features: {e}")
            # Add defaults on error
            df['fed_hawkish_score'] = 0.0
            df['fed_rate_direction'] = 0.0
            df['fed_inflation_concern'] = 0.0
        
        return df
    
    def _add_strategic_features(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """
        Add strategic enhancement features:
        - Task 1: CAPE Ratio, Fed Model Spread
        - Task 2: Net Liquidity, Fed BS, TGA, RRP, 4W ROC
        - Task 3: VXV/VIX Ratio, Skew Index
        
        Args:
            df: Feature DataFrame with 'date' column
            start_date: Start of date range
            end_date: End of date range
            
        Returns:
            DataFrame with added strategic feature columns
        """
        from datetime import timezone
        from macro_mechanics.wealth_effect.historical_pe import get_extended_cape_data
        from macro_mechanics.economic_plumbing.data_provider import EconomicPlumbingDataProvider
        from macro_mechanics.database.models import MacroSeriesValue
        from macro_mechanics.database.session import marketdata_session_scope
        from sqlalchemy import and_
        
        df = df.copy()
        
        # Ensure date is datetime for merging
        if 'date' in df.columns:
            df['date_dt'] = pd.to_datetime(df['date'])
        else:
            logger.warning("No 'date' column found for strategic features")
            return df
        
        # =================================================================
        # TASK 1: VALUATION GRAVITY (CAPE Ratio, Fed Model Spread)
        # =================================================================
        try:
            logger.info("Fetching CAPE data for valuation features...")
            start_dt = datetime.combine(start_date, datetime.min.time()).replace(tzinfo=timezone.utc)
            end_dt = datetime.combine(end_date, datetime.max.time()).replace(tzinfo=timezone.utc)
            
            cape_df = get_extended_cape_data(start_dt, end_dt)
            
            if not cape_df.empty:
                # Forward-fill monthly CAPE to daily
                cape_df = cape_df.set_index('date')
                cape_df = cape_df.resample('D').ffill()  # Forward-fill to daily
                cape_df = cape_df.reset_index()
                # Convert to naive datetime for merging (remove timezone)
                cape_df['date_dt'] = pd.to_datetime(cape_df['date']).dt.tz_localize(None) if cape_df['date'].dtype.tz else pd.to_datetime(cape_df['date'])
                
                # Merge CAPE
                df = pd.merge(
                    df,
                    cape_df[['date_dt', 'pe10', 'rate_gs10']],
                    on='date_dt',
                    how='left',
                )
                
                # Rename CAPE column
                df = df.rename(columns={'pe10': 'cape_ratio'})
                
                # Calculate Fed Model Spread: Earnings Yield - 10Y Yield
                # Earnings Yield = 1 / CAPE * 100
                if 'cape_ratio' in df.columns and 'yield_10y' in df.columns:
                    # Use CAPE if available, otherwise use yield_10y from regime data
                    earnings_yield = (1.0 / df['cape_ratio'].replace(0, np.nan)) * 100
                    # Use rate_gs10 from CAPE data if available, otherwise yield_10y
                    ten_y_yield = df['rate_gs10'].fillna(df['yield_10y'])
                    df['fed_model_spread'] = earnings_yield - ten_y_yield
                elif 'cape_ratio' in df.columns and 'rate_gs10' in df.columns:
                    earnings_yield = (1.0 / df['cape_ratio'].replace(0, np.nan)) * 100
                    df['fed_model_spread'] = earnings_yield - df['rate_gs10']
                else:
                    df['fed_model_spread'] = np.nan
                
                logger.info(f"Added CAPE data: {df['cape_ratio'].notna().sum()} values")
            else:
                logger.warning("No CAPE data available - using defaults")
                df['cape_ratio'] = 20.0  # Historical average
                df['fed_model_spread'] = 0.0
        except Exception as e:
            logger.error(f"Failed to add CAPE features: {e}")
            df['cape_ratio'] = 20.0
            df['fed_model_spread'] = 0.0
        
        # =================================================================
        # TASK 2: LIQUIDITY VELOCITY (Net Liquidity, Fed BS, TGA, RRP)
        # =================================================================
        try:
            if self.liquidity_provider:
                logger.info("Fetching liquidity data...")
                start_dt = datetime.combine(start_date, datetime.min.time()).replace(tzinfo=timezone.utc)
                end_dt = datetime.combine(end_date, datetime.max.time()).replace(tzinfo=timezone.utc)
                
                liq_df = self.liquidity_provider.get_liquidity_data(start_dt, end_dt)
                
                if not liq_df.empty:
                    # Ensure timestamp is datetime (remove timezone for merging)
                    liq_df['date_dt'] = pd.to_datetime(liq_df['timestamp']).dt.tz_localize(None) if pd.api.types.is_datetime64tz_dtype(liq_df['timestamp']) else pd.to_datetime(liq_df['timestamp'])
                    
                    # Calculate 4W ROC (20 trading days ≈ 4 weeks)
                    liq_df = liq_df.sort_values('date_dt')
                    if 'net_liquidity' in liq_df.columns:
                        liq_df['net_liquidity_4w_roc'] = liq_df['net_liquidity'].pct_change(periods=20) * 100
                    
                    # Merge liquidity data
                    merge_cols = ['date_dt', 'net_liquidity', 'net_liquidity_4w_roc', 
                                 'fed_balance_sheet', 'tga', 'reverse_repo']
                    available_cols = [col for col in merge_cols if col in liq_df.columns]
                    
                    df = pd.merge(
                        df,
                        liq_df[available_cols],
                        on='date_dt',
                        how='left',
                    )
                    
                    logger.info(f"Added liquidity data: {df['net_liquidity'].notna().sum()} values")
                else:
                    logger.warning("No liquidity data available - using defaults")
                    df['net_liquidity'] = 0.0
                    df['net_liquidity_4w_roc'] = 0.0
                    df['fed_balance_sheet'] = 0.0
                    df['tga_balance'] = 0.0
                    df['rrp_balance'] = 0.0
            else:
                logger.warning("Liquidity provider not available - using defaults")
                df['net_liquidity'] = 0.0
                df['net_liquidity_4w_roc'] = 0.0
                df['fed_balance_sheet'] = 0.0
                df['tga_balance'] = 0.0
                df['rrp_balance'] = 0.0
        except Exception as e:
            logger.error(f"Failed to add liquidity features: {e}")
            df['net_liquidity'] = 0.0
            df['net_liquidity_4w_roc'] = 0.0
            df['fed_balance_sheet'] = 0.0
            df['tga_balance'] = 0.0
            df['rrp_balance'] = 0.0
        
        # Rename for consistency with MarketState
        if 'tga' in df.columns:
            df = df.rename(columns={'tga': 'tga_balance'})
        if 'reverse_repo' in df.columns:
            df = df.rename(columns={'reverse_repo': 'rrp_balance'})
        
        # =================================================================
        # TASK 3: VOLATILITY SURFACE (VXV/VIX Ratio, Skew Index)
        # =================================================================
        try:
            logger.info("Fetching CBOE volatility indices...")
            start_dt = datetime.combine(start_date, datetime.min.time()).replace(tzinfo=timezone.utc)
            end_dt = datetime.combine(end_date, datetime.max.time()).replace(tzinfo=timezone.utc)
            
            with marketdata_session_scope(self.database_settings) as session:
                # Fetch VIX3M (VXV)
                vix3m_data = session.query(
                    MacroSeriesValue.timestamp,
                    MacroSeriesValue.value
                ).filter(
                    and_(
                        MacroSeriesValue.series_id == 'VIX3M_INDEX',
                        MacroSeriesValue.source == 'cboe',
                        MacroSeriesValue.timestamp >= start_dt,
                        MacroSeriesValue.timestamp <= end_dt
                    )
                ).order_by(MacroSeriesValue.timestamp).all()
                
                # Fetch Skew Index (SKU_INDEX)
                skew_data = session.query(
                    MacroSeriesValue.timestamp,
                    MacroSeriesValue.value
                ).filter(
                    and_(
                        MacroSeriesValue.series_id == 'SKU_INDEX',
                        MacroSeriesValue.source == 'cboe',
                        MacroSeriesValue.timestamp >= start_dt,
                        MacroSeriesValue.timestamp <= end_dt
                    )
                ).order_by(MacroSeriesValue.timestamp).all()
                
                # Convert to DataFrames with proper date normalization
                # CRITICAL: Ensure both sides use the same date type for merging
                # Feature matrix 'date' column may be object (date) or datetime64[ns]
                # Normalize CBOE timestamps to match feature matrix date format
                
                # First, ensure feature matrix date is datetime for consistent merging
                if df['date'].dtype == 'object':
                    # Convert object dates to datetime
                    df['date'] = pd.to_datetime(df['date'])
                
                if vix3m_data:
                    vix3m_records = []
                    for row in vix3m_data:
                        # Normalize timestamp to date (remove time component)
                        ts = pd.to_datetime(row.timestamp)
                        if ts.tzinfo:
                            ts = ts.tz_localize(None)
                        # Extract date only (trading days align on date, not time)
                        date_only = ts.date() if hasattr(ts, 'date') else pd.to_datetime(ts).date()
                        vix3m_records.append({'date': date_only, 'vix3m': row.value})
                    
                    vix3m_df = pd.DataFrame(vix3m_records)
                    # Convert to datetime to match feature matrix
                    vix3m_df['date'] = pd.to_datetime(vix3m_df['date'])
                    
                    # Merge on 'date' column - both sides now datetime64[ns]
                    df = pd.merge(
                        df,
                        vix3m_df[['date', 'vix3m']],
                        on='date',
                        how='left',
                        suffixes=('', '_vix3m')
                    )
                    
                    matched = df['vix3m'].notna().sum()
                    logger.info(f"VIX3M merge: {vix3m_df.shape[0]} records, {matched} matched to feature matrix")
                else:
                    df['vix3m'] = np.nan
                    logger.warning("No VIX3M data found")
                
                if skew_data:
                    skew_records = []
                    for row in skew_data:
                        # Normalize timestamp to date (remove time component)
                        ts = pd.to_datetime(row.timestamp)
                        if ts.tzinfo:
                            ts = ts.tz_localize(None)
                        # Extract date only
                        date_only = ts.date() if hasattr(ts, 'date') else pd.to_datetime(ts).date()
                        skew_records.append({'date': date_only, 'skew_index': row.value})
                    
                    skew_df = pd.DataFrame(skew_records)
                    # Convert to datetime to match feature matrix
                    skew_df['date'] = pd.to_datetime(skew_df['date'])
                    
                    # Merge on 'date' column - both sides now datetime64[ns]
                    df = pd.merge(
                        df,
                        skew_df[['date', 'skew_index']],
                        on='date',
                        how='left',
                        suffixes=('', '_skew')
                    )
                    
                    matched = df['skew_index'].notna().sum()
                    logger.info(f"Skew merge: {skew_df.shape[0]} records, {matched} matched to feature matrix")
                else:
                    df['skew_index'] = np.nan
                    logger.warning("No Skew Index data found")
            
            # Calculate VXV/VIX Ratio
            if 'vix3m' in df.columns and 'vix' in df.columns:
                # Only calculate where both values exist
                mask = df['vix3m'].notna() & df['vix'].notna() & (df['vix'] > 0)
                df['vxv_vix_ratio'] = np.nan
                df.loc[mask, 'vxv_vix_ratio'] = df.loc[mask, 'vix3m'] / df.loc[mask, 'vix']
                
                # Log alignment quality
                real_values = df['vxv_vix_ratio'].notna().sum()
                logger.info(f"VXV/VIX ratio: {real_values} real values calculated (out of {len(df)} rows)")
            else:
                df['vxv_vix_ratio'] = np.nan
                logger.warning("Cannot calculate VXV/VIX ratio: missing vix3m or vix")
            
            # Fill NaN with defaults ONLY for pre-2022 data (where CBOE data doesn't exist)
            # For 2022+ data, NaN means alignment failure - this is a problem!
            if 'vxv_vix_ratio' in df.columns:
                # Check if we're in the CBOE data period (2022+)
                df_dates = pd.to_datetime(df['date'])
                cboe_period_mask = df_dates >= pd.to_datetime('2022-11-27')  # CBOE data starts here
                
                # Count NaN in CBOE period (should be 0 if alignment works)
                nan_in_cboe_period = df.loc[cboe_period_mask, 'vxv_vix_ratio'].isna().sum()
                if nan_in_cboe_period > 0:
                    logger.warning(f"⚠️ DATE ALIGNMENT ISSUE: {nan_in_cboe_period} NaN values in CBOE period (2022+)")
                
                # Fill NaN with defaults (for pre-2022 only)
                df['vxv_vix_ratio'] = df['vxv_vix_ratio'].fillna(1.0)  # Default: normal term structure
                
            if 'skew_index' in df.columns:
                # Check alignment quality
                df_dates = pd.to_datetime(df['date'])
                cboe_period_mask = df_dates >= pd.to_datetime('2022-11-27')
                nan_in_cboe_period = df.loc[cboe_period_mask, 'skew_index'].isna().sum()
                if nan_in_cboe_period > 0:
                    logger.warning(f"⚠️ DATE ALIGNMENT ISSUE: {nan_in_cboe_period} NaN values in CBOE period (2022+)")
                
                df['skew_index'] = df['skew_index'].fillna(100.0)  # Default: normal skew
            
            # Count real vs default values
            if 'vxv_vix_ratio' in df.columns:
                real_vxv = (df['vxv_vix_ratio'].notna() & (df['vxv_vix_ratio'] != 1.0)).sum()
                default_vxv = (df['vxv_vix_ratio'] == 1.0).sum()
            else:
                real_vxv = default_vxv = 0
                
            if 'skew_index' in df.columns:
                real_skew = (df['skew_index'].notna() & (df['skew_index'] != 100.0)).sum()
                default_skew = (df['skew_index'] == 100.0).sum()
            else:
                real_skew = default_skew = 0
            
            logger.info(f"Added volatility features: VXV/VIX={real_vxv} real, {default_vxv} default | Skew={real_skew} real, {default_skew} default")
        except Exception as e:
            logger.error(f"Failed to add volatility features: {e}")
            df['vxv_vix_ratio'] = 1.0
            df['skew_index'] = 100.0
        
        # =================================================================
        # MONSTER GROWTH ENHANCEMENT: Solvency, Growth, Fiscal Impulse
        # =================================================================
        try:
            logger.info("Adding Monster Growth features...")
            
            # 1. Solvency Metrics (proxies if exact series not available)
            # Household Debt Service Ratio: Use household debt/net worth as proxy
            # Corporate Interest Coverage: Use corporate debt/equity as proxy (if available)
            if 'household_debt_service_ratio' not in df.columns:
                # Calculate proxy from available data or use default
                df['household_debt_service_ratio'] = 10.0  # Default: 10% (historical average)
                logger.warning("Household Debt Service Ratio not available - using default 10%")
            
            if 'corporate_interest_coverage' not in df.columns:
                df['corporate_interest_coverage'] = 5.0  # Default: 5.0 (EBIT/Interest)
                logger.warning("Corporate Interest Coverage not available - using default 5.0")
            
            # 2. Real GDP Momentum (calculate from GDPC1 if available)
            if 'real_gdp_momentum' not in df.columns:
                # Try to fetch Real GDP data
                with marketdata_session_scope(self.database_settings) as session:
                    gdp_data = session.query(
                        MacroSeriesValue.timestamp,
                        MacroSeriesValue.value
                    ).filter(
                        and_(
                            MacroSeriesValue.series_id == 'GDPC1',
                            MacroSeriesValue.source == 'fred',
                            MacroSeriesValue.timestamp >= datetime.combine(start_date, datetime.min.time()).replace(tzinfo=timezone.utc),
                            MacroSeriesValue.timestamp <= datetime.combine(end_date, datetime.max.time()).replace(tzinfo=timezone.utc)
                        )
                    ).order_by(MacroSeriesValue.timestamp).all()
                    
                    if gdp_data:
                        gdp_records = []
                        for row in gdp_data:
                            ts = pd.to_datetime(row.timestamp)
                            if ts.tzinfo:
                                ts = ts.tz_localize(None)
                            date_only = ts.date() if hasattr(ts, 'date') else pd.to_datetime(ts).date()
                            gdp_records.append({'date': date_only, 'real_gdp': row.value})
                        
                        gdp_df = pd.DataFrame(gdp_records)
                        gdp_df['date'] = pd.to_datetime(gdp_df['date'])
                        gdp_df = gdp_df.sort_values('date')
                        
                        # Calculate YoY momentum (annualized % change)
                        gdp_df['real_gdp_momentum'] = gdp_df['real_gdp'].pct_change(periods=4) * 100  # Quarterly to annualized
                        
                        # Forward-fill quarterly GDP to daily
                        gdp_df = gdp_df.set_index('date')
                        gdp_df = gdp_df.resample('D').ffill()
                        gdp_df = gdp_df.reset_index()
                        gdp_df['date'] = pd.to_datetime(gdp_df['date'])
                        
                        # Merge
                        df = pd.merge(
                            df,
                            gdp_df[['date', 'real_gdp_momentum']],
                            on='date',
                            how='left',
                        )
                        
                        logger.info(f"Added Real GDP Momentum: {df['real_gdp_momentum'].notna().sum()} values")
                    else:
                        df['real_gdp_momentum'] = 0.0
                        logger.warning("Real GDP data not available - using default 0.0")
            
            # 3. Real Yield (calculate from nominal yield - inflation)
            if 'real_yield_10y' not in df.columns:
                if 'yield_10y' in df.columns and 'cpi_yoy' in df.columns:
                    df['real_yield_10y'] = df['yield_10y'] - df['cpi_yoy']
                    logger.info(f"Calculated Real Yield from nominal yield and CPI")
                else:
                    df['real_yield_10y'] = 0.0
                    logger.warning("Cannot calculate Real Yield - using default 0.0")
            
            # 4. Fiscal Impulse (change in government deficit)
            if 'fiscal_impulse' not in df.columns:
                # Try to fetch Federal Surplus/Deficit data
                with marketdata_session_scope(self.database_settings) as session:
                    deficit_data = session.query(
                        MacroSeriesValue.timestamp,
                        MacroSeriesValue.value
                    ).filter(
                        and_(
                            MacroSeriesValue.series_id == 'FYFSD',
                            MacroSeriesValue.source == 'fred',
                            MacroSeriesValue.timestamp >= datetime.combine(start_date, datetime.min.time()).replace(tzinfo=timezone.utc),
                            MacroSeriesValue.timestamp <= datetime.combine(end_date, datetime.max.time()).replace(tzinfo=timezone.utc)
                        )
                    ).order_by(MacroSeriesValue.timestamp).all()
                    
                    if deficit_data:
                        deficit_records = []
                        for row in deficit_data:
                            ts = pd.to_datetime(row.timestamp)
                            if ts.tzinfo:
                                ts = ts.tz_localize(None)
                            date_only = ts.date() if hasattr(ts, 'date') else pd.to_datetime(ts).date()
                            deficit_records.append({'date': date_only, 'federal_deficit': row.value})
                        
                        deficit_df = pd.DataFrame(deficit_records)
                        deficit_df['date'] = pd.to_datetime(deficit_df['date'])
                        deficit_df = deficit_df.sort_values('date')
                        
                        # Calculate change in deficit (fiscal impulse)
                        # Negative deficit = surplus, positive = deficit
                        # Increasing deficit = expansionary fiscal policy
                        deficit_df['fiscal_impulse'] = deficit_df['federal_deficit'].diff()  # Change in deficit
                        
                        # Forward-fill monthly/quarterly data to daily
                        deficit_df = deficit_df.set_index('date')
                        deficit_df = deficit_df.resample('D').ffill()
                        deficit_df = deficit_df.reset_index()
                        deficit_df['date'] = pd.to_datetime(deficit_df['date'])
                        
                        # Merge
                        df = pd.merge(
                            df,
                            deficit_df[['date', 'fiscal_impulse']],
                            on='date',
                            how='left',
                        )
                        
                        logger.info(f"Added Fiscal Impulse: {df['fiscal_impulse'].notna().sum()} values")
                    else:
                        df['fiscal_impulse'] = 0.0
                        logger.warning("Federal Surplus/Deficit data not available - using default 0.0")
            
            # Fill NaN with defaults
            df['household_debt_service_ratio'] = df['household_debt_service_ratio'].fillna(10.0)
            df['corporate_interest_coverage'] = df['corporate_interest_coverage'].fillna(5.0)
            df['real_gdp_momentum'] = df['real_gdp_momentum'].fillna(0.0)
            df['real_yield_10y'] = df['real_yield_10y'].fillna(0.0)
            df['fiscal_impulse'] = df['fiscal_impulse'].fillna(0.0)
            
        except Exception as e:
            logger.error(f"Failed to add Monster Growth features: {e}")
            df['household_debt_service_ratio'] = 10.0
            df['corporate_interest_coverage'] = 5.0
            df['real_gdp_momentum'] = 0.0
            df['real_yield_10y'] = 0.0
            df['fiscal_impulse'] = 0.0
        
        # Clean up temporary date_dt column
        if 'date_dt' in df.columns:
            df = df.drop(columns=['date_dt'])
        
        return df
    
    def _add_commodities_crypto_features(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """
        Add commodities and crypto as 'Early Warning Sensors' for liquidity and inflation.
        
        Data Source: IBKR (replaces Yahoo Finance)
        - CPER (Copper ETF), USO (Oil ETF), GLD (Gold ETF)
        - Bitcoin not available from IBKR, use database fallback or defaults
        
        Features:
        - Copper: 20-day momentum, 50-day Z-score
        - Crude Oil: 20-day momentum, 50-day Z-score
        - Gold: 20-day momentum, 50-day Z-score
        - Bitcoin: 20-day momentum, 50-day Z-score, 14-day RSI (from database)
        """
        df = df.copy()
        
        try:
            logger.info("Adding Commodities/Crypto Early Warning Sensors from IBKR...")
            
            start_dt = datetime.combine(start_date, datetime.min.time())
            end_dt = datetime.combine(end_date, datetime.max.time())
            
            # Commodity tickers from IBKR
            ibkr_commodities = {
                'copper': 'CPER',  # Copper ETF
                'oil': 'USO',      # Oil ETF
                'gold': 'GLD',     # Gold ETF
            }
            
            for name, symbol in ibkr_commodities.items():
                # Get data from IBKR provider
                ibkr_df = self.ibkr_provider.get_price_data(symbol, start_dt, end_dt)
                
                if ibkr_df is not None and len(ibkr_df) > 0:
                    price_df = pd.DataFrame()
                    price_df['date'] = ibkr_df.index
                    price_df[f'{name}_price'] = ibkr_df['close'].values
                    price_df = price_df.sort_values('date').reset_index(drop=True)
                    price_df = price_df.set_index('date')
                    
                    # Calculate 20-day momentum (% change)
                    price_df[f'{name}_momentum_20d'] = price_df[f'{name}_price'].pct_change(periods=20) * 100
                    
                    # Calculate Velocity Z-Score (momentum vs its own historical volatility)
                    momentum_mean = price_df[f'{name}_momentum_20d'].rolling(window=252, min_periods=50).mean()
                    momentum_std = price_df[f'{name}_momentum_20d'].rolling(window=252, min_periods=50).std()
                    price_df[f'{name}_velocity_zscore'] = (price_df[f'{name}_momentum_20d'] - momentum_mean) / momentum_std.replace(0, np.nan)
                    
                    # Calculate 50-day Z-score
                    rolling_mean = price_df[f'{name}_price'].rolling(window=50, min_periods=20).mean()
                    rolling_std = price_df[f'{name}_price'].rolling(window=50, min_periods=20).std()
                    price_df[f'{name}_zscore_50d'] = (price_df[f'{name}_price'] - rolling_mean) / rolling_std.replace(0, np.nan)
                    
                    price_df = price_df.reset_index()
                    price_df['date'] = pd.to_datetime(price_df['date'])
                    
                    # Merge
                    merge_cols = ['date', f'{name}_momentum_20d', f'{name}_velocity_zscore', f'{name}_zscore_50d']
                    df = pd.merge(
                        df,
                        price_df[merge_cols],
                        on='date',
                        how='left',
                    )
                    
                    logger.info(f"Added {name} features from IBKR: {df[f'{name}_momentum_20d'].notna().sum()} values")
                else:
                    # Defaults
                    df[f'{name}_momentum_20d'] = 0.0
                    df[f'{name}_velocity_zscore'] = 0.0
                    df[f'{name}_zscore_50d'] = 0.0
                    logger.warning(f"{name} data not available in IBKR - using defaults")
            
            # Bitcoin: Try database (MacroSeriesValue) as IBKR doesn't have crypto
            bitcoin_added = False
            with marketdata_session_scope(self.database_settings) as session:
                price_data = session.query(
                    MacroSeriesValue.timestamp,
                    MacroSeriesValue.value
                ).filter(
                    and_(
                        MacroSeriesValue.series_id == 'BTC-USD_CLOSE',
                        MacroSeriesValue.source == 'yfinance',
                        MacroSeriesValue.timestamp >= datetime.combine(start_date, datetime.min.time()).replace(tzinfo=timezone.utc),
                        MacroSeriesValue.timestamp <= datetime.combine(end_date, datetime.max.time()).replace(tzinfo=timezone.utc)
                    )
                ).order_by(MacroSeriesValue.timestamp).all()
                
                if price_data:
                    price_records = []
                    for row in price_data:
                        ts = pd.to_datetime(row.timestamp)
                        if ts.tzinfo:
                            ts = ts.tz_localize(None)
                        date_only = ts.date() if hasattr(ts, 'date') else pd.to_datetime(ts).date()
                        price_records.append({'date': date_only, 'bitcoin_price': row.value})
                    
                    price_df = pd.DataFrame(price_records)
                    price_df['date'] = pd.to_datetime(price_df['date'])
                    price_df = price_df.sort_values('date')
                    price_df = price_df.set_index('date')
                    
                    # Calculate features
                    price_df['bitcoin_momentum_20d'] = price_df['bitcoin_price'].pct_change(periods=20) * 100
                    
                    momentum_mean = price_df['bitcoin_momentum_20d'].rolling(window=252, min_periods=50).mean()
                    momentum_std = price_df['bitcoin_momentum_20d'].rolling(window=252, min_periods=50).std()
                    price_df['bitcoin_velocity_zscore'] = (price_df['bitcoin_momentum_20d'] - momentum_mean) / momentum_std.replace(0, np.nan)
                    
                    rolling_mean = price_df['bitcoin_price'].rolling(window=50, min_periods=20).mean()
                    rolling_std = price_df['bitcoin_price'].rolling(window=50, min_periods=20).std()
                    price_df['bitcoin_zscore_50d'] = (price_df['bitcoin_price'] - rolling_mean) / rolling_std.replace(0, np.nan)
                    
                    # Calculate 14-day RSI
                    delta = price_df['bitcoin_price'].diff()
                    gain = (delta.where(delta > 0, 0)).rolling(window=14, min_periods=14).mean()
                    loss = (-delta.where(delta < 0, 0)).rolling(window=14, min_periods=14).mean()
                    rs = gain / loss.replace(0, np.nan)
                    price_df['bitcoin_rsi_14d'] = 100 - (100 / (1 + rs))
                    
                    price_df = price_df.reset_index()
                    price_df['date'] = pd.to_datetime(price_df['date'])
                    
                    merge_cols = ['date', 'bitcoin_momentum_20d', 'bitcoin_velocity_zscore', 'bitcoin_zscore_50d', 'bitcoin_rsi_14d']
                    df = pd.merge(df, price_df[merge_cols], on='date', how='left')
                    
                    # Calculate divergence from SPY
                    if 'spy_return' in df.columns:
                        spy_momentum_20d = df['spy_return'].rolling(window=20, min_periods=1).sum() * 100
                        df['bitcoin_spy_divergence'] = df['bitcoin_momentum_20d'] - spy_momentum_20d
                        logger.info(f"Added bitcoin_spy_divergence: {df['bitcoin_spy_divergence'].notna().sum()} values")
                    
                    bitcoin_added = True
                    logger.info(f"Added bitcoin features from database: {df['bitcoin_momentum_20d'].notna().sum()} values")
            
            if not bitcoin_added:
                df['bitcoin_momentum_20d'] = 0.0
                df['bitcoin_velocity_zscore'] = 0.0
                df['bitcoin_zscore_50d'] = 0.0
                df['bitcoin_rsi_14d'] = 50.0
                df['bitcoin_spy_divergence'] = 0.0
                logger.warning("Bitcoin data not available - using defaults")
            
            # Fill NaN with defaults
            for name in tickers.keys():
                df[f'{name}_momentum_20d'] = df[f'{name}_momentum_20d'].fillna(0.0)
                df[f'{name}_zscore_50d'] = df[f'{name}_zscore_50d'].fillna(0.0)
                if name == 'bitcoin':
                    df['bitcoin_rsi_14d'] = df['bitcoin_rsi_14d'].fillna(50.0)
                    if 'bitcoin_spy_divergence' not in df.columns:
                        df['bitcoin_spy_divergence'] = 0.0
                    df['bitcoin_spy_divergence'] = df['bitcoin_spy_divergence'].fillna(0.0)
            
        except Exception as e:
            logger.error(f"Failed to add commodities/crypto features: {e}")
            for name in ['copper', 'oil', 'gold', 'bitcoin']:
                df[f'{name}_momentum_20d'] = 0.0
                df[f'{name}_velocity_zscore'] = 0.0
                df[f'{name}_zscore_50d'] = 0.0
            df['bitcoin_rsi_14d'] = 50.0
            df['bitcoin_spy_divergence'] = 0.0
        
        return df
    
    def _add_sector_rotation_features(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """
        Add sector rotation and intermarket divergence features.
        
        Data Source: IBKR (replaces Yahoo Finance)
        
        Features:
        - Sector ETFs: XLY, XLP, XLK, XLF, XLU, XLI, XME, RSP
        - Sector ratios: XLY/XLP (risk-on/risk-off), XLK/SPY (tech leadership), XLU/SPY (defensive)
        - 20-day momentum for each sector
        - RSP momentum (breadth check)
        """
        df = df.copy()
        
        try:
            logger.info("Adding Sector Rotation features from IBKR...")
            
            # Sector tickers - now using IBKR provider
            sector_tickers = ['xly', 'xlp', 'xlk', 'xlf', 'xlu', 'xli', 'xme', 'rsp']
            
            sector_data = {}
            start_dt = datetime.combine(start_date, datetime.min.time())
            end_dt = datetime.combine(end_date, datetime.max.time())
            
            for name in sector_tickers:
                # Get data from IBKR provider
                ibkr_df = self.ibkr_provider.get_price_data(name, start_dt, end_dt)
                
                if ibkr_df is not None and len(ibkr_df) > 0:
                    sector_df = pd.DataFrame()
                    sector_df['date'] = ibkr_df.index
                    sector_df[f'{name}_price'] = ibkr_df['close'].values
                    sector_df = sector_df.sort_values('date').reset_index(drop=True)
                    sector_df = sector_df.set_index('date')
                    
                    # Calculate 20-day momentum
                    sector_df[f'{name}_momentum_20d'] = sector_df[f'{name}_price'].pct_change(periods=20) * 100
                    
                    # Calculate Velocity Z-Score (momentum vs its own historical volatility)
                    momentum_mean = sector_df[f'{name}_momentum_20d'].rolling(window=252, min_periods=50).mean()
                    momentum_std = sector_df[f'{name}_momentum_20d'].rolling(window=252, min_periods=50).std()
                    sector_df[f'{name}_velocity_zscore'] = (sector_df[f'{name}_momentum_20d'] - momentum_mean) / momentum_std.replace(0, np.nan)
                    
                    sector_df = sector_df.reset_index()
                    sector_df['date'] = pd.to_datetime(sector_df['date'])
                    
                    sector_data[name] = sector_df[['date', f'{name}_price', f'{name}_momentum_20d']]
                    logger.info(f"Added {name} data from IBKR: {len(sector_df)} rows")
                else:
                    logger.warning(f"{name} data not available in IBKR")
            
            # Merge all sector data
            if sector_data:
                # Start with first sector
                merged_df = sector_data[list(sector_data.keys())[0]]
                
                # Merge remaining sectors
                for name, sector_df in list(sector_data.items())[1:]:
                    merged_df = pd.merge(merged_df, sector_df, on='date', how='outer')
                
                # Calculate ratios
                if 'xly_price' in merged_df.columns and 'xlp_price' in merged_df.columns:
                    merged_df['xly_xlp_ratio'] = merged_df['xly_price'] / merged_df['xlp_price'].replace(0, np.nan)
                    merged_df['xly_xlp_ratio_20d'] = merged_df['xly_xlp_ratio'].pct_change(periods=20) * 100
                
                # STRATEGIC SECTOR RATIOS: Calculate real-time sector strength indicators
                # Need SPY price - try to get from main dataframe or IBKR
                spy_price_col = None
                if 'spy_price' in df.columns:
                    spy_price_col = 'spy_price'
                elif 'spy_close' in df.columns:
                    spy_price_col = 'spy_close'
                else:
                    # Get SPY from IBKR provider
                    spy_ibkr = self.ibkr_provider.get_price_data('SPY', start_dt, end_dt)
                    if spy_ibkr is not None and len(spy_ibkr) > 0:
                        spy_df = pd.DataFrame()
                        spy_df['date'] = spy_ibkr.index
                        spy_df['spy_price'] = spy_ibkr['close'].values
                        spy_df['date'] = pd.to_datetime(spy_df['date'])
                        merged_df = pd.merge(merged_df, spy_df[['date', 'spy_price']], on='date', how='left')
                        spy_price_col = 'spy_price'
                        logger.info(f"Added SPY price from IBKR: {len(spy_df)} rows")
                
                # Calculate strategic sector ratios
                if 'xly_price' in merged_df.columns and 'xlp_price' in merged_df.columns:
                    merged_df['consumer_strength'] = merged_df['xly_price'] / merged_df['xlp_price'].replace(0, np.nan)
                    # TASK 1: 252-day rolling Z-score
                    cs_mean = merged_df['consumer_strength'].rolling(window=252, min_periods=50).mean()
                    cs_std = merged_df['consumer_strength'].rolling(window=252, min_periods=50).std()
                    merged_df['consumer_strength_zscore_252d'] = (merged_df['consumer_strength'] - cs_mean) / cs_std.replace(0, np.nan)
                
                if 'xlk_price' in merged_df.columns and spy_price_col and spy_price_col in merged_df.columns:
                    merged_df['tech_dominance'] = merged_df['xlk_price'] / merged_df[spy_price_col].replace(0, np.nan)
                    # TASK 1: 252-day rolling Z-score
                    td_mean = merged_df['tech_dominance'].rolling(window=252, min_periods=50).mean()
                    td_std = merged_df['tech_dominance'].rolling(window=252, min_periods=50).std()
                    merged_df['tech_dominance_zscore_252d'] = (merged_df['tech_dominance'] - td_mean) / td_std.replace(0, np.nan)
                
                if 'xlf_price' in merged_df.columns and spy_price_col and spy_price_col in merged_df.columns:
                    merged_df['financial_stress'] = merged_df['xlf_price'] / merged_df[spy_price_col].replace(0, np.nan)
                    # TASK 1: 252-day rolling Z-score
                    fs_mean = merged_df['financial_stress'].rolling(window=252, min_periods=50).mean()
                    fs_std = merged_df['financial_stress'].rolling(window=252, min_periods=50).std()
                    merged_df['financial_stress_zscore_252d'] = (merged_df['financial_stress'] - fs_mean) / fs_std.replace(0, np.nan)
                
                if 'xlu_price' in merged_df.columns and spy_price_col and spy_price_col in merged_df.columns:
                    merged_df['defensive_tilt'] = merged_df['xlu_price'] / merged_df[spy_price_col].replace(0, np.nan)
                    # TASK 1: 252-day rolling Z-score
                    dt_mean = merged_df['defensive_tilt'].rolling(window=252, min_periods=50).mean()
                    dt_std = merged_df['defensive_tilt'].rolling(window=252, min_periods=50).std()
                    merged_df['defensive_tilt_zscore_252d'] = (merged_df['defensive_tilt'] - dt_mean) / dt_std.replace(0, np.nan)
                
                if 'xlu_price' in merged_df.columns:
                    # Calculate XLU/SPY ratio Z-score (need SPY price)
                    # For now, use XLU momentum as proxy
                    if 'xlu_momentum_20d' in merged_df.columns:
                        xlu_mean = merged_df['xlu_momentum_20d'].rolling(window=252, min_periods=50).mean()
                        xlu_std = merged_df['xlu_momentum_20d'].rolling(window=252, min_periods=50).std()
                        merged_df['xlu_momentum_zscore'] = (merged_df['xlu_momentum_20d'] - xlu_mean) / xlu_std.replace(0, np.nan)
                
                # Merge with main dataframe
                df = pd.merge(df, merged_df, on='date', how='left')
                
                logger.info(f"Added sector rotation features: {len(merged_df)} rows")
            else:
                logger.warning("No sector data available - using defaults")
                # Add default columns
                for name in sector_tickers:
                    df[f'{name}_momentum_20d'] = 0.0
                df['xly_xlp_ratio_20d'] = 0.0
                df['xlu_momentum_zscore'] = 0.0
            
            # Fill NaN with defaults
            for name in sector_tickers:
                if f'{name}_momentum_20d' in df.columns:
                    df[f'{name}_momentum_20d'] = df[f'{name}_momentum_20d'].fillna(0.0)
                if f'{name}_velocity_zscore' in df.columns:
                    df[f'{name}_velocity_zscore'] = df[f'{name}_velocity_zscore'].fillna(0.0)
            if 'xly_xlp_ratio_20d' in df.columns:
                df['xly_xlp_ratio_20d'] = df['xly_xlp_ratio_20d'].fillna(0.0)
            if 'xlu_momentum_zscore' in df.columns:
                df['xlu_momentum_zscore'] = df['xlu_momentum_zscore'].fillna(0.0)
            # Strategic sector ratios defaults
            if 'consumer_strength' in df.columns:
                df['consumer_strength'] = df['consumer_strength'].fillna(1.0)  # Default 1.0 (neutral)
                df['consumer_strength_zscore_252d'] = df['consumer_strength_zscore_252d'].fillna(0.0)
            if 'tech_dominance' in df.columns:
                df['tech_dominance'] = df['tech_dominance'].fillna(1.0)  # Default 1.0 (neutral)
                df['tech_dominance_zscore_252d'] = df['tech_dominance_zscore_252d'].fillna(0.0)
            if 'financial_stress' in df.columns:
                df['financial_stress'] = df['financial_stress'].fillna(1.0)  # Default 1.0 (neutral)
                df['financial_stress_zscore_252d'] = df['financial_stress_zscore_252d'].fillna(0.0)
            if 'defensive_tilt' in df.columns:
                df['defensive_tilt'] = df['defensive_tilt'].fillna(1.0)  # Default 1.0 (neutral)
                df['defensive_tilt_zscore_252d'] = df['defensive_tilt_zscore_252d'].fillna(0.0)
            
        except Exception as e:
            logger.error(f"Failed to add sector rotation features: {e}")
            for name in ['xly', 'xlp', 'xlk', 'xlf', 'xlu', 'xli', 'xme', 'rsp']:
                df[f'{name}_momentum_20d'] = 0.0
            df['xly_xlp_ratio_20d'] = 0.0
            df['xlu_momentum_zscore'] = 0.0
            # Strategic sector ratios defaults
            df['consumer_strength'] = 1.0
            df['tech_dominance'] = 1.0
            df['financial_stress'] = 1.0
            df['defensive_tilt'] = 1.0
        
        return df
    
    def _add_variance_preserving_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        TASK 1-3: Add variance-preserving features to emphasize tail-risk signals.
        
        Features added:
        1. 252-day rolling Z-scores for Yields, CAPE, and Sector Ratios (standardization)
        2. 1-year Deltas for Debt Service and Fiscal Impulse (structural shifts)
        3. Raw VIX and MOVE values (no normalization)
        """
        df = df.copy()
        
        try:
            logger.info("Adding variance-preserving features (252-day Z-scores, 1-year deltas)...")
            
            # Ensure date is datetime for rolling calculations
            if 'date' in df.columns:
                df['date_dt'] = pd.to_datetime(df['date'])
                df = df.sort_values('date_dt')
            
            # TASK 1: 252-day rolling Z-scores for Yields
            yield_cols = ['yield_3m', 'yield_6m', 'yield_2y', 'yield_5y', 'yield_10y', 'yield_30y']
            for col in yield_cols:
                if col in df.columns:
                    rolling_mean = df[col].rolling(window=252, min_periods=50).mean()
                    rolling_std = df[col].rolling(window=252, min_periods=50).std()
                    df[f'{col}_zscore_252d'] = (df[col] - rolling_mean) / rolling_std.replace(0, np.nan)
                    logger.debug(f"Added {col}_zscore_252d: {df[f'{col}_zscore_252d'].notna().sum()} values")
            
            # TASK 1: 252-day rolling Z-scores for Yield Spreads
            spread_cols = ['spread_2y_5y', 'spread_5y_10y', 'spread_30y_10y']
            for col in spread_cols:
                if col in df.columns:
                    rolling_mean = df[col].rolling(window=252, min_periods=50).mean()
                    rolling_std = df[col].rolling(window=252, min_periods=50).std()
                    df[f'{col}_zscore_252d'] = (df[col] - rolling_mean) / rolling_std.replace(0, np.nan)
                    logger.debug(f"Added {col}_zscore_252d: {df[f'{col}_zscore_252d'].notna().sum()} values")
            
            # TASK 1: 252-day rolling Z-score for CAPE
            if 'cape_ratio' in df.columns:
                rolling_mean = df['cape_ratio'].rolling(window=252, min_periods=50).mean()
                rolling_std = df['cape_ratio'].rolling(window=252, min_periods=50).std()
                df['cape_zscore_252d'] = (df['cape_ratio'] - rolling_mean) / rolling_std.replace(0, np.nan)
                logger.debug(f"Added cape_zscore_252d: {df['cape_zscore_252d'].notna().sum()} values")
            
            # TASK 3: 1-year Delta for Debt Service Ratio (252 trading days ≈ 1 year)
            if 'household_debt_service_ratio' in df.columns:
                df['household_debt_service_delta_1y'] = df['household_debt_service_ratio'].diff(periods=252)
                logger.debug(f"Added household_debt_service_delta_1y: {df['household_debt_service_delta_1y'].notna().sum()} values")
            
            # TASK 3: 1-year Delta for Fiscal Impulse
            if 'fiscal_impulse' in df.columns:
                df['fiscal_impulse_delta_1y'] = df['fiscal_impulse'].diff(periods=252)
                logger.debug(f"Added fiscal_impulse_delta_1y: {df['fiscal_impulse_delta_1y'].notna().sum()} values")
            
            # TASK 2: Ensure raw VIX and MOVE are available (they should already be in df from earlier steps)
            # These are used directly without normalization in to_array()
            
            # Fill NaN with defaults
            for col in yield_cols:
                if f'{col}_zscore_252d' in df.columns:
                    df[f'{col}_zscore_252d'] = df[f'{col}_zscore_252d'].fillna(0.0)
            for col in spread_cols:
                if f'{col}_zscore_252d' in df.columns:
                    df[f'{col}_zscore_252d'] = df[f'{col}_zscore_252d'].fillna(0.0)
            if 'cape_zscore_252d' in df.columns:
                df['cape_zscore_252d'] = df['cape_zscore_252d'].fillna(0.0)
            if 'household_debt_service_delta_1y' in df.columns:
                df['household_debt_service_delta_1y'] = df['household_debt_service_delta_1y'].fillna(0.0)
            if 'fiscal_impulse_delta_1y' in df.columns:
                df['fiscal_impulse_delta_1y'] = df['fiscal_impulse_delta_1y'].fillna(0.0)
            
            logger.info("Added variance-preserving features successfully")
            
        except Exception as e:
            logger.error(f"Failed to add variance-preserving features: {e}")
            # Set defaults
            for col in yield_cols + spread_cols:
                if f'{col}_zscore_252d' not in df.columns:
                    df[f'{col}_zscore_252d'] = 0.0
            if 'cape_zscore_252d' not in df.columns:
                df['cape_zscore_252d'] = 0.0
            if 'household_debt_service_delta_1y' not in df.columns:
                df['household_debt_service_delta_1y'] = 0.0
            if 'fiscal_impulse_delta_1y' not in df.columns:
                df['fiscal_impulse_delta_1y'] = 0.0
        
        # Clean up temporary date_dt column
        if 'date_dt' in df.columns:
            df = df.drop(columns=['date_dt'])
        
        return df
    
    def _add_wavelet_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Add wavelet decomposition features for multi-scale temporal analysis.
        
        Wavelets provide TIME-LOCALIZED frequency analysis, capturing:
        - Energy distribution across scales (trend vs cycles vs noise)
        - Regime change signals (cross-scale activity)
        - Trend direction and strength
        - Market choppiness (noise ratio)
        
        Unlike Fourier, wavelets know WHEN a frequency component occurred,
        making them ideal for non-stationary market data.
        
        Academic backing:
        - Springer 2025: Higher Sharpe with wavelet + Deep RL
        - WFDiffuser: DWT mitigates frequency shifts
        - FreQuant (KDD 2024): Multi-frequency portfolio optimization
        """
        if not PYWT_AVAILABLE or WaveletFeatureEngineer is None:
            logger.warning("PyWavelets not available. Skipping wavelet features.")
            # Add placeholder columns with defaults
            for col in WAVELET_FEATURE_COLUMNS:
                df[col] = 0.0
            return df
        
        try:
            logger.info("Adding wavelet decomposition features...")
            
            # Initialize wavelet engineer
            engineer = WaveletFeatureEngineer()
            
            # Compute wavelet features with 9-day lookback (fast, responsive)
            df = engineer.compute_all_features(df, lookback=9)
            
            # Count how many wavelet features were added
            wavelet_cols = [c for c in df.columns if 'wavelet' in c or 'regime_change_signal' in c or 'cross_scale' in c]
            logger.info(f"Added {len(wavelet_cols)} wavelet features")
            
            # Fill NaN with sensible defaults
            for col in wavelet_cols:
                if 'energy' in col:
                    df[col] = df[col].fillna(0.25)  # Equal energy distribution
                elif 'direction' in col:
                    df[col] = df[col].fillna(0.0)   # No trend
                elif 'ratio' in col:
                    df[col] = df[col].fillna(0.5)   # Balanced
                elif 'signal' in col:
                    df[col] = df[col].fillna(0.0)   # No signal
                else:
                    df[col] = df[col].fillna(0.0)
            
        except Exception as e:
            logger.error(f"Failed to add wavelet features: {e}")
            # Add placeholder columns with defaults
            for col in WAVELET_FEATURE_COLUMNS:
                if col not in df.columns:
                    df[col] = 0.0
        
        return df
    
    def _add_intraday_wavelet_features(
        self, 
        df: pd.DataFrame, 
        start_date: date, 
        end_date: date
    ) -> pd.DataFrame:
        """
        Add intraday wavelet features from 5-min bar decomposition.
        
        These features capture sub-daily patterns:
        - Intraday regime change signals
        - Morning vs afternoon dynamics
        - Opening/closing volatility
        - Cross-asset intraday divergences
        
        Scales (with 5-min bars):
        - ~10 min (noise)
        - ~20 min
        - ~40 min
        - ~80 min (~1.5 hour)
        - Trend: Full day direction
        """
        if not INTRADAY_WAVELET_AVAILABLE or add_intraday_wavelet_features is None:
            logger.warning("Intraday wavelets not available. Using defaults.")
            for col in INTRADAY_WAVELET_FEATURES:
                df[col] = 0.0
            return df
        
        try:
            logger.info("Adding intraday wavelet features (5-min bars)...")
            
            # Use the convenience function
            df = add_intraday_wavelet_features(df, start_date, end_date)
            
            # Count how many intraday features were added
            intraday_cols = [c for c in df.columns if 'intraday' in c or 'morning' in c or 'afternoon' in c or 'closing_acceleration' in c]
            logger.info(f"Added {len(intraday_cols)} intraday wavelet features")
            
        except Exception as e:
            logger.error(f"Failed to add intraday wavelet features: {e}")
            for col in INTRADAY_WAVELET_FEATURES:
                if col not in df.columns:
                    df[col] = 0.0
        
        return df
    
    def _add_ground_truth_labels(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Add ground truth regime labels to feature DataFrame.
        
        Args:
            df: DataFrame with 'date' column
            
        Returns:
            DataFrame with added 'regime' and 'regime_action' columns
            
        Note:
            'regime' contains the 8-regime string label (e.g., "GOLDILOCKS", "STAGFLATION")
            'regime_action' contains the 6-regime action index (0-5) for RL training
            
            Mapping (8 regimes → 6 actions):
            - CRISIS → 0 (CRISIS)
            - STAGFLATION → 1 (INFLATION_SHOCK)
            - INFLATION_SHOCK → 1 (INFLATION_SHOCK)
            - TIGHTENING → 2 (TIGHTENING)
            - EASING → 3 (EASING)
            - RISK_OFF → 4 (RISK_OFF)
            - RISK_ON → 5 (RISK_ON)
            - GOLDILOCKS → 5 (RISK_ON)
        """
        df = df.copy()
        
        # Get 8-regime label for each date
        # Handle both Timestamp and date objects
        df['regime'] = df['date'].apply(
            lambda d: get_regime_label(d.date() if hasattr(d, 'date') else d)
        )
        
        # Add 6-regime action index (for RL training)
        df['regime_action'] = df['regime'].apply(get_regime_action_index)
        
        # Count labeled vs unlabeled
        labeled_count = df['regime'].notna().sum()
        total_count = len(df)
        
        logger.info(
            f"Added ground truth labels: {labeled_count}/{total_count} rows labeled "
            f"({labeled_count/total_count*100:.1f}%)"
        )
        
        # Log distribution (8-regime)
        if labeled_count > 0:
            regime_counts = df['regime'].value_counts()
            logger.info(f"Regime distribution (8-regime):\n{regime_counts.to_string()}")
            
            # Log 6-regime action distribution
            action_counts = df['regime_action'].value_counts().sort_index()
            action_names = {0: 'CRISIS', 1: 'INFLATION_SHOCK', 2: 'TIGHTENING', 
                          3: 'EASING', 4: 'RISK_OFF', 5: 'RISK_ON'}
            logger.info("Regime action distribution (6-regime):")
            for action_idx, count in action_counts.items():
                if action_idx is not None:
                    name = action_names.get(action_idx, f'ACTION_{action_idx}')
                    pct = count / labeled_count * 100
                    logger.info(f"  {action_idx}: {name:15s} = {count:4d} days ({pct:5.1f}%)")
        
        return df
    
    def get_training_data(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> Tuple[pd.DataFrame, pd.Series]:
        """
        Get feature matrix (X) and labels (y) for training.
        
        Args:
            start_date: Start of date range
            end_date: End of date range
            
        Returns:
            Tuple of (X, y) where:
            - X is DataFrame of features (without date and regime columns)
            - y is Series of regime labels
        """
        df = self.build_feature_matrix(
            start_date=start_date,
            end_date=end_date,
            include_labels=True,
        )
        
        if df.empty:
            logger.error("No data available for training")
            return pd.DataFrame(), pd.Series()
        
        # Only keep rows with labels
        df_labeled = df[df['regime'].notna()].copy()
        
        if df_labeled.empty:
            logger.error("No labeled data available for training")
            return pd.DataFrame(), pd.Series()
        
        # Separate features and labels
        feature_columns = [
            'move_percentile', 'vix_percentile', 'cpi_yoy', 'curve_10y2y',
            'fed_funds', 'spy_tlt_corr', 'move_vix_ratio', 'hy_spread_change',
            'curve_slope_change', 'cpi_momentum', 'real_rate', 'vix_acceleration',
            # Fed sentiment features (if available)
            'fed_hawkish_score', 'fed_rate_direction', 'fed_inflation_concern',
        ]
        
        # Only use features that exist and have non-null values
        available_features = [f for f in feature_columns if f in df_labeled.columns]
        
        X = df_labeled[available_features].copy()
        y = df_labeled['regime'].copy()
        
        # Drop rows with any NaN in features
        mask = X.notna().all(axis=1)
        X = X[mask]
        y = y[mask]
        
        logger.info(f"Training data: {len(X)} samples, {len(available_features)} features")
        logger.info(f"Features used: {available_features}")
        
        return X, y
    
    def get_feature_statistics(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> pd.DataFrame:
        """
        Get descriptive statistics for each feature.
        
        Returns:
            DataFrame with mean, std, min, max for each feature
        """
        df = self.build_feature_matrix(
            start_date=start_date,
            end_date=end_date,
            include_labels=False,
        )
        
        if df.empty:
            return pd.DataFrame()
        
        # Get numeric columns only
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        
        stats = df[numeric_cols].describe().T
        stats['non_null'] = df[numeric_cols].notna().sum()
        stats['null_pct'] = (df[numeric_cols].isna().sum() / len(df) * 100).round(1)
        
        return stats


# =============================================================================
# CLI for testing
# =============================================================================

if __name__ == "__main__":
    import sys
    from macro_mechanics.config import Config
    
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    # Build feature matrix
    print("\n" + "="*70)
    print("BUILDING FEATURE MATRIX")
    print("="*70)
    
    df = pipeline.build_feature_matrix()
    
    if df.empty:
        print("ERROR: No data available")
        sys.exit(1)
    
    print(f"\nFeature Matrix Shape: {df.shape}")
    print(f"\nColumns:\n{list(df.columns)}")
    
    print("\n" + "="*70)
    print("FEATURE STATISTICS")
    print("="*70)
    
    stats = pipeline.get_feature_statistics()
    print(stats.to_string())
    
    print("\n" + "="*70)
    print("TRAINING DATA")
    print("="*70)
    
    X, y = pipeline.get_training_data()
    
    if not X.empty:
        print(f"\nX shape: {X.shape}")
        print(f"y shape: {y.shape}")
        print(f"\nLabel distribution:\n{y.value_counts().to_string()}")
        
        print("\nSample of feature matrix:")
        print(X.head(10).to_string())
    else:
        print("No training data available")

