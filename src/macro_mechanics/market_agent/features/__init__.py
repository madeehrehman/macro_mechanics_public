"""
Feature Engineering for RL Agent
=================================

Contains feature extraction and transformation pipelines
for the market regime detection RL agent.

Modules:
    - wavelet_features: Wavelet decomposition for multi-scale analysis
    - intraday_wavelets: Intraday wavelet features from 5-min bars
"""

from macro_mechanics.market_agent.features.wavelet_features import (
    WaveletFeatureEngineer,
    WaveletConfig,
    WAVELET_FEATURE_COLUMNS,
    add_wavelet_features_to_dataframe,
)

# Note: intraday_wavelets imports are optional as they have more dependencies
try:
    from macro_mechanics.market_agent.features.intraday_wavelets import (
        IntradayWaveletEngineer,
        IntradayWaveletConfig,
        INTRADAY_WAVELET_FEATURE_COLUMNS,
    )
    _INTRADAY_AVAILABLE = True
except ImportError:
    _INTRADAY_AVAILABLE = False

__all__ = [
    "WaveletFeatureEngineer",
    "WaveletConfig",
    "WAVELET_FEATURE_COLUMNS",
    "add_wavelet_features_to_dataframe",
]

if _INTRADAY_AVAILABLE:
    __all__.extend([
        "IntradayWaveletEngineer",
        "IntradayWaveletConfig",
        "INTRADAY_WAVELET_FEATURE_COLUMNS",
    ])
