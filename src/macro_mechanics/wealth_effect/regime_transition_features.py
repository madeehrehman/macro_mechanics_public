"""Feature engineering for regime transition prediction.

Extracts features from current regime state and historical indicators
to predict regime transitions.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from loguru import logger

from .regime_persistence import RegimeState


def extract_transition_features(
    current_regime: str,
    indicators: Dict[str, float],
    regime_history: List[RegimeState],
    lookback_days: int = 30,
) -> Dict[str, float]:
    """
    Extract features for regime transition prediction.
    
    Features:
    1. Current regime (encoded as one-hot)
    2. Days in current regime
    3. Indicator trends (slopes over N days)
    4. Indicator momentum (rate of change)
    5. Volatility trends (MOVE, VIX)
    6. Correlation trends
    7. Historical transition patterns
    
    Args:
        current_regime: Current regime name
        indicators: Current indicator values (move_index, vix, fed_funds, etc.)
        regime_history: Historical regime states (most recent first)
        lookback_days: Number of days to look back for trends
    
    Returns:
        Dictionary of feature names to values
    """
    features = {}
    
    # 1. Current regime encoding (one-hot for each regime)
    regime_names = [
        "LIQUIDITY_CRISIS",
        "EQUITY_CRISIS",
        "STAGFLATION",
        "BOND_BEAR_MARKET",
        "INFLATION_STRESS",
        "HAWKISH",
        "RATE_NORMALIZATION",
        "DOVISH_PIVOT",
        "FLIGHT_TO_QUALITY",
        "TIGHTENING_PLATEAU",
        "GOLDILOCKS",
        "RISK_ON",
        "TRANSITIONAL",
    ]
    for regime in regime_names:
        features[f"regime_{regime}"] = 1.0 if current_regime == regime else 0.0
    
    # 2. Days in current regime
    if regime_history:
        days_in_regime = 0
        for state in regime_history:
            if state.regime_name == current_regime:
                days_in_regime += 1
            else:
                break
        features["days_in_current_regime"] = float(days_in_regime)
    else:
        features["days_in_current_regime"] = 1.0
    
    # 3. Indicator trends (slopes over lookback period)
    if len(regime_history) >= 2:
        # Get historical indicators from regime history
        historical_values = {}
        for indicator in ["move_index", "vix", "fed_funds", "yield_2y", "correlation_20d", "cpi"]:
            historical_values[indicator] = []
            for state in regime_history[:lookback_days]:
                if state.indicators_snapshot and indicator in state.indicators_snapshot:
                    historical_values[indicator].append(state.indicators_snapshot[indicator])
        
        # Calculate slopes (trends)
        for indicator, values in historical_values.items():
            if len(values) >= 5:  # Need at least 5 points for meaningful slope
                x = np.arange(len(values))
                slope = np.polyfit(x, values, 1)[0] if len(values) > 1 else 0.0
                features[f"{indicator}_trend"] = float(slope)
            else:
                features[f"{indicator}_trend"] = 0.0
    else:
        # No history, set trends to zero
        for indicator in ["move_index", "vix", "fed_funds", "yield_2y", "correlation_20d", "cpi"]:
            features[f"{indicator}_trend"] = 0.0
    
    # 4. Indicator momentum (rate of change)
    if len(regime_history) >= 2:
        current_values = {}
        previous_values = {}
        
        # Get current and previous indicator values
        if regime_history[0].indicators_snapshot:
            current_values = regime_history[0].indicators_snapshot
        if len(regime_history) > 1 and regime_history[1].indicators_snapshot:
            previous_values = regime_history[1].indicators_snapshot
        
        for indicator in ["move_index", "vix", "fed_funds", "yield_2y", "correlation_20d", "cpi"]:
            if indicator in current_values and indicator in previous_values:
                if previous_values[indicator] != 0:
                    momentum = (current_values[indicator] - previous_values[indicator]) / abs(previous_values[indicator])
                else:
                    momentum = 0.0
                features[f"{indicator}_momentum"] = float(momentum)
            else:
                features[f"{indicator}_momentum"] = 0.0
    else:
        for indicator in ["move_index", "vix", "fed_funds", "yield_2y", "correlation_20d", "cpi"]:
            features[f"{indicator}_momentum"] = 0.0
    
    # 5. Current indicator values (normalized)
    for indicator, value in indicators.items():
        if value is not None:
            features[f"{indicator}_current"] = float(value)
        else:
            features[f"{indicator}_current"] = 0.0
    
    # 6. Volatility divergence (MOVE/VIX ratio)
    if "move_index" in indicators and "vix" in indicators:
        move_val = indicators.get("move_index")
        vix_val = indicators.get("vix")
        if move_val is not None and vix_val is not None and vix_val > 0:
            features["move_vix_ratio"] = float(move_val / vix_val)
        else:
            features["move_vix_ratio"] = 0.0
    else:
        features["move_vix_ratio"] = 0.0
    
    # 7. Confidence trend
    if len(regime_history) >= 5:
        recent_confidences = [state.confidence for state in regime_history[:5]]
        features["confidence_trend"] = float(np.mean(recent_confidences))
        features["confidence_volatility"] = float(np.std(recent_confidences))
    else:
        features["confidence_trend"] = regime_history[0].confidence if regime_history else 0.5
        features["confidence_volatility"] = 0.0
    
    # 8. Historical transition frequency (how often this regime transitions)
    if len(regime_history) >= 10:
        transitions = 0
        for i in range(1, min(30, len(regime_history))):
            if regime_history[i].regime_name != regime_history[i-1].regime_name:
                transitions += 1
        features["historical_transition_frequency"] = float(transitions / min(30, len(regime_history)))
    else:
        features["historical_transition_frequency"] = 0.0
    
    return features


def prepare_training_data(
    regime_history: List[RegimeState],
    lookback_days: int = 30,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Prepare training data from historical regime transitions.
    
    Args:
        regime_history: Historical regime states (chronological order, oldest first)
        lookback_days: Number of days to look back for features
    
    Returns:
        Tuple of (features_array, labels_array)
        - features_array: (n_samples, n_features) array
        - labels_array: (n_samples,) array of regime names (next regime)
    """
    if len(regime_history) < 2:
        return np.array([]), np.array([])
    
    # Sort by timestamp (oldest first)
    sorted_history = sorted(regime_history, key=lambda x: x.timestamp)
    
    features_list = []
    labels_list = []
    
    # For each point, extract features and label (next regime)
    for i in range(len(sorted_history) - 1):
        current_state = sorted_history[i]
        next_state = sorted_history[i + 1]
        
        # Only create training example if regime actually changed
        if current_state.regime_name != next_state.regime_name:
            # Extract features from current state
            indicators = current_state.indicators_snapshot or {}
            history_window = sorted_history[max(0, i - lookback_days):i + 1]
            
            features = extract_transition_features(
                current_regime=current_state.regime_name,
                indicators=indicators,
                regime_history=history_window,
                lookback_days=lookback_days,
            )
            
            features_list.append(list(features.values()))
            labels_list.append(next_state.regime_name)
    
    if not features_list:
        return np.array([]), np.array([])
    
    return np.array(features_list), np.array(labels_list)

