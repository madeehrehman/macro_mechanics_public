"""Train and validate regime transition model using database data.

This script:
1. Loads historical data from database (MOVE, VIX, Fed Funds, etc.)
2. Generates regime classifications for all historical periods
3. Trains transition prediction model
4. Validates model performance
5. Saves trained model
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from loguru import logger
import numpy as np

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.wealth_effect.analytics import WealthEffectAnalyzer
from macro_mechanics.wealth_effect.regime_transition_predictor import RegimeTransitionPredictor


def train_and_validate_model():
    """Train and validate transition prediction model on historical database data."""
    print("=" * 80)
    print("Regime Transition Model Training & Validation")
    print("=" * 80)
    print()
    
    # Initialize database settings
    database_settings = DatabaseSettings()
    
    # Initialize analyzer with all features enabled
    logger.info("Initializing analyzer with database data...")
    analyzer = WealthEffectAnalyzer(
        database_settings=database_settings,
        enable_regime_persistence=True,
        min_persistence_days=5,
        enable_percentiles=True,
        enable_transition_prediction=True,
        enable_hmm_validation=True,
    )
    
    # Step 1: Run analysis ONCE to generate regime history from database
    logger.info("Step 1: Running analysis to generate regime history from database...")
    logger.info("This will process historical data ONCE to build regime history...")
    logger.info("(This may take a few minutes - processing ~1,200 days of data)")
    
    try:
        # Run analysis once - this will populate the regime tracker
        analysis = analyzer.analyze()
        logger.info("Analysis complete - regime history generated")
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        logger.info("This might be due to rate limiting. Using existing regime history if available...")
        analysis = None
    
    if not analyzer.regime_tracker:
        logger.error("Regime tracker not initialized. Cannot train model.")
        return
    
    # Step 2: Get regime history (use maximum available)
    logger.info("Step 2: Collecting regime history from tracker...")
    
    # Try to get as much history as possible
    for days in [365 * 5, 365 * 3, 365 * 2, 365, 180, 90]:
        regime_history = analyzer.regime_tracker.get_regime_history(days=days)
        if len(regime_history) >= 50:
            logger.info(f"Collected {len(regime_history)} regime states from last {days} days")
            break
    else:
        # If we still don't have enough, try to get whatever is available
        regime_history = analyzer.regime_tracker.get_regime_history(days=365 * 5)
        logger.warning(f"Only {len(regime_history)} regime states available")
    
    if len(regime_history) < 10:
        logger.error(f"Insufficient regime history: {len(regime_history)} states. Need at least 10.")
        logger.info("Please ensure MOVE, VIX, and other data is in the database.")
        logger.info("Run the analysis first to populate regime history.")
        return
    
    # Step 3: Count transitions
    logger.info("Step 3: Analyzing regime transitions...")
    transitions = 0
    transition_pairs = []
    
    # Sort by timestamp (oldest first)
    regime_history_sorted = sorted(regime_history, key=lambda x: x.timestamp)
    
    for i in range(1, len(regime_history_sorted)):
        if regime_history_sorted[i].regime_name != regime_history_sorted[i-1].regime_name:
            transitions += 1
            transition_pairs.append((
                regime_history_sorted[i-1].regime_name,
                regime_history_sorted[i].regime_name,
            ))
    
    logger.info(f"Found {transitions} regime transitions")
    
    # Show transition distribution
    from collections import Counter
    transition_counts = Counter(transition_pairs)
    logger.info("Top 10 most common transitions:")
    for (from_regime, to_regime), count in transition_counts.most_common(10):
        logger.info(f"  {from_regime} -> {to_regime}: {count} times")
    
    if transitions < 5:
        logger.warning(f"Only {transitions} transitions found. Model may not train well.")
        logger.info("Proceeding anyway for demonstration...")
    
    # Step 4: Train model
    logger.info("Step 4: Training transition prediction model...")
    logger.info(f"Training on {len(regime_history_sorted)} regime states with {transitions} transitions...")
    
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
        train_acc = metrics.get('train_accuracy', 0)
        test_acc = metrics.get('test_accuracy', 0)
        n_samples = metrics.get('n_samples', 0)
        n_features = metrics.get('n_features', 0)
        
        print(f"Training Accuracy: {train_acc:.2%}")
        print(f"Test Accuracy: {test_acc:.2%}")
        print(f"Number of Training Samples: {n_samples}")
        print(f"Number of Features: {n_features}")
        print()
        
        # Validation checks
        print("=" * 80)
        print("Validation Checks")
        print("=" * 80)
        
        if test_acc >= 0.70:
            print(f"✅ Test accuracy ({test_acc:.2%}) meets target (≥70%)")
        else:
            print(f"⚠️  Test accuracy ({test_acc:.2%}) below target (≥70%)")
        
        if train_acc - test_acc < 0.20:
            print(f"✅ Overfitting check passed (train-test gap: {train_acc - test_acc:.2%})")
        else:
            print(f"⚠️  Possible overfitting (train-test gap: {train_acc - test_acc:.2%})")
        
        if n_samples >= 50:
            print(f"✅ Sufficient training samples ({n_samples})")
        else:
            print(f"⚠️  Limited training samples ({n_samples}), may affect model quality")
        
    elif metrics.get('status') == 'no_data':
        print("⚠️  No training data available (no regime transitions found)")
        print("   The model will use rule-based fallback predictions.")
    else:
        print(f"⚠️  Training status: {metrics.get('status')}")
    
    print()
    
    # Step 5: Save model
    model_path = Path("models/regime_transition_model.pkl")
    model_path.parent.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"Step 5: Saving model to {model_path}...")
    analyzer.transition_predictor.save_model(model_path)
    
    print(f"[SUCCESS] Model saved to {model_path}")
    print()
    
    # Step 6: Validate with current prediction
    print("=" * 80)
    print("Model Validation - Current Prediction")
    print("=" * 80)
    print()
    
    if analysis and analysis.divergence_history:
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
            print("Predicted Transition Probabilities (Top 5):")
            print("-" * 80)
            
            sorted_probs = sorted(probabilities.items(), key=lambda x: x[1], reverse=True)
            for i, (regime, prob) in enumerate(sorted_probs[:5], 1):
                marker = "→" if regime != current_regime_state.regime_name else "="
                print(f"  {i}. {marker} {regime:25s}: {prob:.3f} ({prob:.1%})")
            
            print()
            print("[SUCCESS] Model validation complete")
        else:
            print("[WARNING] No current regime state available for validation")
    else:
        print("[INFO] No current analysis data available for validation")
        print("       Model training completed successfully.")
    
    print()
    print("=" * 80)
    print("[COMPLETE] Model training and validation finished")
    print("=" * 80)
    print()
    print("Next Steps:")
    print("  1. Model is saved and ready for use")
    print("  2. Load model in analyzer: transition_model_path=Path('models/regime_transition_model.pkl')")
    print("  3. Model will be used automatically in future analyses")


if __name__ == "__main__":
    train_and_validate_model()

