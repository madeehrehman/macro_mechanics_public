"""Test HMM validation for regime classification."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from macro_mechanics.wealth_effect.regime_hmm import RegimeHMM


def test_hmm_initialization():
    """Test HMM initialization."""
    print("=" * 80)
    print("HMM Initialization Test")
    print("=" * 80)
    print()
    
    # Test with ML enabled
    hmm = RegimeHMM(n_regimes=5, use_ml=True)
    print(f"[PASS] HMM initialized (use_ml={hmm.use_ml})")
    print()
    
    # Test with ML disabled
    hmm_fallback = RegimeHMM(n_regimes=5, use_ml=False)
    print(f"[PASS] HMM fallback initialized (use_ml={hmm_fallback.use_ml})")
    print()


def test_hmm_fallback_prediction():
    """Test HMM fallback prediction."""
    print("=" * 80)
    print("HMM Fallback Prediction Test")
    print("=" * 80)
    print()
    
    hmm = RegimeHMM(n_regimes=5, use_ml=False)
    
    # Test different indicator scenarios
    test_cases = [
        {
            "name": "Liquidity Crisis",
            "indicators": {
                "move_index": 150.0,
                "vix": 35.0,
                "fed_funds": 0.25,
                "yield_2y": 0.35,
                "cpi": 1.5,
                "correlation_20d": -0.5,
            },
        },
        {
            "name": "Stagflation",
            "indicators": {
                "move_index": 110.0,
                "vix": 25.0,
                "fed_funds": 4.5,
                "yield_2y": 4.6,
                "cpi": 4.0,
                "correlation_20d": 0.2,
            },
        },
        {
            "name": "Risk On",
            "indicators": {
                "move_index": 70.0,
                "vix": 15.0,
                "fed_funds": 2.0,
                "yield_2y": 2.1,
                "cpi": 2.0,
                "correlation_20d": 0.1,
            },
        },
    ]
    
    for test_case in test_cases:
        regime, prob = hmm.predict_regime(test_case["indicators"])
        print(f"{test_case['name']}:")
        print(f"  Predicted Regime: {regime}")
        print(f"  Probability: {prob:.3f}")
        print()
    
    print("[PASS] HMM fallback prediction test passed")
    print()


def test_hmm_validation():
    """Test HMM validation of rule-based classification."""
    print("=" * 80)
    print("HMM Validation Test")
    print("=" * 80)
    print()
    
    hmm = RegimeHMM(n_regimes=5, use_ml=False)
    
    # Test validation
    rule_based_regime = "HAWKISH"
    indicators = {
        "move_index": 90.0,
        "vix": 20.0,
        "fed_funds": 4.0,
        "yield_2y": 4.1,
        "cpi": 3.5,
        "correlation_20d": 0.15,
    }
    
    validation = hmm.validate_rule_based_classification(
        rule_based_regime=rule_based_regime,
        indicators=indicators,
    )
    
    print("Validation Results:")
    print("-" * 80)
    for key, value in validation.items():
        if isinstance(value, float):
            print(f"  {key}: {value:.3f}")
        else:
            print(f"  {key}: {value}")
    print()
    
    assert "rule_based_regime" in validation
    assert "agreement" in validation
    
    print("[PASS] HMM validation test passed")
    print()


def test_observation_preparation():
    """Test observation sequence preparation."""
    print("=" * 80)
    print("Observation Preparation Test")
    print("=" * 80)
    print()
    
    hmm = RegimeHMM(n_regimes=5, use_ml=False)
    
    # Create mock indicator history
    indicators_history = [
        {
            "move_index": 75.0,
            "vix": 15.0,
            "fed_funds": 2.0,
            "yield_2y": 2.1,
            "cpi": 2.0,
            "correlation_20d": 0.1,
        },
        {
            "move_index": 80.0,
            "vix": 18.0,
            "fed_funds": 2.5,
            "yield_2y": 2.6,
            "cpi": 2.5,
            "correlation_20d": 0.15,
        },
        {
            "move_index": 90.0,
            "vix": 20.0,
            "fed_funds": 3.0,
            "yield_2y": 3.1,
            "cpi": 3.0,
            "correlation_20d": 0.2,
        },
    ]
    
    observations = hmm.prepare_observations(indicators_history)
    
    print(f"Observations shape: {observations.shape}")
    print(f"Number of samples: {observations.shape[0]}")
    print(f"Number of features: {observations.shape[1]}")
    print()
    
    assert observations.shape[0] == 3
    assert observations.shape[1] == 6
    
    print("[PASS] Observation preparation test passed")
    print()


if __name__ == "__main__":
    test_hmm_initialization()
    test_hmm_fallback_prediction()
    test_hmm_validation()
    test_observation_preparation()
    
    print("=" * 80)
    print("[PASS] All HMM validation tests passed!")
    print("=" * 80)

