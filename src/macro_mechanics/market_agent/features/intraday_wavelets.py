"""
Intraday Wavelet Feature Engineering.

Processes 5-minute bars to extract sub-daily patterns that can detect
regime shifts FASTER than daily wavelets.

With 5-min bars (78 bars per trading day):
- Level 1: ~5-10 min cycles (market noise)
- Level 2: ~10-20 min cycles
- Level 3: ~20-40 min cycles (half-hour)
- Level 4: ~40-80 min cycles (~1 hour)
- Trend: 1.5+ hour direction

These features capture:
- Intraday regime change signals (before they show up in daily data)
- Morning vs afternoon dynamics
- Opening and closing volatility patterns
- Cross-asset intraday divergences

Usage:
    engineer = IntradayWaveletEngineer()
    daily_features = engineer.compute_daily_features(date(2024, 12, 26))
"""

import numpy as np
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass
import warnings

try:
    import pywt
    PYWT_AVAILABLE = True
except ImportError:
    PYWT_AVAILABLE = False
    warnings.warn("PyWavelets not installed. Intraday wavelet features disabled.")


@dataclass
class IntradayWaveletConfig:
    """Configuration for intraday wavelet decomposition."""
    
    wavelet: str = 'db4'
    levels: int = 4  # 5-10min, 10-20min, 20-40min, 40-80min
    min_bars: int = 16  # Minimum bars needed (2^4)
    bar_size: str = '5 mins'
    
    # Symbols to process
    target_symbols: List[str] = None
    
    def __post_init__(self):
        if self.target_symbols is None:
            self.target_symbols = ['SPY', 'VIX', 'TLT', 'XLK']


class IntradayWaveletEngineer:
    """
    Extract wavelet features from intraday (5-min) bar data.
    
    Produces DAILY summary features that capture sub-daily patterns.
    """
    
    def __init__(self, config: Optional[IntradayWaveletConfig] = None):
        self.config = config or IntradayWaveletConfig()
        
        if not PYWT_AVAILABLE:
            raise ImportError("PyWavelets required. Install with: pip install PyWavelets")
    
    def _fetch_intraday_bars(
        self, 
        symbol: str, 
        target_date: date
    ) -> Optional[pd.DataFrame]:
        """
        Fetch 5-min bars for a specific symbol and date from database.
        """
        from macro_mechanics.config import Config
        from macro_mechanics.database.session import marketdata_session_scope
        from macro_mechanics.database.models import IBKRPriceData
        
        cfg = Config()
        
        # Define trading day boundaries
        start_dt = datetime.combine(target_date, datetime.min.time().replace(hour=9, minute=30))
        end_dt = datetime.combine(target_date, datetime.min.time().replace(hour=16, minute=0))
        
        with marketdata_session_scope(cfg.database) as session:
            bars = session.query(IBKRPriceData).filter(
                IBKRPriceData.symbol == symbol,
                IBKRPriceData.bar_size == self.config.bar_size,
                IBKRPriceData.date >= start_dt,
                IBKRPriceData.date <= end_dt,
            ).order_by(IBKRPriceData.date).all()
            
            if not bars:
                return None
            
            data = [{
                'date': b.date,
                'open': b.open,
                'high': b.high,
                'low': b.low,
                'close': b.close,
                'volume': b.volume,
            } for b in bars]
            
            return pd.DataFrame(data)
    
    def _decompose(self, series: np.ndarray) -> Dict[str, np.ndarray]:
        """
        Wavelet decomposition of intraday series.
        
        Returns coefficients at different time scales.
        """
        if len(series) < self.config.min_bars:
            # Pad if too short
            pad_size = self.config.min_bars - len(series)
            series = np.pad(series, (pad_size, 0), mode='edge')
        
        coeffs = pywt.wavedec(series, self.config.wavelet, level=self.config.levels)
        
        # Name by approximate time scale (with 5-min bars)
        # Level 1: ~10 min, Level 2: ~20 min, Level 3: ~40 min, Level 4: ~80 min
        return {
            'trend': coeffs[0],       # ~1.5+ hour component
            'cycle_80min': coeffs[1] if len(coeffs) > 1 else np.array([]),
            'cycle_40min': coeffs[2] if len(coeffs) > 2 else np.array([]),
            'cycle_20min': coeffs[3] if len(coeffs) > 3 else np.array([]),
            'noise': coeffs[-1],      # ~10 min (noise)
        }
    
    def _compute_energy_features(
        self, 
        coeffs: Dict[str, np.ndarray], 
        prefix: str
    ) -> Dict[str, float]:
        """Compute energy distribution across intraday scales."""
        features = {}
        
        total_energy = sum(np.sum(c**2) for c in coeffs.values() if len(c) > 0)
        
        if total_energy < 1e-10:
            return {f'{prefix}_intraday_{k}_energy': 0.0 for k in coeffs.keys()}
        
        for key, c in coeffs.items():
            if len(c) > 0:
                energy = np.sum(c**2) / total_energy
                features[f'{prefix}_intraday_{key}_energy'] = float(energy)
            else:
                features[f'{prefix}_intraday_{key}_energy'] = 0.0
        
        return features
    
    def _compute_regime_change_signal(
        self, 
        coeffs: Dict[str, np.ndarray], 
        prefix: str
    ) -> Dict[str, float]:
        """
        Detect intraday regime change from cross-scale activity.
        
        High activity at multiple scales simultaneously = regime shift.
        """
        activities = []
        for key, c in coeffs.items():
            if len(c) >= 3:
                activities.append(np.std(c[-3:]))
        
        if not activities:
            return {
                f'{prefix}_intraday_regime_change': 0.0,
                f'{prefix}_intraday_cross_scale': 0.0,
            }
        
        activities = np.array(activities)
        median_activity = np.median(activities)
        
        # Fraction of scales that are active
        active_fraction = np.sum(activities > median_activity) / len(activities)
        
        # Geometric mean of activities
        cross_scale = np.exp(np.mean(np.log(activities + 1e-8)))
        
        return {
            f'{prefix}_intraday_regime_change': float(active_fraction),
            f'{prefix}_intraday_cross_scale': float(cross_scale),
        }
    
    def _compute_session_features(
        self, 
        df: pd.DataFrame, 
        coeffs: Dict[str, np.ndarray],
        prefix: str
    ) -> Dict[str, float]:
        """
        Compute morning vs afternoon dynamics.
        """
        features = {}
        
        n = len(df)
        if n < 10:
            return {
                f'{prefix}_morning_trend': 0.0,
                f'{prefix}_afternoon_trend': 0.0,
                f'{prefix}_closing_acceleration': 0.0,
            }
        
        # Split into morning (first half) and afternoon (second half)
        mid = n // 2
        morning_returns = df['close'].iloc[:mid].pct_change().dropna()
        afternoon_returns = df['close'].iloc[mid:].pct_change().dropna()
        
        # Morning and afternoon trend direction
        morning_trend = np.sign(morning_returns.sum()) if len(morning_returns) > 0 else 0
        afternoon_trend = np.sign(afternoon_returns.sum()) if len(afternoon_returns) > 0 else 0
        
        features[f'{prefix}_morning_trend'] = float(morning_trend)
        features[f'{prefix}_afternoon_trend'] = float(afternoon_trend)
        
        # Closing acceleration (last 30 min momentum)
        last_6_bars = df['close'].iloc[-6:]  # Last 30 min
        if len(last_6_bars) >= 2:
            closing_return = (last_6_bars.iloc[-1] - last_6_bars.iloc[0]) / (last_6_bars.iloc[0] + 1e-8)
            features[f'{prefix}_closing_acceleration'] = float(np.clip(closing_return * 100, -5, 5))
        else:
            features[f'{prefix}_closing_acceleration'] = 0.0
        
        return features
    
    def _compute_noise_ratio(
        self, 
        coeffs: Dict[str, np.ndarray], 
        prefix: str
    ) -> Dict[str, float]:
        """
        Compute intraday noise ratio.
        
        High noise = choppy intraday action
        Low noise = clean directional moves
        """
        total_energy = sum(np.sum(c**2) for c in coeffs.values() if len(c) > 0)
        noise_energy = np.sum(coeffs.get('noise', np.array([0]))**2)
        
        if total_energy < 1e-10:
            return {f'{prefix}_intraday_noise_ratio': 0.5}
        
        noise_ratio = noise_energy / total_energy
        return {f'{prefix}_intraday_noise_ratio': float(noise_ratio)}
    
    def compute_features_for_day(
        self, 
        target_date: date
    ) -> Dict[str, float]:
        """
        Compute all intraday wavelet features for a single day.
        
        Returns a dictionary of features that can be merged into daily data.
        """
        features = {'date': target_date}
        
        for symbol in self.config.target_symbols:
            prefix = symbol.lower()
            
            # Fetch intraday bars
            df = self._fetch_intraday_bars(symbol, target_date)
            
            if df is None or len(df) < self.config.min_bars:
                # No data - use defaults
                features.update({
                    f'{prefix}_intraday_trend_energy': 0.25,
                    f'{prefix}_intraday_noise_energy': 0.25,
                    f'{prefix}_intraday_regime_change': 0.0,
                    f'{prefix}_intraday_cross_scale': 0.0,
                    f'{prefix}_intraday_noise_ratio': 0.5,
                    f'{prefix}_morning_trend': 0.0,
                    f'{prefix}_afternoon_trend': 0.0,
                    f'{prefix}_closing_acceleration': 0.0,
                })
                continue
            
            # Use close prices for wavelet
            closes = df['close'].values
            
            # Decompose
            coeffs = self._decompose(closes)
            
            # Extract features
            features.update(self._compute_energy_features(coeffs, prefix))
            features.update(self._compute_regime_change_signal(coeffs, prefix))
            features.update(self._compute_noise_ratio(coeffs, prefix))
            features.update(self._compute_session_features(df, coeffs, prefix))
        
        return features
    
    def compute_features_for_range(
        self, 
        start_date: date, 
        end_date: date
    ) -> pd.DataFrame:
        """
        Compute intraday wavelet features for a date range.
        
        Returns DataFrame with one row per trading day.
        
        OPTIMIZED: Pre-loads all intraday data in batch queries to avoid
        per-day database hits.
        """
        from macro_mechanics.config import Config
        from macro_mechanics.database.session import marketdata_session_scope
        from macro_mechanics.database.models import IBKRPriceData
        
        cfg = Config()
        
        # Pre-load all intraday data in one query per symbol
        intraday_cache = {}
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())
        
        with marketdata_session_scope(cfg.database) as session:
            for symbol in self.config.target_symbols:
                bars = session.query(IBKRPriceData).filter(
                    IBKRPriceData.symbol == symbol,
                    IBKRPriceData.bar_size == self.config.bar_size,
                    IBKRPriceData.date >= start_dt,
                    IBKRPriceData.date <= end_dt,
                ).order_by(IBKRPriceData.date).all()
                
                if bars:
                    intraday_cache[symbol] = pd.DataFrame([{
                        'date': b.date,
                        'open': b.open,
                        'high': b.high,
                        'low': b.low,
                        'close': b.close,
                        'volume': b.volume,
                    } for b in bars])
        
        # Process each trading day
        all_features = []
        current = start_date
        while current <= end_date:
            if current.weekday() < 5:  # Skip weekends
                features = self._compute_features_for_day_cached(current, intraday_cache)
                all_features.append(features)
            current += timedelta(days=1)
        
        if not all_features:
            return pd.DataFrame()
        
        return pd.DataFrame(all_features)
    
    def _compute_features_for_day_cached(
        self,
        target_date: date,
        intraday_cache: Dict[str, pd.DataFrame],
    ) -> Dict[str, float]:
        """
        Compute intraday wavelet features using pre-cached data.
        
        Much faster than compute_features_for_day() which queries DB each time.
        """
        features = {'date': target_date}
        
        # Trading day boundaries
        day_start = datetime.combine(target_date, datetime.min.time().replace(hour=9, minute=30))
        day_end = datetime.combine(target_date, datetime.min.time().replace(hour=16, minute=0))
        
        for symbol in self.config.target_symbols:
            prefix = symbol.lower()
            
            # Get cached data for this symbol and filter to this day
            df = intraday_cache.get(symbol)
            
            if df is None or len(df) == 0:
                # No data - use defaults
                features.update(self._get_default_features(prefix))
                continue
            
            # Filter to target date
            day_df = df[(df['date'] >= day_start) & (df['date'] <= day_end)]
            
            if len(day_df) < self.config.min_bars:
                features.update(self._get_default_features(prefix))
                continue
            
            # Decompose and extract features
            closes = day_df['close'].values
            coeffs = self._decompose(closes)
            
            features.update(self._compute_energy_features(coeffs, prefix))
            features.update(self._compute_regime_change_signal(coeffs, prefix))
            features.update(self._compute_noise_ratio(coeffs, prefix))
            features.update(self._compute_session_features(day_df, coeffs, prefix))
        
        return features
    
    def _get_default_features(self, prefix: str) -> Dict[str, float]:
        """Return default features when no intraday data is available."""
        return {
            f'{prefix}_intraday_trend_energy': 0.25,
            f'{prefix}_intraday_noise_energy': 0.25,
            f'{prefix}_intraday_regime_change': 0.0,
            f'{prefix}_intraday_cross_scale': 0.0,
            f'{prefix}_intraday_noise_ratio': 0.5,
            f'{prefix}_morning_trend': 0.0,
            f'{prefix}_afternoon_trend': 0.0,
            f'{prefix}_closing_acceleration': 0.0,
        }


# Feature column names for RL environment
INTRADAY_WAVELET_FEATURES = [
    # SPY intraday decomposition
    'spy_intraday_trend_energy',
    'spy_intraday_noise_energy',
    'spy_intraday_regime_change',
    'spy_intraday_noise_ratio',
    'spy_morning_trend',
    'spy_afternoon_trend',
    'spy_closing_acceleration',
    
    # VIX intraday decomposition
    'vix_intraday_trend_energy',
    'vix_intraday_noise_energy',
    'vix_intraday_regime_change',
    'vix_intraday_noise_ratio',
    'vix_morning_trend',
    'vix_afternoon_trend',
    'vix_closing_acceleration',
    
    # TLT intraday decomposition
    'tlt_intraday_trend_energy',
    'tlt_intraday_noise_energy',
    'tlt_intraday_regime_change',
    
    # XLK intraday decomposition (tech as leading indicator)
    'xlk_intraday_regime_change',
    'xlk_morning_trend',
    'xlk_closing_acceleration',
]


def add_intraday_wavelet_features(
    df: pd.DataFrame,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> pd.DataFrame:
    """
    Add intraday wavelet features to a daily feature DataFrame.
    
    Args:
        df: Daily feature DataFrame with 'date' column
        start_date: Start date (defaults to min date in df)
        end_date: End date (defaults to max date in df)
        
    Returns:
        DataFrame with intraday wavelet features added
    """
    if not PYWT_AVAILABLE:
        warnings.warn("PyWavelets not available. Skipping intraday wavelet features.")
        for col in INTRADAY_WAVELET_FEATURES:
            df[col] = 0.0
        return df
    
    # Determine date range
    if start_date is None:
        start_date = df['date'].min()
        if hasattr(start_date, 'date'):
            start_date = start_date.date()
    if end_date is None:
        end_date = df['date'].max()
        if hasattr(end_date, 'date'):
            end_date = end_date.date()
    
    # Compute intraday features
    engineer = IntradayWaveletEngineer()
    intraday_df = engineer.compute_features_for_range(start_date, end_date)
    
    if intraday_df.empty:
        warnings.warn("No intraday data available for the date range.")
        for col in INTRADAY_WAVELET_FEATURES:
            df[col] = 0.0
        return df
    
    # Merge on date
    df['date_key'] = pd.to_datetime(df['date']).dt.date
    intraday_df['date_key'] = pd.to_datetime(intraday_df['date']).dt.date
    
    df = df.merge(
        intraday_df.drop(columns=['date']),
        on='date_key',
        how='left'
    )
    
    df = df.drop(columns=['date_key'])
    
    # Fill missing with defaults
    for col in df.columns:
        if 'intraday' in col:
            df[col] = df[col].fillna(0.0)
    
    return df


# =============================================================================
# TEST
# =============================================================================

if __name__ == "__main__":
    from datetime import date
    
    print("Intraday Wavelet Features Test")
    print("=" * 60)
    
    engineer = IntradayWaveletEngineer()
    
    # Test single day
    test_date = date(2025, 12, 26)  # Most recent data
    print(f"\nComputing features for {test_date}...")
    
    features = engineer.compute_features_for_day(test_date)
    
    print(f"\nFeatures computed: {len(features) - 1}")  # -1 for date
    for key, value in list(features.items())[:10]:
        if key != 'date':
            print(f"  {key}: {value:.4f}")
    
    print("\n" + "=" * 60)
    print("Intraday Wavelet Feature Names:")
    for name in INTRADAY_WAVELET_FEATURES[:10]:
        print(f"  - {name}")

