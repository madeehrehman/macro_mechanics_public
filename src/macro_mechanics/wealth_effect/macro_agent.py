"""
Macro RL Super Agent - Market Regime Classifier

This module provides the unified interface for the Macro RL Agent that combines:
- Decision Transformer (learned regime patterns)
- Fed Sentiment Analyzer (NLP on Fed communications)
- Market Data Features (structured indicators)

Usage:
    agent = MacroAgent.load_pretrained()
    regime, confidence, details = agent.predict_current_regime()
"""

import sys
import numpy as np
import pandas as pd
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum
from loguru import logger

# Suppress encoding errors on Windows
sys.stdout.reconfigure(encoding='utf-8') if hasattr(sys.stdout, 'reconfigure') else None

# Local imports
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_env import RegimeAction
from macro_mechanics.wealth_effect.decision_transformer import (
    MacroRLAgent,
    DTConfig,
    DecisionTransformer,
    DEVICE,
)
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.fed_sentiment import FedSentimentAnalyzer
from macro_mechanics.wealth_effect.fed_sentiment_provider import FedSentimentProvider


class MarketRegime(Enum):
    """Market regime classifications."""
    CRISIS = "CRISIS"
    STAGFLATION = "STAGFLATION"
    INFLATION_SHOCK = "INFLATION_SHOCK"
    TIGHTENING = "TIGHTENING"
    EASING = "EASING"
    RISK_OFF = "RISK_OFF"
    RISK_ON = "RISK_ON"
    GOLDILOCKS = "GOLDILOCKS"


# Regime descriptions for UI
REGIME_DESCRIPTIONS = {
    MarketRegime.CRISIS: "Severe market stress, risk-off, deleveraging",
    MarketRegime.STAGFLATION: "High inflation + slowing growth, policy dilemma",
    MarketRegime.INFLATION_SHOCK: "Sudden inflation spike, rates catching up",
    MarketRegime.TIGHTENING: "Active Fed hiking, rising rates, cautious risk",
    MarketRegime.EASING: "Fed cutting rates, supportive policy",
    MarketRegime.RISK_OFF: "Elevated uncertainty, flight to safety",
    MarketRegime.RISK_ON: "Rising confidence, equity rally, credit tightens",
    MarketRegime.GOLDILOCKS: "Optimal conditions: moderate growth + low inflation",
}

# Regime colors for visualization
REGIME_COLORS = {
    MarketRegime.CRISIS: "#DC2626",       # Red
    MarketRegime.STAGFLATION: "#EA580C",  # Orange-red  
    MarketRegime.INFLATION_SHOCK: "#F59E0B",  # Amber
    MarketRegime.TIGHTENING: "#EAB308",   # Yellow
    MarketRegime.EASING: "#22C55E",       # Green
    MarketRegime.RISK_OFF: "#6366F1",     # Indigo
    MarketRegime.RISK_ON: "#06B6D4",      # Cyan
    MarketRegime.GOLDILOCKS: "#10B981",   # Emerald
}


@dataclass
class RegimePrediction:
    """Result of a regime prediction."""
    regime: MarketRegime
    confidence: float
    probabilities: Dict[str, float]
    top_features: List[Tuple[str, float]]
    fed_sentiment: Optional[Dict[str, Any]] = None
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for API response."""
        return {
            "regime": self.regime.value,
            "regime_description": REGIME_DESCRIPTIONS.get(self.regime, ""),
            "regime_color": REGIME_COLORS.get(self.regime, "#888888"),
            "confidence": round(self.confidence * 100, 1),
            "probabilities": {k: round(v * 100, 1) for k, v in self.probabilities.items()},
            "top_features": [
                {"feature": f, "value": round(v, 3)} for f, v in self.top_features
            ],
            "fed_sentiment": self.fed_sentiment,
            "timestamp": self.timestamp.isoformat(),
        }


class MacroAgent:
    """
    Unified Macro RL Agent for regime classification.
    
    Combines:
    - Decision Transformer for learned patterns
    - Fed Sentiment for qualitative analysis
    - Rule-based fallbacks for edge cases
    """
    
    MODEL_PATH = Path(__file__).parent / "models" / "decision_transformer.pt"
    
    def __init__(
        self,
        config: Optional[Config] = None,
        model_path: Optional[str] = None,
    ):
        """Initialize the agent."""
        self.config = config or Config()
        self._model_path = model_path or str(self.MODEL_PATH)
        
        # Components (lazy-loaded)
        self._dt_agent: Optional[MacroRLAgent] = None
        self._feature_pipeline: Optional[RegimeFeaturePipeline] = None
        self._sentiment_analyzer: Optional[FedSentimentAnalyzer] = None
        self._fed_sentiment_provider: Optional[FedSentimentProvider] = None
        
        # State buffers for context
        self._recent_predictions: List[RegimePrediction] = []
        self._regime_history: List[Tuple[date, MarketRegime]] = []
    
    @classmethod
    def load_pretrained(cls) -> "MacroAgent":
        """Load agent with pretrained Decision Transformer."""
        agent = cls()
        agent._load_model()
        return agent
    
    def _load_model(self):
        """Load the Decision Transformer model."""
        try:
            import torch
            if Path(self._model_path).exists():
                # Load config from dict (avoid pickle issues)
                checkpoint = torch.load(self._model_path, map_location=DEVICE, weights_only=False)
                
                # Reconstruct config from dict
                if "config_dict" in checkpoint:
                    cfg = checkpoint["config_dict"]
                    dt_config = DTConfig(
                        state_dim=cfg.get("state_dim", 16),
                        action_dim=cfg.get("action_dim", 8),
                        hidden_dim=cfg.get("hidden_dim", 128),
                        n_layers=cfg.get("n_layers", 4),
                        n_heads=cfg.get("n_heads", 4),
                        max_length=cfg.get("max_length", 20),
                        dropout=cfg.get("dropout", 0.1),
                    )
                else:
                    dt_config = DTConfig()
                
                self._dt_agent = MacroRLAgent(
                    model_path=self._model_path,
                    config=dt_config,
                )
                self._dt_agent.reset()
                logger.info(f"Loaded Decision Transformer from {self._model_path}")
            else:
                logger.warning(f"No pretrained model found at {self._model_path}")
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
    
    @property
    def feature_pipeline(self) -> RegimeFeaturePipeline:
        """Get or create feature pipeline."""
        if self._feature_pipeline is None:
            self._feature_pipeline = RegimeFeaturePipeline(self.config.database)
        return self._feature_pipeline
    
    @property
    def sentiment_analyzer(self) -> FedSentimentAnalyzer:
        """Get or create sentiment analyzer."""
        if self._sentiment_analyzer is None:
            self._sentiment_analyzer = FedSentimentAnalyzer()
        return self._sentiment_analyzer
    
    @property
    def fed_sentiment_provider(self) -> FedSentimentProvider:
        """Get or create Fed sentiment provider."""
        if self._fed_sentiment_provider is None:
            self._fed_sentiment_provider = FedSentimentProvider(self.config.database)
        return self._fed_sentiment_provider
    
    def predict_regime(
        self,
        target_date: Optional[date] = None,
        include_sentiment: bool = True,
    ) -> RegimePrediction:
        """
        Predict market regime for a given date.
        
        Args:
            target_date: Date to predict for (default: today)
            include_sentiment: Whether to include Fed sentiment analysis
            
        Returns:
            RegimePrediction with regime, confidence, and details
        """
        target_date = target_date or date.today()
        
        # Get feature matrix for recent window
        window_start = target_date - timedelta(days=60)
        df = self.feature_pipeline.build_feature_matrix(
            start_date=window_start,
            end_date=target_date,
            include_labels=False,
        )
        
        if df.empty:
            return self._fallback_prediction(target_date)
        
        # Prepare features (including Fed sentiment if available)
        feature_cols = [
            'move_percentile', 'vix_percentile', 'move_vix_ratio',
            'fed_funds', 'curve_10y2y', 'real_rate',
            'cpi_yoy', 'cpi_momentum', 'spy_tlt_corr',
            'vix_acceleration', 'curve_slope_change', 'hy_spread_change',
            # Fed sentiment features (if available)
            'fed_hawkish_score', 'fed_rate_direction', 'fed_inflation_concern',
        ]
        
        # Fill missing columns
        for col in feature_cols:
            if col not in df.columns:
                df[col] = 0.0
        
        # Get latest row
        latest_row = df.iloc[-1]
        state = df[feature_cols].fillna(0).iloc[-1].values.astype(np.float32)
        
        # Predict with Decision Transformer
        if self._dt_agent is not None:
            action, probs = self._dt_agent.predict_regime(state, target_return=0.9)
            regime = MarketRegime(RegimeAction(action).name)
            confidence = float(probs[action])
            prob_dict = {MarketRegime(RegimeAction(i).name).value: float(p) for i, p in enumerate(probs)}
        else:
            # Fallback to rule-based
            regime, confidence, prob_dict = self._rule_based_prediction(latest_row)
        
        # Get top contributing features
        top_features = self._get_top_features(latest_row, feature_cols)
        
        # Add Fed sentiment if requested
        fed_sentiment = None
        if include_sentiment:
            fed_sentiment = self._get_recent_fed_sentiment()
        
        prediction = RegimePrediction(
            regime=regime,
            confidence=confidence,
            probabilities=prob_dict,
            top_features=top_features,
            fed_sentiment=fed_sentiment,
        )
        
        # Track prediction
        self._recent_predictions.append(prediction)
        self._regime_history.append((target_date, regime))
        
        return prediction
    
    def predict_current_regime(self) -> RegimePrediction:
        """Convenience method for current date prediction."""
        return self.predict_regime()
    
    def get_regime_history(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> pd.DataFrame:
        """
        Get historical regime predictions.
        
        Args:
            start_date: Start date (default: 2016-01-01)
            end_date: End date (default: today)
            
        Returns:
            DataFrame with date, regime, confidence columns
        """
        start_date = start_date or date(2016, 1, 1)
        end_date = end_date or date.today()
        
        # Get feature matrix
        df = self.feature_pipeline.build_feature_matrix(
            start_date=start_date,
            end_date=end_date,
            include_labels=False,
        )
        
        if df.empty:
            return pd.DataFrame()
        
        # Prepare features (including Fed sentiment if available)
        feature_cols = [
            'move_percentile', 'vix_percentile', 'move_vix_ratio',
            'fed_funds', 'curve_10y2y', 'real_rate',
            'cpi_yoy', 'cpi_momentum', 'spy_tlt_corr',
            'vix_acceleration', 'curve_slope_change', 'hy_spread_change',
            # Fed sentiment features (if available)
            'fed_hawkish_score', 'fed_rate_direction', 'fed_inflation_concern',
        ]
        
        for col in feature_cols:
            if col not in df.columns:
                df[col] = 0.0
        
        # Predict for each row
        results = []
        self._dt_agent.reset() if self._dt_agent else None
        
        for idx, row in df.iterrows():
            state = df.loc[[idx], feature_cols].fillna(0).values[0].astype(np.float32)
            
            if self._dt_agent is not None:
                action, probs = self._dt_agent.predict_regime(state, target_return=0.8)
                regime = MarketRegime(RegimeAction(action).name)
                confidence = float(probs[action])
            else:
                regime, confidence, _ = self._rule_based_prediction(row)
            
            results.append({
                'date': row.get('date', idx),
                'regime': regime.value,
                'confidence': confidence,
            })
        
        return pd.DataFrame(results)
    
    def _rule_based_prediction(
        self,
        row: pd.Series,
    ) -> Tuple[MarketRegime, float, Dict[str, float]]:
        """
        Fallback rule-based prediction.
        
        Uses thresholds based on historical regime characteristics.
        """
        move_pct = row.get('move_percentile', 50)
        vix_pct = row.get('vix_percentile', 50)
        cpi = row.get('cpi_yoy', 2.0)
        curve = row.get('curve_10y2y', 0)
        fed_funds = row.get('fed_funds', 2.0)
        real_rate = row.get('real_rate', 0)
        
        # Crisis: Very high volatility
        if vix_pct > 90 or move_pct > 95:
            return MarketRegime.CRISIS, 0.85, self._uniform_probs(MarketRegime.CRISIS)
        
        # Stagflation: High inflation + inverted curve + high vol
        if cpi > 4.0 and curve < 0 and vix_pct > 60:
            return MarketRegime.STAGFLATION, 0.75, self._uniform_probs(MarketRegime.STAGFLATION)
        
        # Inflation Shock: High inflation + rising
        if cpi > 5.0:
            return MarketRegime.INFLATION_SHOCK, 0.70, self._uniform_probs(MarketRegime.INFLATION_SHOCK)
        
        # Tightening: Rising rates + hawkish
        if real_rate > 1.5 and cpi > 2.5:
            return MarketRegime.TIGHTENING, 0.70, self._uniform_probs(MarketRegime.TIGHTENING)
        
        # Easing: Low rates + dovish
        if fed_funds < 1.0 or real_rate < -1.0:
            return MarketRegime.EASING, 0.70, self._uniform_probs(MarketRegime.EASING)
        
        # Risk Off: Elevated vol but not crisis
        if vix_pct > 70 or move_pct > 80:
            return MarketRegime.RISK_OFF, 0.65, self._uniform_probs(MarketRegime.RISK_OFF)
        
        # Goldilocks: Low inflation + moderate growth
        if cpi < 2.5 and vix_pct < 40 and curve > 0:
            return MarketRegime.GOLDILOCKS, 0.70, self._uniform_probs(MarketRegime.GOLDILOCKS)
        
        # Default: Risk On
        return MarketRegime.RISK_ON, 0.60, self._uniform_probs(MarketRegime.RISK_ON)
    
    def _uniform_probs(self, dominant: MarketRegime) -> Dict[str, float]:
        """Create probability dict with dominant regime higher."""
        probs = {r.value: 0.05 for r in MarketRegime}
        probs[dominant.value] = 0.65
        return probs
    
    def _fallback_prediction(self, target_date: date) -> RegimePrediction:
        """Fallback when no data available."""
        return RegimePrediction(
            regime=MarketRegime.RISK_ON,
            confidence=0.30,
            probabilities={r.value: 0.125 for r in MarketRegime},
            top_features=[],
            fed_sentiment=None,
        )
    
    def _get_top_features(
        self,
        row: pd.Series,
        feature_cols: List[str],
    ) -> List[Tuple[str, float]]:
        """Get top contributing features."""
        features = []
        for col in feature_cols:
            if col in row and pd.notna(row[col]):
                features.append((col, float(row[col])))
        
        # Sort by absolute value
        features.sort(key=lambda x: abs(x[1]), reverse=True)
        return features[:5]
    
    def _get_recent_fed_sentiment(self) -> Optional[Dict[str, Any]]:
        """Get sentiment from recent Fed communications."""
        try:
            # Get sentiment for today (or most recent available)
            target_date = date.today()
            sentiment = self.fed_sentiment_provider.get_sentiment_for_date(
                target_date,
                lookback_days=30,
            )
            
            if sentiment:
                # Determine sentiment type
                hawkish = sentiment['hawkish_score']
                if hawkish > 0.2:
                    sentiment_type = "hawkish"
                elif hawkish < -0.2:
                    sentiment_type = "dovish"
                else:
                    sentiment_type = "neutral"
                
                return {
                    "hawkish_score": round(hawkish, 3),
                    "sentiment_type": sentiment_type,
                    "rate_direction": round(sentiment['rate_direction'], 3),
                    "inflation_concern": round(sentiment['inflation_concern'], 3),
                    "doc_count": sentiment['doc_count'],
                    "last_updated": datetime.now().isoformat(),
                }
            else:
                # No sentiment data available
                return {
                    "hawkish_score": 0.0,
                    "sentiment_type": "neutral",
                    "rate_direction": 0.0,
                    "inflation_concern": 0.0,
                    "doc_count": 0,
                    "last_updated": datetime.now().isoformat(),
                }
        except Exception as e:
            logger.debug(f"Fed sentiment unavailable: {e}")
            return None


# =============================================================================
# CLI for testing
# =============================================================================

def main():
    """Test the Macro Agent."""
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    
    print("=" * 60)
    print("MACRO RL SUPER AGENT")
    print("=" * 60)
    
    # Load agent
    print("\n1. Loading agent...")
    agent = MacroAgent.load_pretrained()
    
    # Predict current regime
    print("\n2. Predicting current regime...")
    prediction = agent.predict_current_regime()
    
    print(f"\n{'='*60}")
    print(f"REGIME: {prediction.regime.value}")
    print(f"{'='*60}")
    print(f"Confidence: {prediction.confidence*100:.1f}%")
    print(f"Description: {REGIME_DESCRIPTIONS[prediction.regime]}")
    
    print("\nProbabilities:")
    for regime, prob in sorted(prediction.probabilities.items(), key=lambda x: -x[1]):
        bar = "#" * int(prob * 50)
        print(f"  {regime:18s}: {prob*100:5.1f}% {bar}")
    
    print("\nTop Features:")
    for feature, value in prediction.top_features:
        print(f"  {feature:20s}: {value:8.3f}")
    
    if prediction.fed_sentiment:
        print("\nFed Sentiment:")
        print(f"  Hawkish Score: {prediction.fed_sentiment.get('hawkish_score', 'N/A')}")
        print(f"  Type: {prediction.fed_sentiment.get('sentiment_type', 'N/A')}")
    
    # Get historical regimes
    print("\n3. Getting historical regimes (last 30 days)...")
    end_date = date.today()
    start_date = end_date - timedelta(days=30)
    
    history = agent.get_regime_history(start_date, end_date)
    
    if not history.empty:
        print(f"\nRecent Regime History:")
        regime_counts = history['regime'].value_counts()
        for regime, count in regime_counts.items():
            pct = count / len(history) * 100
            print(f"  {regime:18s}: {count:3d} days ({pct:5.1f}%)")
    
    print("\n" + "=" * 60)
    print("MACRO AGENT READY!")
    print("=" * 60)


if __name__ == "__main__":
    main()

