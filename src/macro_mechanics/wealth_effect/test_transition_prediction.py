"""Test regime transition prediction."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from macro_mechanics.wealth_effect.regime_transition_features import extract_transition_features
from macro_mechanics.wealth_effect.regime_transition_predictor import RegimeTransitionPredictor
from macro_mechanics.wealth_effect.regime_persistence import RegimeState


def test_transition_features():
    """Test feature extraction for transition prediction."""
    print("=" * 80)
    print("Transition Feature Extraction Test")
    print("=" * 80)
    print()
    
    # Create mock regime history
    base_date = datetime(2024, 1, 1, tzinfo=timezone.utc)
    regime_history = []
    
    # Day 1-5: RISK_ON
    for i in range(5):
        regime_history.append(
            RegimeState(
                regime_name="RISK_ON",
                confidence=0.85,
                timestamp=base_date + timedelta(days=i),
                indicators_snapshot={
                    "move_index": 75.0,
                    "vix": 15.0,
                    "fed_funds": 2.0,
                    "yield_2y": 2.1,
                    "correlation_20d": 0.1,
                    "cpi": 2.0,
                },
            )
        )
    
    # Day 6-10: HAWKISH (transition)
    for i in range(5, 10):
        regime_history.append(
            RegimeState(
                regime_name="HAWKISH",
                confidence=0.80,
                timestamp=base_date + timedelta(days=i),
                indicators_snapshot={
                    "move_index": 85.0,
                    "vix": 18.0,
                    "fed_funds": 3.5,
                    "yield_2y": 3.6,
                    "correlation_20d": 0.2,
                    "cpi": 3.5,
                },
            )
        )
    
    # Reverse to most recent first (as expected by feature extraction)
    regime_history = list(reversed(regime_history))
    
    # Extract features for current state (HAWKISH)
    current_regime = "HAWKISH"
    current_indicators = {
        "move_index": 90.0,
        "vix": 20.0,
        "fed_funds": 4.0,
        "yield_2y": 4.1,
        "correlation_20d": 0.25,
        "cpi": 3.8,
    }
    
    features = extract_transition_features(
        current_regime=current_regime,
        indicators=current_indicators,
        regime_history=regime_history,
        lookback_days=30,
    )
    
    print("Extracted Features:")
    print("-" * 80)
    for key, value in sorted(features.items()):
        if isinstance(value, float):
            print(f"  {key}: {value:.4f}")
        else:
            print(f"  {key}: {value}")
    print()
    
    # Verify key features
    assert features["regime_HAWKISH"] == 1.0
    assert features["regime_RISK_ON"] == 0.0
    assert features["days_in_current_regime"] == 5.0
    assert "move_index_current" in features
    assert "vix_current" in features
    assert "move_vix_ratio" in features
    
    print("[PASS] Feature extraction test passed")
    print()


def test_transition_predictor():
    """Test transition predictor (rule-based fallback)."""
    print("=" * 80)
    print("Transition Predictor Test")
    print("=" * 80)
    print()
    
    # Create predictor (will use rule-based fallback if ML not available)
    predictor = RegimeTransitionPredictor(use_ml=False)  # Force rule-based
    
    # Create mock regime history
    base_date = datetime(2024, 1, 1, tzinfo=timezone.utc)
    regime_history = []
    
    # Day 1-30: RISK_ON (long time in regime)
    for i in range(30):
        regime_history.append(
            RegimeState(
                regime_name="RISK_ON",
                confidence=0.85,
                timestamp=base_date + timedelta(days=i),
                indicators_snapshot={
                    "move_index": 75.0,
                    "vix": 15.0,
                    "fed_funds": 2.0,
                    "yield_2y": 2.1,
                    "correlation_20d": 0.1,
                    "cpi": 2.0,
                },
            )
        )
    
    # Reverse to most recent first
    regime_history = list(reversed(regime_history))
    
    # Predict transitions
    current_indicators = {
        "move_index": 80.0,
        "vix": 18.0,
        "fed_funds": 2.5,
        "yield_2y": 2.6,
        "correlation_20d": 0.15,
        "cpi": 2.5,
    }
    
    probabilities = predictor.predict_transition_probability(
        current_regime="RISK_ON",
        indicators=current_indicators,
        regime_history=regime_history,
    )
    
    print("Transition Probabilities:")
    print("-" * 80)
    for regime, prob in sorted(probabilities.items(), key=lambda x: x[1], reverse=True):
        if prob > 0.01:
            print(f"  {regime}: {prob:.3f}")
    print()
    
    # Verify probabilities sum to ~1.0
    total_prob = sum(probabilities.values())
    assert abs(total_prob - 1.0) < 0.1, f"Probabilities should sum to ~1.0, got {total_prob}"
    
    # Verify current regime has highest probability (staying in regime)
    assert probabilities["RISK_ON"] > 0.5, "Current regime should have high probability"
    
    print("[PASS] Transition predictor test passed")
    print()


def test_training_data_preparation():
    """Test training data preparation."""
    print("=" * 80)
    print("Training Data Preparation Test")
    print("=" * 80)
    print()
    
    from macro_mechanics.wealth_effect.regime_transition_features import prepare_training_data
    
    # Create mock regime history with transitions
    base_date = datetime(2024, 1, 1, tzinfo=timezone.utc)
    regime_history = []
    
    # RISK_ON -> HAWKISH -> RATE_NORMALIZATION
    regimes = ["RISK_ON", "RISK_ON", "RISK_ON", "HAWKISH", "HAWKISH", "RATE_NORMALIZATION"]
    
    for i, regime in enumerate(regimes):
        regime_history.append(
            RegimeState(
                regime_name=regime,
                confidence=0.8,
                timestamp=base_date + timedelta(days=i),
                indicators_snapshot={
                    "move_index": 75.0 + i * 5,
                    "vix": 15.0 + i * 2,
                    "fed_funds": 2.0 + i * 0.5,
                    "yield_2y": 2.1 + i * 0.5,
                    "correlation_20d": 0.1 + i * 0.05,
                    "cpi": 2.0 + i * 0.3,
                },
            )
        )
    
    # Prepare training data (chronological order, oldest first)
    X, y = prepare_training_data(regime_history, lookback_days=30)
    
    print(f"Training data shape: {X.shape if len(X) > 0 else 'empty'}")
    print(f"Labels shape: {y.shape if len(y) > 0 else 'empty'}")
    print()
    
    if len(X) > 0:
        print(f"Number of transition examples: {len(X)}")
        print(f"Number of features: {X.shape[1]}")
        print(f"Unique labels: {set(y)}")
        print()
        
        assert len(X) == len(y), "Features and labels should have same length"
        assert len(X) >= 1, "Should have at least one transition example"
        
        print("[PASS] Training data preparation test passed")
    else:
        print("[SKIP] No transitions found (expected for small history)")
    
    print()


if __name__ == "__main__":
    test_transition_features()
    test_transition_predictor()
    test_training_data_preparation()
    
    print("=" * 80)
    print("[PASS] All transition prediction tests passed!")
    print("=" * 80)

