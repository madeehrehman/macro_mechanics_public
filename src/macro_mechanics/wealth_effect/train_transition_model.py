"""Train regime transition prediction model on historical data."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from loguru import logger

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.wealth_effect.analytics import WealthEffectAnalyzer
from macro_mechanics.wealth_effect.regime_transition_predictor import RegimeTransitionPredictor


def train_model_on_historical_data():
    """Train transition prediction model on historical regime data."""
    print("=" * 80)
    print("Regime Transition Model Training")
    print("=" * 80)
    print()
    
    # Initialize database settings
    # Create from environment or use defaults
    database_settings = DatabaseSettings()
    
    # Initialize analyzer with persistence enabled
    logger.info("Initializing analyzer...")
    analyzer = WealthEffectAnalyzer(
        database_settings=database_settings,
        enable_regime_persistence=True,
        min_persistence_days=5,
        enable_percentiles=True,
        enable_transition_prediction=True,
    )
    
    # Run analysis to generate regime history
    logger.info("Running analysis to generate regime history...")
    analysis = analyzer.analyze()
    
    if not analyzer.regime_tracker:
        logger.error("Regime tracker not initialized. Cannot train model.")
        return
    
    # Get regime history (use all available history)
    logger.info("Collecting regime history...")
    regime_history = analyzer.regime_tracker.get_regime_history(days=365 * 3)  # 3 years
    
    if len(regime_history) < 50:
        logger.warning(f"Only {len(regime_history)} regime states available. Need at least 50 for meaningful training.")
        logger.info("Using shorter lookback period...")
        regime_history = analyzer.regime_tracker.get_regime_history(days=365)  # 1 year
    
    logger.info(f"Collected {len(regime_history)} regime states")
    
    # Count transitions
    transitions = 0
    for i in range(1, len(regime_history)):
        if regime_history[i].regime_name != regime_history[i-1].regime_name:
            transitions += 1
    
    logger.info(f"Found {transitions} regime transitions")
    
    if transitions < 10:
        logger.warning(f"Only {transitions} transitions found. Model may not train well.")
        logger.info("Proceeding anyway for demonstration...")
    
    # Sort by timestamp (oldest first) for training
    regime_history_sorted = sorted(regime_history, key=lambda x: x.timestamp)
    
    # Train model
    logger.info("Training transition prediction model...")
    metrics = analyzer.transition_predictor.train(
        regime_history=regime_history_sorted,
        test_size=0.2,
        random_state=42,
    )
    
    print()
    print("=" * 80)
    print("Training Results")
    print("=" * 80)
    print(f"Status: {metrics.get('status', 'unknown')}")
    if metrics.get('status') == 'trained':
        print(f"Training Accuracy: {metrics.get('train_accuracy', 0):.2%}")
        print(f"Test Accuracy: {metrics.get('test_accuracy', 0):.2%}")
        print(f"Number of Samples: {metrics.get('n_samples', 0)}")
        print(f"Number of Features: {metrics.get('n_features', 0)}")
    print()
    
    # Save model
    model_path = Path("models/regime_transition_model.pkl")
    model_path.parent.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"Saving model to {model_path}...")
    analyzer.transition_predictor.save_model(model_path)
    
    print(f"[SUCCESS] Model saved to {model_path}")
    print()
    
    # Verify model by making a prediction
    print("=" * 80)
    print("Model Verification")
    print("=" * 80)
    print()
    
    if analysis.divergence_history:
        current_div = analysis.divergence_history[-1]
        current_regime_state = analyzer.regime_tracker.get_current_regime()
        
        if current_regime_state:
            indicators = {
                "move_index": current_div.move_index,
                "vix": current_div.vix,
                "fed_funds": current_div.fed_funds,
                "yield_2y": current_div.yield_2y,
                "correlation_20d": current_div.correlation_20d,
                "cpi": (
                    (current_div.cpi_headline_yoy + current_div.cpi_core_yoy) / 2
                    if current_div.cpi_headline_yoy is not None and current_div.cpi_core_yoy is not None
                    else (current_div.cpi_headline_yoy or current_div.cpi_core_yoy or 2.0)
                ),
            }
            
            # Get recent history
            recent_history = analyzer.regime_tracker.get_regime_history(days=90)
            
            # Predict transitions
            probabilities = analyzer.transition_predictor.predict_transition_probability(
                current_regime=current_regime_state.regime_name,
                indicators=indicators,
                regime_history=recent_history,
            )
            
            print(f"Current Regime: {current_regime_state.regime_name}")
            print(f"Confidence: {current_regime_state.confidence:.2%}")
            print()
            print("Predicted Transition Probabilities:")
            print("-" * 80)
            
            sorted_probs = sorted(probabilities.items(), key=lambda x: x[1], reverse=True)
            for regime, prob in sorted_probs[:5]:
                if prob > 0.01:
                    print(f"  {regime:25s}: {prob:.3f} ({prob:.1%})")
            
            print()
            print("[SUCCESS] Model verification complete")
        else:
            print("[WARNING] No current regime state available for verification")
    else:
        print("[WARNING] No divergence history available for verification")
    
    print()
    print("=" * 80)
    print("[COMPLETE] Model training and verification finished")
    print("=" * 80)


if __name__ == "__main__":
    train_model_on_historical_data()

