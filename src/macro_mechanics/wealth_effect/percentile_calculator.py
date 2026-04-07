"""Historical percentile calculator for regime classification.

Calculates percentile ranks of current indicator values vs historical data.
This enables adaptive thresholds that adjust to changing market conditions.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd
from loguru import logger

from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from macro_mechanics.config import DatabaseSettings


def _to_naive_datetime(dt: Union[datetime, pd.Timestamp, np.datetime64, None]) -> Optional[datetime]:
    """
    Convert any datetime-like object to a timezone-naive Python datetime.
    
    This fixes the "Invalid comparison between dtype=datetime64[ns] and datetime" error
    by ensuring all datetime comparisons use the same type.
    """
    if dt is None:
        return None
    
    # Handle pandas Timestamp
    if isinstance(dt, pd.Timestamp):
        dt = dt.to_pydatetime()
    
    # Handle numpy datetime64
    if isinstance(dt, np.datetime64):
        dt = pd.Timestamp(dt).to_pydatetime()
    
    # Remove timezone if present
    if hasattr(dt, 'tzinfo') and dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    
    return dt


def _filter_series_by_date_range(
    series: pd.Series,
    start_date: datetime,
    end_date: datetime,
) -> pd.Series:
    """
    Filter a pandas Series by date range, handling datetime type mismatches.
    
    Args:
        series: Series with DatetimeIndex
        start_date: Start date (inclusive)
        end_date: End date (inclusive)
    
    Returns:
        Filtered series
    """
    if series is None or len(series) == 0:
        return series
    
    # Ensure index is DatetimeIndex
    if not isinstance(series.index, pd.DatetimeIndex):
        series = series.copy()
        series.index = pd.to_datetime(series.index)
    
    # Make index timezone-naive if it has timezone
    if series.index.tz is not None:
        series = series.copy()
        series.index = series.index.tz_localize(None)
    
    # Convert start/end to naive datetime
    start_naive = _to_naive_datetime(start_date)
    end_naive = _to_naive_datetime(end_date)
    
    # Now we can safely compare
    mask = (series.index >= start_naive) & (series.index <= end_naive)
    return series[mask]


class HistoricalPercentileCalculator:
    """
    Calculate historical percentiles for market indicators.
    
    Enables adaptive thresholds: MOVE at 100 might be "high" in 2017
    but "normal" in 2022. Percentiles provide relative context.
    """
    
    # Default lookback periods (in trading days, ~252 = 1 year)
    DEFAULT_LOOKBACK_PERIODS = {
        "move_index": 252,  # 1 year
        "vix": 252,  # 1 year
        "fed_funds": 1000,  # ~4 years (longer for policy rates)
        "yield_2y": 1000,  # ~4 years
        "cpi_headline_yoy": 500,  # ~2 years
        "cpi_core_yoy": 500,  # ~2 years
        "correlation_20d": 252,  # 1 year
    }
    
    def __init__(
        self,
        database_settings: DatabaseSettings,
        lookback_periods: Optional[Dict[str, int]] = None,
    ):
        """
        Initialize percentile calculator.
        
        Args:
            database_settings: Database configuration
            lookback_periods: Custom lookback periods (days). If None, uses defaults.
        """
        self.database_settings = database_settings
        self.data_provider = WealthEffectDataProvider(database_settings)
        self.lookback_periods = lookback_periods or self.DEFAULT_LOOKBACK_PERIODS.copy()
        
        # Cache for historical data (to avoid repeated queries)
        self._cache: Dict[str, pd.DataFrame] = {}
        self._cache_timestamp: Optional[datetime] = None
        self._cache_ttl_seconds = 3600  # Cache for 1 hour (in seconds for safe comparison)
    
    def calculate_percentile(
        self,
        indicator: str,
        current_value: float,
        timestamp: datetime,
        lookback_days: Optional[int] = None,
    ) -> float:
        """
        Calculate percentile rank of current value vs historical data.
        
        Args:
            indicator: Indicator name (e.g., "move_index", "vix", "fed_funds")
            current_value: Current indicator value
            timestamp: Current timestamp (for lookback window)
            lookback_days: Override default lookback period
        
        Returns:
            Percentile rank (0.0-100.0). Higher = more extreme.
            Example: 90.0 means current value is higher than 90% of historical values.
        """
        if lookback_days is None:
            lookback_days = self.lookback_periods.get(indicator, 252)
        
        # Get historical data
        historical = self._get_historical_data(indicator, timestamp, lookback_days)
        
        if historical is None or len(historical) < 10:
            # Not enough data, return neutral percentile
            logger.warning(
                f"Insufficient historical data for {indicator} "
                f"(got {len(historical) if historical is not None else 0} points, need >= 10)"
            )
            return 50.0  # Neutral (median)
        
        # Calculate percentile rank
        below_count = sum(1 for val in historical if val < current_value)
        percentile = (below_count / len(historical)) * 100.0
        
        # Clamp to 0-100
        percentile = max(0.0, min(100.0, percentile))
        
        logger.debug(
            f"{indicator} percentile: {percentile:.1f}% "
            f"(current={current_value:.2f}, historical range=[{historical.min():.2f}, {historical.max():.2f}])"
        )
        
        return percentile
    
    def get_percentile_threshold(
        self,
        indicator: str,
        percentile: float,
        timestamp: datetime,
        lookback_days: Optional[int] = None,
    ) -> Optional[float]:
        """
        Get threshold value for given percentile.
        
        Args:
            indicator: Indicator name
            percentile: Target percentile (0.0-100.0)
            timestamp: Current timestamp (for lookback window)
            lookback_days: Override default lookback period
        
        Returns:
            Threshold value at given percentile, or None if insufficient data.
        """
        if lookback_days is None:
            lookback_days = self.lookback_periods.get(indicator, 252)
        
        # Get historical data
        historical = self._get_historical_data(indicator, timestamp, lookback_days)
        
        if historical is None or len(historical) < 10:
            return None
        
        # Calculate threshold using numpy percentile
        threshold = np.percentile(historical, percentile)
        
        return float(threshold)
    
    def _is_cache_valid(self, timestamp: datetime) -> bool:
        """Check if cache is still valid."""
        if self._cache_timestamp is None:
            return False
        
        # Convert both to naive datetime for safe comparison
        ts_naive = _to_naive_datetime(timestamp)
        cache_ts_naive = _to_naive_datetime(self._cache_timestamp)
        
        if ts_naive is None or cache_ts_naive is None:
            return False
        
        # Calculate age in seconds (safe numeric comparison)
        age_seconds = (ts_naive - cache_ts_naive).total_seconds()
        return 0 <= age_seconds < self._cache_ttl_seconds
    
    def _get_historical_data(
        self,
        indicator: str,
        timestamp: datetime,
        lookback_days: int,
    ) -> Optional[pd.Series]:
        """
        Get historical data for indicator.
        
        Args:
            indicator: Indicator name
            timestamp: Current timestamp
            lookback_days: Number of days to look back
        
        Returns:
            Series of historical values, or None if unavailable.
        """
        # Check cache
        cache_key = f"{indicator}_{lookback_days}"
        if cache_key in self._cache and self._is_cache_valid(timestamp):
            cached_df = self._cache[cache_key]
            if indicator in cached_df.columns:
                series = cached_df[indicator].dropna()
                # Filter to lookback window
                cutoff_date = _to_naive_datetime(timestamp - timedelta(days=lookback_days * 1.5))
                filtered = _filter_series_by_date_range(series, cutoff_date, timestamp)
                if len(filtered) >= 10:
                    return filtered
        
        # Fetch from data provider
        try:
            start_date = timestamp - timedelta(days=lookback_days * 1.5)  # Extra buffer
            end_date = timestamp
            
            # Map indicator names to data provider methods
            if indicator == "move_index":
                df = self.data_provider.get_move_tlt_merged()
                if df is not None and not df.empty:
                    df = df.set_index("Date")
                    if "move_index" in df.columns:
                        series = df["move_index"].dropna()
                        series = _filter_series_by_date_range(series, start_date, end_date)
                        self._cache[cache_key] = df
                        self._cache_timestamp = _to_naive_datetime(timestamp)
                        return series
            
            elif indicator == "vix":
                # VIX is in the same merged data
                df = self.data_provider.get_move_tlt_merged()
                if df is not None and not df.empty:
                    df = df.set_index("Date")
                    if "vix" in df.columns:
                        series = df["vix"].dropna()
                        series = _filter_series_by_date_range(series, start_date, end_date)
                        return series
            
            elif indicator == "fed_funds":
                # Fed Funds from merged data (available in regime data)
                df = self.data_provider.get_move_tlt_merged()
                if df is not None and not df.empty:
                    df = df.set_index("Date")
                    if "fed_funds" in df.columns:
                        series = df["fed_funds"].dropna()
                        series = _filter_series_by_date_range(series, start_date, end_date)
                        return series
                logger.debug("Fed Funds not available in merged data")
                return None
            
            elif indicator == "yield_2y":
                # 2Y Yield from merged data
                df = self.data_provider.get_move_tlt_merged()
                if df is not None and not df.empty:
                    df = df.set_index("Date")
                    if "yield_2y" in df.columns:
                        series = df["yield_2y"].dropna()
                        series = _filter_series_by_date_range(series, start_date, end_date)
                        return series
                logger.debug("2Y Yield not available in merged data")
                return None
            
            elif indicator == "cpi_headline_yoy":
                # CPI from merged data
                df = self.data_provider.get_move_tlt_merged()
                if df is not None and not df.empty:
                    df = df.set_index("Date")
                    if "cpi_headline_yoy" in df.columns:
                        series = df["cpi_headline_yoy"].dropna()
                        series = _filter_series_by_date_range(series, start_date, end_date)
                        return series
                logger.debug("CPI headline YoY not available in merged data")
                return None
            
            elif indicator == "cpi_core_yoy":
                # Core CPI from merged data
                df = self.data_provider.get_move_tlt_merged()
                if df is not None and not df.empty:
                    df = df.set_index("Date")
                    if "cpi_core_yoy" in df.columns:
                        series = df["cpi_core_yoy"].dropna()
                        series = _filter_series_by_date_range(series, start_date, end_date)
                        return series
                logger.debug("CPI core YoY not available in merged data")
                return None
            
            elif indicator == "correlation_20d":
                # Correlation from merged data
                df = self.data_provider.get_move_tlt_merged()
                if df is not None and not df.empty:
                    df = df.set_index("Date")
                    if "correlation_20d" in df.columns:
                        series = df["correlation_20d"].dropna()
                        series = _filter_series_by_date_range(series, start_date, end_date)
                        return series
            
        except Exception as e:
            logger.warning(f"Error fetching historical data for {indicator}: {e}")
            return None
        
        return None
    
    def clear_cache(self) -> None:
        """Clear cached historical data."""
        self._cache.clear()
        self._cache_timestamp = None

