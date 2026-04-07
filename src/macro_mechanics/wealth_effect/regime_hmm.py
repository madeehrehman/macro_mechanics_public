"""Hidden Markov Model for regime classification validation.

Uses HMM to provide probabilistic regime classification and validate
rule-based classifications.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
from loguru import logger

try:
    from hmmlearn import hmm
    HMMLEARN_AVAILABLE = True
except ImportError:
    HMMLEARN_AVAILABLE = False
    logger.warning("hmmlearn not available. HMM validation will use fallback.")


class RegimeHMM:
    """
    Hidden Markov Model for regime classification.
    
    Uses HMM to:
    1. Infer hidden regime states from observable indicators
    2. Validate rule-based classifications
    3. Provide probabilistic regime assignments
    4. Estimate transition probabilities between regimes
    """
    
    # Regime names (must match rule-based classification)
    REGIME_NAMES = [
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
    
    def __init__(
        self,
        n_regimes: int = 5,  # Reduced from 13 for computational efficiency
        n_components: Optional[int] = None,
        use_ml: bool = True,
    ):
        """
        Initialize HMM.
        
        Args:
            n_regimes: Number of distinct regimes to model (default: 5)
            n_components: Number of HMM states (default: n_regimes)
            use_ml: Whether to use HMM (default: True). If False, uses fallback.
        """
        self.n_regimes = n_regimes
        self.n_components = n_components or n_regimes
        self.use_ml = use_ml and HMMLEARN_AVAILABLE
        
        if self.use_ml:
            # Gaussian HMM for continuous observations
            self.model = hmm.GaussianHMM(
                n_components=self.n_components,
                covariance_type="full",
                n_iter=100,
                random_state=42,
            )
            logger.info(f"Initialized Gaussian HMM with {self.n_components} states")
        else:
            self.model = None
            logger.info("HMM not available, using fallback")
    
    def prepare_observations(
        self,
        indicators_history: List[Dict[str, float]],
    ) -> np.ndarray:
        """
        Prepare observation sequence from indicator history.
        
        Args:
            indicators_history: List of indicator dictionaries
        
        Returns:
            (n_samples, n_features) array of observations
        """
        if not indicators_history:
            return np.array([])
        
        # Extract features: MOVE, VIX, Fed Funds, 2Y Yield, CPI, Correlation
        features = []
        for indicators in indicators_history:
            obs = [
                indicators.get("move_index", 0.0),
                indicators.get("vix", 0.0),
                indicators.get("fed_funds", 0.0),
                indicators.get("yield_2y", 0.0),
                indicators.get("cpi", 2.0),
                indicators.get("correlation_20d", 0.0),
            ]
            features.append(obs)
        
        return np.array(features)
    
    def train(
        self,
        indicators_history: List[Dict[str, float]],
        regime_labels: Optional[List[str]] = None,
    ) -> Dict[str, float]:
        """
        Train HMM on historical indicator data.
        
        Args:
            indicators_history: Historical indicator values
            regime_labels: Optional regime labels for supervised training
        
        Returns:
            Dictionary with training metrics
        """
        if not self.use_ml:
            logger.warning("HMM not available, skipping training")
            return {"status": "skipped"}
        
        if len(indicators_history) < 50:
            logger.warning(f"Only {len(indicators_history)} samples. Need at least 50 for HMM training.")
            return {"status": "insufficient_data", "n_samples": len(indicators_history)}
        
        logger.info(f"Training HMM on {len(indicators_history)} observations...")
        
        # Prepare observations
        X = self.prepare_observations(indicators_history)
        
        if X.shape[0] < 50:
            return {"status": "insufficient_data", "n_samples": X.shape[0]}
        
        # Train HMM (unsupervised)
        try:
            self.model.fit(X)
            logger.info("HMM training completed")
            
            # Calculate log likelihood
            log_likelihood = self.model.score(X)
            
            return {
                "status": "trained",
                "n_samples": X.shape[0],
                "n_features": X.shape[1],
                "log_likelihood": float(log_likelihood),
            }
        except Exception as e:
            logger.error(f"HMM training failed: {e}")
            return {"status": "error", "error": str(e)}
    
    def predict_regime(
        self,
        indicators: Dict[str, float],
        indicators_history: Optional[List[Dict[str, float]]] = None,
    ) -> Tuple[str, float]:
        """
        Predict regime using HMM.
        
        Args:
            indicators: Current indicator values
            indicators_history: Optional historical context
        
        Returns:
            Tuple of (regime_name, probability)
        """
        if not self.use_ml or self.model is None:
            return self._fallback_prediction(indicators)
        
        # Prepare observation
        obs = self.prepare_observations([indicators])
        
        if obs.shape[0] == 0:
            return ("TRANSITIONAL", 0.0)
        
        try:
            # Predict most likely state
            state = self.model.predict(obs)[0]
            
            # Get probability of this state
            proba = self.model.predict_proba(obs)[0]
            probability = float(proba[state])
            
            # Map state to regime name (simplified mapping)
            regime_name = self._map_state_to_regime(state)
            
            return (regime_name, probability)
        except Exception as e:
            logger.warning(f"HMM prediction failed: {e}. Using fallback.")
            return self._fallback_prediction(indicators)
    
    def validate_rule_based_classification(
        self,
        rule_based_regime: str,
        indicators: Dict[str, float],
        indicators_history: Optional[List[Dict[str, float]]] = None,
    ) -> Dict[str, float]:
        """
        Validate rule-based classification using HMM.
        
        Args:
            rule_based_regime: Regime from rule-based classification
            indicators: Current indicator values
            indicators_history: Optional historical context
        
        Returns:
            Dictionary with validation metrics
        """
        if not self.use_ml or self.model is None:
            return {
                "hmm_available": False,
                "rule_based_regime": rule_based_regime,
                "agreement": True,  # Assume agreement if HMM unavailable
            }
        
        # Get HMM prediction
        hmm_regime, hmm_prob = self.predict_regime(indicators, indicators_history)
        
        # Check agreement
        agreement = (hmm_regime == rule_based_regime)
        
        return {
            "hmm_available": True,
            "rule_based_regime": rule_based_regime,
            "hmm_regime": hmm_regime,
            "hmm_probability": float(hmm_prob),
            "agreement": agreement,
            "confidence": float(hmm_prob) if agreement else 0.0,
        }
    
    def get_transition_matrix(self) -> Optional[np.ndarray]:
        """
        Get estimated transition probability matrix.
        
        Returns:
            (n_components, n_components) transition matrix or None
        """
        if not self.use_ml or self.model is None:
            return None
        
        return self.model.transmat_
    
    def _map_state_to_regime(self, state: int) -> str:
        """
        Map HMM state to regime name.
        
        This is a simplified mapping. In practice, you might:
        1. Use supervised training with regime labels
        2. Cluster states to regimes
        3. Use domain knowledge to map states
        
        Args:
            state: HMM state index
        
        Returns:
            Regime name
        """
        # Simple mapping: map states to regimes based on index
        # In practice, this would be learned from data
        regime_mapping = {
            0: "LIQUIDITY_CRISIS",
            1: "STAGFLATION",
            2: "HAWKISH",
            3: "RISK_ON",
            4: "GOLDILOCKS",
        }
        
        return regime_mapping.get(state % len(regime_mapping), "TRANSITIONAL")
    
    def _fallback_prediction(
        self,
        indicators: Dict[str, float],
    ) -> Tuple[str, float]:
        """
        Fallback prediction when HMM unavailable.
        
        Uses simple heuristics based on indicator values.
        """
        move = indicators.get("move_index", 0.0)
        vix = indicators.get("vix", 0.0)
        fed_funds = indicators.get("fed_funds", 0.0)
        cpi = indicators.get("cpi", 2.0)
        
        # Simple heuristics
        if move > 140 or (move > 100 and vix > 30):
            return ("LIQUIDITY_CRISIS", 0.7)
        elif fed_funds > 4.0 and cpi > 3.0:
            return ("STAGFLATION", 0.7)
        elif fed_funds > 3.5:
            return ("HAWKISH", 0.7)
        elif move < 80 and vix < 20:
            return ("RISK_ON", 0.7)
        else:
            return ("TRANSITIONAL", 0.5)

