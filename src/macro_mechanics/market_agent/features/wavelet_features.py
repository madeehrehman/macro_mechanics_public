"""
Wavelet Feature Engineering for Market Regime Detection.

Philosophy: Markets are non-stationary dynamical systems. Fourier analysis assumes
stationarity and smears events across all time. Wavelets provide TIME-LOCALIZED
frequency analysis - we know WHEN a frequency component occurred.

Key advantages over Fourier:
1. Multi-resolution: Coarse for trends, fine for sudden events
2. Time localization: Captures when a regime change happened
3. Non-stationarity: Designed for signals whose properties change over time
4. Edge handling: Better boundary conditions than FFT

Academic validation:
- Springer 2025: "Wavelet + Deep RL yields higher Sharpe ratios"
- WFDiffuser (arXiv): "DWT effectively mitigates frequency shifts"
- FreQuant (KDD 2024): Multi-frequency analysis for portfolio optimization

Usage:
    engineer = WaveletFeatureEngineer()
    features = engineer.compute_all_features(df)
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import warnings

# PyWavelets for wavelet decomposition
try:
    import pywt
    PYWT_AVAILABLE = True
except ImportError:
    PYWT_AVAILABLE = False
    warnings.warn("PyWavelets not installed. Wavelet features will be disabled.")


@dataclass
class WaveletConfig:
    """Configuration for wavelet decomposition."""
    
    # Wavelet type: 'db4' (Daubechies-4) is standard for financial data
    # - db4: Good balance of smoothness and localization
    # - haar: Simplest, good for detecting sharp jumps
    # - sym5: Symmetric, less phase distortion
    wavelet: str = 'db4'
    
    # Decomposition levels (each level doubles the time scale)
    # With 9-day lookback and 3 levels:
    # Level 1: ~1-2 day cycles (noise/daily)
    # Level 2: ~2-4 day cycles (short-term)
    # Level 3: ~4-8 day cycles (weekly)
    # Trend: 8+ day component
    levels: int = 3
    
    # Minimum data points needed (should be >= 2^levels)
    # 2^3 = 8, so 9 days works
    min_samples: int = 9
    
    # Series to decompose
    target_series: List[str] = None
    
    def __post_init__(self):
        if self.target_series is None:
            self.target_series = ['vix', 'spy_return', 'move_index', 'curve_10y2y']


class WaveletFeatureEngineer:
    """
    Extract wavelet-based features for market regime detection.
    
    Decomposes time series into multi-resolution components:
    - Approximation (trend): Low-frequency, long-term direction
    - Details (cycles): Activity at different time scales
    
    Features extracted:
    1. Energy distribution: Where is the action? (trend vs cycles vs noise)
    2. Recent activity: What's happening NOW at each scale
    3. Trend metrics: Direction, strength, persistence
    4. Regime change signals: Cross-scale activity spikes
    5. Noise ratio: Choppy or clean markets
    """
    
    def __init__(self, config: Optional[WaveletConfig] = None):
        self.config = config or WaveletConfig()
        
        if not PYWT_AVAILABLE:
            raise ImportError(
                "PyWavelets required for wavelet features. "
                "Install with: pip install PyWavelets"
            )
    
    def decompose(self, series: np.ndarray) -> Dict[str, np.ndarray]:
        """
        Multi-resolution wavelet decomposition.
        
        Args:
            series: 1D time series array
            
        Returns:
            Dictionary with decomposition levels:
            - 'trend': Approximation coefficients (lowest frequency)
            - 'cycle_Xd': Detail coefficients at different scales
            - 'noise': Highest frequency detail (typically noise)
        """
        if len(series) < self.config.min_samples:
            # Pad with edge values if too short
            pad_size = self.config.min_samples - len(series)
            series = np.pad(series, (pad_size, 0), mode='edge')
        
        # Perform wavelet decomposition
        coeffs = pywt.wavedec(series, self.config.wavelet, level=self.config.levels)
        
        # Name the components meaningfully
        # coeffs[0] = approximation (trend)
        # coeffs[1] = detail level N (slowest varying detail)
        # coeffs[-1] = detail level 1 (fastest varying, noise)
        
        result = {
            'trend': coeffs[0],  # ~8+ day component (weekly+)
        }
        
        # Name detail levels by approximate period
        # With 3 levels: 8d (weekly), 4d (mid-week), 2d (daily noise)
        periods = [8, 4, 2]  # Approximate periods in days
        for i, (coef, period) in enumerate(zip(coeffs[1:], periods)):
            if i == len(coeffs) - 2:  # Last detail level
                result['noise'] = coef
            else:
                result[f'cycle_{period}d'] = coef
        
        return result
    
    def compute_energy_features(
        self, 
        coeffs: Dict[str, np.ndarray], 
        name: str
    ) -> Dict[str, float]:
        """
        Compute energy distribution across scales.
        
        High trend energy = trending market
        High cycle energy = oscillating market
        High noise energy = choppy/uncertain market
        """
        features = {}
        
        # Total energy (Parseval's theorem)
        total_energy = sum(np.sum(c**2) for c in coeffs.values())
        
        if total_energy < 1e-10:
            # Flat signal, return zeros
            for key in coeffs.keys():
                features[f'{name}_wavelet_{key}_energy'] = 0.0
            return features
        
        # Normalized energy at each scale
        for key, c in coeffs.items():
            energy = np.sum(c**2) / total_energy
            features[f'{name}_wavelet_{key}_energy'] = float(energy)
        
        # Derived: trend vs cycle ratio
        trend_energy = features.get(f'{name}_wavelet_trend_energy', 0)
        cycle_energy = sum(
            v for k, v in features.items() 
            if 'cycle' in k and 'energy' in k
        )
        features[f'{name}_wavelet_trend_cycle_ratio'] = (
            trend_energy / (cycle_energy + 1e-8)
        )
        
        return features
    
    def compute_activity_features(
        self, 
        coeffs: Dict[str, np.ndarray], 
        name: str
    ) -> Dict[str, float]:
        """
        Compute recent activity at each scale.
        
        Uses the most recent coefficients to capture current dynamics.
        """
        features = {}
        
        for key, c in coeffs.items():
            if len(c) == 0:
                continue
            
            # Last coefficient = most recent activity at this scale
            features[f'{name}_wavelet_{key}_recent'] = float(c[-1])
            
            # Activity level (std of recent coefficients)
            window = min(5, len(c))
            if window > 1:
                activity = np.std(c[-window:])
                features[f'{name}_wavelet_{key}_activity'] = float(activity)
            else:
                features[f'{name}_wavelet_{key}_activity'] = 0.0
        
        return features
    
    def compute_trend_features(
        self, 
        coeffs: Dict[str, np.ndarray], 
        series: np.ndarray,
        name: str
    ) -> Dict[str, float]:
        """
        Extract trend direction and strength.
        
        The approximation coefficients capture the underlying trend
        without high-frequency noise.
        """
        features = {}
        
        trend = coeffs.get('trend', np.array([]))
        
        if len(trend) < 2:
            features[f'{name}_wavelet_trend_direction'] = 0.0
            features[f'{name}_wavelet_trend_strength'] = 0.0
            features[f'{name}_wavelet_trend_acceleration'] = 0.0
            return features
        
        # Trend direction: sign of recent change
        direction = np.sign(trend[-1] - trend[-2])
        features[f'{name}_wavelet_trend_direction'] = float(direction)
        
        # Trend strength: magnitude relative to series volatility
        series_std = np.std(series) if len(series) > 1 else 1.0
        strength = abs(trend[-1] - trend[0]) / (series_std + 1e-8)
        features[f'{name}_wavelet_trend_strength'] = float(np.clip(strength, 0, 5))
        
        # Trend acceleration: is trend strengthening or weakening?
        if len(trend) >= 3:
            recent_slope = trend[-1] - trend[-2]
            prev_slope = trend[-2] - trend[-3]
            acceleration = recent_slope - prev_slope
            features[f'{name}_wavelet_trend_acceleration'] = float(
                np.clip(acceleration / (series_std + 1e-8), -3, 3)
            )
        else:
            features[f'{name}_wavelet_trend_acceleration'] = 0.0
        
        return features
    
    def compute_regime_change_features(
        self, 
        coeffs: Dict[str, np.ndarray], 
        name: str
    ) -> Dict[str, float]:
        """
        Detect regime changes using cross-scale analysis.
        
        Key insight: Regime changes affect ALL scales simultaneously.
        If we see elevated activity at trend, cycles, AND noise levels,
        something fundamental is changing.
        """
        features = {}
        
        # Compute activity at each scale
        activities = []
        for key, c in coeffs.items():
            if len(c) >= 3:
                activity = np.std(c[-3:])
                activities.append(activity)
        
        if not activities:
            features[f'{name}_regime_change_signal'] = 0.0
            features[f'{name}_cross_scale_activity'] = 0.0
            return features
        
        activities = np.array(activities)
        median_activity = np.median(activities)
        
        # Count how many scales are above-median active
        active_scales = np.sum(activities > median_activity)
        total_scales = len(activities)
        
        # Regime change signal: fraction of scales that are active
        regime_signal = active_scales / total_scales
        features[f'{name}_regime_change_signal'] = float(regime_signal)
        
        # Cross-scale activity: geometric mean of activities
        # (penalizes if any scale is quiet)
        cross_activity = np.exp(np.mean(np.log(activities + 1e-8)))
        features[f'{name}_cross_scale_activity'] = float(cross_activity)
        
        return features
    
    def compute_noise_features(
        self, 
        coeffs: Dict[str, np.ndarray], 
        name: str
    ) -> Dict[str, float]:
        """
        Compute noise-related features.
        
        High noise ratio = choppy, mean-reverting market
        Low noise ratio = clean trends, momentum works
        """
        features = {}
        
        noise = coeffs.get('noise', np.array([]))
        total_energy = sum(np.sum(c**2) for c in coeffs.values())
        
        if total_energy < 1e-10 or len(noise) == 0:
            features[f'{name}_wavelet_noise_ratio'] = 0.0
            features[f'{name}_wavelet_snr'] = 0.0
            return features
        
        noise_energy = np.sum(noise**2)
        signal_energy = total_energy - noise_energy
        
        # Noise ratio: fraction of energy in noise
        noise_ratio = noise_energy / total_energy
        features[f'{name}_wavelet_noise_ratio'] = float(noise_ratio)
        
        # Signal-to-noise ratio (in dB-like scale)
        snr = np.log10(signal_energy / (noise_energy + 1e-8) + 1)
        features[f'{name}_wavelet_snr'] = float(np.clip(snr, 0, 5))
        
        return features
    
    def compute_features_for_series(
        self, 
        series: np.ndarray, 
        name: str
    ) -> Dict[str, float]:
        """
        Compute all wavelet features for a single time series.
        
        Args:
            series: 1D numpy array of values
            name: Name prefix for features (e.g., 'vix', 'spy')
            
        Returns:
            Dictionary of feature_name -> value
        """
        # Handle NaN and short series
        series = np.array(series)
        series = series[~np.isnan(series)]
        
        if len(series) < self.config.min_samples // 2:
            # Return zeros if too little data
            return self._get_zero_features(name)
        
        # Decompose
        coeffs = self.decompose(series)
        
        # Compute all feature types
        features = {}
        features.update(self.compute_energy_features(coeffs, name))
        features.update(self.compute_activity_features(coeffs, name))
        features.update(self.compute_trend_features(coeffs, series, name))
        features.update(self.compute_regime_change_features(coeffs, name))
        features.update(self.compute_noise_features(coeffs, name))
        
        return features
    
    def _get_zero_features(self, name: str) -> Dict[str, float]:
        """Return zero-valued features when data is insufficient."""
        return {
            f'{name}_wavelet_trend_energy': 0.0,
            f'{name}_wavelet_cycle_8d_energy': 0.0,
            f'{name}_wavelet_cycle_4d_energy': 0.0,
            f'{name}_wavelet_noise_energy': 0.0,
            f'{name}_wavelet_trend_cycle_ratio': 1.0,
            f'{name}_wavelet_trend_recent': 0.0,
            f'{name}_wavelet_trend_activity': 0.0,
            f'{name}_wavelet_trend_direction': 0.0,
            f'{name}_wavelet_trend_strength': 0.0,
            f'{name}_wavelet_trend_acceleration': 0.0,
            f'{name}_regime_change_signal': 0.0,
            f'{name}_cross_scale_activity': 0.0,
            f'{name}_wavelet_noise_ratio': 0.5,
            f'{name}_wavelet_snr': 1.0,
        }
    
    def compute_all_features(
        self, 
        df: pd.DataFrame,
        lookback: int = 9
    ) -> pd.DataFrame:
        """
        Compute wavelet features for all target series.
        
        Args:
            df: DataFrame with date index and target columns
            lookback: Number of rows to use for decomposition (default: 9 days)
            
        Returns:
            DataFrame with wavelet features added
        """
        # Determine which series to process
        series_to_process = []
        column_mapping = {
            'vix': 'vix',
            'spy_return': 'spy_return',
            'move_index': 'move_index',
            'curve_10y2y': 'curve_10y2y',
        }
        
        for target, col in column_mapping.items():
            if col in df.columns:
                series_to_process.append((target, col))
        
        if not series_to_process:
            warnings.warn("No target series found for wavelet decomposition")
            return df
        
        # Process each row (using lookback window)
        all_features = []
        
        for idx in range(len(df)):
            row_features = {}
            
            for name, col in series_to_process:
                # Get lookback window
                start_idx = max(0, idx - lookback + 1)
                window = df[col].iloc[start_idx:idx + 1].values
                
                # Compute features
                features = self.compute_features_for_series(window, name)
                row_features.update(features)
            
            all_features.append(row_features)
        
        # Convert to DataFrame and join
        features_df = pd.DataFrame(all_features, index=df.index)
        
        return pd.concat([df, features_df], axis=1)
    
    def get_feature_names(self) -> List[str]:
        """Get list of all wavelet feature names."""
        feature_names = []
        
        for target in self.config.target_series:
            # Map to actual column names
            name = target.replace('_index', '').replace('_return', '')
            feature_names.extend([
                f'{name}_wavelet_trend_energy',
                f'{name}_wavelet_cycle_8d_energy',
                f'{name}_wavelet_cycle_4d_energy',
                f'{name}_wavelet_noise_energy',
                f'{name}_wavelet_trend_cycle_ratio',
                f'{name}_wavelet_trend_direction',
                f'{name}_wavelet_trend_strength',
                f'{name}_wavelet_trend_acceleration',
                f'{name}_regime_change_signal',
                f'{name}_cross_scale_activity',
                f'{name}_wavelet_noise_ratio',
                f'{name}_wavelet_snr',
            ])
        
        return feature_names


# =============================================================================
# COMPACT FEATURE SET FOR RL ENVIRONMENT
# =============================================================================
# These are the most important wavelet features for regime detection

WAVELET_FEATURE_COLUMNS = [
    # VIX decomposition (volatility regime) - 9-day lookback
    'vix_wavelet_trend_energy',       # Is VIX trending or cycling?
    'vix_wavelet_trend_direction',    # VIX trend up or down?
    'vix_wavelet_noise_ratio',        # Choppy or clean vol?
    'vix_regime_change_signal',       # Vol regime shifting?
    
    # SPY decomposition (market regime) - 9-day lookback
    'spy_wavelet_trend_energy',       # Trending or range-bound?
    'spy_wavelet_trend_direction',    # Bull or bear trend?
    'spy_wavelet_noise_ratio',        # Clean moves or chop?
    'spy_regime_change_signal',       # Market regime shifting?
    
    # MOVE decomposition (bond stress) - 9-day lookback
    'move_wavelet_trend_energy',      # Bond vol trending?
    'move_wavelet_trend_direction',   # Rising or falling stress?
    'move_regime_change_signal',      # Bond regime shifting?
    
    # Yield curve decomposition (rate regime) - 9-day lookback
    'curve_10y2y_wavelet_trend_direction',  # Steepening or flattening?
    'curve_10y2y_wavelet_trend_strength',   # How strong is the move?
    'curve_10y2y_regime_change_signal',     # Rate regime shifting?
]


def add_wavelet_features_to_dataframe(
    df: pd.DataFrame,
    lookback: int = 9
) -> pd.DataFrame:
    """
    Convenience function to add wavelet features to a dataframe.
    
    Args:
        df: DataFrame with market data
        lookback: Window size for wavelet decomposition (default: 9 days)
        
    Returns:
        DataFrame with wavelet features added
    """
    if not PYWT_AVAILABLE:
        warnings.warn("PyWavelets not available. Skipping wavelet features.")
        return df
    
    engineer = WaveletFeatureEngineer()
    return engineer.compute_all_features(df, lookback=lookback)


# =============================================================================
# TEST / DEMO
# =============================================================================

if __name__ == "__main__":
    # Test with synthetic data
    np.random.seed(42)
    
    # Create synthetic market data (only need ~20 days for 9-day lookback)
    n = 30
    t = np.arange(n)
    
    # VIX: Mean-reverting with occasional spikes
    vix = 15 + 5 * np.sin(2 * np.pi * t / 10) + np.random.randn(n) * 2
    vix[15:18] += 15  # Spike
    
    # SPY returns: Trending with noise
    spy_return = 0.0005 + 0.01 * np.sin(2 * np.pi * t / 20) + np.random.randn(n) * 0.01
    
    # Create DataFrame
    df = pd.DataFrame({
        'date': pd.date_range('2024-01-01', periods=n),
        'vix': vix,
        'spy_return': spy_return,
        'move_index': vix * 5 + np.random.randn(n) * 10,  # Correlated with VIX
        'curve_10y2y': -0.5 + 0.3 * np.sin(2 * np.pi * t / 15) + np.random.randn(n) * 0.1,
    })
    
    # Compute features with 9-day lookback
    engineer = WaveletFeatureEngineer()
    df_with_features = engineer.compute_all_features(df, lookback=9)
    
    print("Wavelet Features Demo (9-day lookback)")
    print("=" * 60)
    print(f"Lookback: 9 days (fast, responsive)")
    print(f"Decomposition levels: 3 (weekly + mid-week + daily)")
    print()
    print(f"Original columns: {len(df.columns)}")
    print(f"With wavelets: {len(df_with_features.columns)}")
    print(f"New features: {len(df_with_features.columns) - len(df.columns)}")
    print()
    
    # Show last row features
    print("Sample features (last row):")
    wavelet_cols = [c for c in df_with_features.columns if 'wavelet' in c or 'regime_change' in c]
    for col in wavelet_cols[:10]:
        print(f"  {col}: {df_with_features[col].iloc[-1]:.4f}")
    
    print()
    print("Feature names for RL environment:")
    for name in WAVELET_FEATURE_COLUMNS:
        print(f"  - {name}")

