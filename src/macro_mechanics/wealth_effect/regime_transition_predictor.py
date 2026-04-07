"""Regime transition prediction using machine learning.

Predicts probability of transitioning from current regime to other regimes
based on historical patterns and current indicator states.
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from loguru import logger

from .regime_persistence import RegimeState
from .regime_transition_features import extract_transition_features, prepare_training_data

try:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import accuracy_score, classification_report
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False
    logger.warning("scikit-learn not available. Transition prediction will use rule-based fallback.")


class RegimeTransitionPredictor:
    """
    Predict regime transitions using machine learning.
    
    Uses Random Forest to predict probability of transitioning from
    current regime to other regimes based on:
    - Current regime state
    - Indicator trends and momentum
    - Historical transition patterns
    - Volatility divergence
    """
    
    def __init__(
        self,
        use_ml: bool = True,
        model_path: Optional[Path] = None,
    ):
        """
        Initialize transition predictor.
        
        Args:
            use_ml: Whether to use ML model (default: True). If False, uses rule-based fallback.
            model_path: Path to saved model file (optional)
        """
        self.use_ml = use_ml and SKLEARN_AVAILABLE
        self.model = None
        self.feature_names = None
        self.regime_names = [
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
        
        if model_path and model_path.exists():
            self.load_model(model_path)
        elif self.use_ml:
            # Initialize untrained model
            self.model = RandomForestClassifier(
                n_estimators=100,
                max_depth=10,
                min_samples_split=5,
                random_state=42,
                n_jobs=-1,
            )
            logger.info("Initialized Random Forest transition predictor (untrained)")
    
    def train(
        self,
        regime_history: List[RegimeState],
        test_size: float = 0.2,
        random_state: int = 42,
    ) -> Dict[str, float]:
        """
        Train model on historical regime transitions.
        
        Args:
            regime_history: Historical regime states (chronological order)
            test_size: Fraction of data to use for testing
            random_state: Random seed for reproducibility
        
        Returns:
            Dictionary with training metrics (accuracy, etc.)
        """
        if not self.use_ml:
            logger.warning("ML not available, skipping training")
            return {"accuracy": 0.0, "status": "skipped"}
        
        logger.info(f"Preparing training data from {len(regime_history)} regime states...")
        
        # Prepare training data
        X, y = prepare_training_data(regime_history)
        
        if len(X) == 0:
            logger.warning("No training data available (no regime transitions found)")
            return {"accuracy": 0.0, "status": "no_data"}
        
        logger.info(f"Training on {len(X)} transition examples")
        
        # Split into train/test
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=random_state, stratify=y
        )
        
        # Train model
        logger.info("Training Random Forest model...")
        self.model.fit(X_train, y_train)
        
        # Evaluate
        train_accuracy = accuracy_score(y_train, self.model.predict(X_train))
        test_accuracy = accuracy_score(y_test, self.model.predict(X_test))
        
        logger.info(f"Training accuracy: {train_accuracy:.2%}")
        logger.info(f"Test accuracy: {test_accuracy:.2%}")
        
        # Feature importance
        if hasattr(self.model, "feature_importances_"):
            importances = self.model.feature_importances_
            top_features = np.argsort(importances)[-10:][::-1]
            logger.info("Top 10 most important features:")
            for idx in top_features:
                logger.info(f"  Feature {idx}: {importances[idx]:.4f}")
        
        return {
            "train_accuracy": float(train_accuracy),
            "test_accuracy": float(test_accuracy),
            "n_samples": len(X),
            "n_features": X.shape[1],
            "status": "trained",
        }
    
    def predict_transition_probability(
        self,
        current_regime: str,
        indicators: Dict[str, float],
        regime_history: List[RegimeState],
    ) -> Dict[str, float]:
        """
        Predict probability of transitioning to each regime.
        
        Args:
            current_regime: Current regime name
            indicators: Current indicator values
            regime_history: Historical regime states (most recent first)
        
        Returns:
            Dictionary mapping regime names to transition probabilities (0.0-1.0)
        """
        # Initialize probabilities (default: low probability for all)
        probabilities = {regime: 0.0 for regime in self.regime_names}
        
        if not self.use_ml or self.model is None:
            # Rule-based fallback
            return self._rule_based_prediction(current_regime, indicators, regime_history)
        
        # Extract features
        features = extract_transition_features(
            current_regime=current_regime,
            indicators=indicators,
            regime_history=regime_history,
        )
        
        # Convert to array (same order as training)
        feature_array = np.array([list(features.values())])
        
        # Predict probabilities
        try:
            proba = self.model.predict_proba(feature_array)[0]
            classes = self.model.classes_
            
            # Map probabilities to regime names
            for regime, prob in zip(classes, proba):
                if regime in probabilities:
                    probabilities[regime] = float(prob)
        except Exception as e:
            logger.warning(f"ML prediction failed: {e}. Falling back to rule-based.")
            return self._rule_based_prediction(current_regime, indicators, regime_history)
        
        return probabilities
    
    def _rule_based_prediction(
        self,
        current_regime: str,
        indicators: Dict[str, float],
        regime_history: List[RegimeState],
    ) -> Dict[str, float]:
        """
        Rule-based fallback for transition prediction.
        
        Uses simple heuristics based on indicator trends.
        """
        probabilities = {regime: 0.0 for regime in self.regime_names}
        
        # If we've been in current regime for a long time, higher chance of transition
        days_in_regime = 0
        if regime_history:
            for state in regime_history:
                if state.regime_name == current_regime:
                    days_in_regime += 1
                else:
                    break
        
        # Base transition probability increases with time in regime
        base_transition_prob = min(0.3, days_in_regime / 60.0)  # Max 30% after 60 days
        
        # Distribute probability across likely transitions based on current regime
        if current_regime == "LIQUIDITY_CRISIS":
            # Likely transitions: RISK_ON, GOLDILOCKS (recovery)
            probabilities["RISK_ON"] = base_transition_prob * 0.6
            probabilities["GOLDILOCKS"] = base_transition_prob * 0.4
        elif current_regime == "RISK_ON":
            # Likely transitions: HAWKISH, INFLATION_STRESS (tightening)
            probabilities["HAWKISH"] = base_transition_prob * 0.5
            probabilities["INFLATION_STRESS"] = base_transition_prob * 0.3
            probabilities["BOND_BEAR_MARKET"] = base_transition_prob * 0.2
        elif current_regime == "HAWKISH":
            # Likely transitions: RATE_NORMALIZATION, TIGHTENING_PLATEAU
            probabilities["RATE_NORMALIZATION"] = base_transition_prob * 0.6
            probabilities["TIGHTENING_PLATEAU"] = base_transition_prob * 0.4
        else:
            # Generic: small probability of transitioning to RISK_ON
            probabilities["RISK_ON"] = base_transition_prob * 0.3
        
        # Current regime stays the same (1 - sum of transition probs)
        probabilities[current_regime] = 1.0 - sum(probabilities.values())
        probabilities[current_regime] = max(0.0, probabilities[current_regime])
        
        return probabilities
    
    def save_model(self, path: Path):
        """Save trained model to file."""
        if self.model is None:
            logger.warning("No model to save")
            return
        
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({
                "model": self.model,
                "regime_names": self.regime_names,
            }, f)
        logger.info(f"Saved transition predictor model to {path}")
    
    def load_model(self, path: Path):
        """Load trained model from file."""
        try:
            with open(path, "rb") as f:
                data = pickle.load(f)
                self.model = data["model"]
                if "regime_names" in data:
                    self.regime_names = data["regime_names"]
            logger.info(f"Loaded transition predictor model from {path}")
        except Exception as e:
            logger.error(f"Failed to load model from {path}: {e}")
            self.model = None

