"""
Load and test the trained PPO model for regime predictions.

This script:
1. Loads the trained model
2. Makes predictions on new data
3. Shows regime predictions with confidence
4. Tests on specific dates or current market conditions
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date, datetime
from pathlib import Path
from stable_baselines3 import PPO

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.true_rl_environment import (
    create_rl_environment_from_data,
    RegimeAction,
)


def load_model(model_path: str = None):
    """Load the trained PPO model."""
    if model_path is None:
        model_path = "data/rl_training/models/ppo/ppo_final_model.zip"
    
    if not Path(model_path).exists():
        raise FileNotFoundError(f"Model not found at {model_path}")
    
    print(f"Loading model from: {model_path}")
    model = PPO.load(model_path)
    print(f"Model loaded successfully (device: {model.device})")
    return model


def predict_regime(model, market_data: pd.DataFrame, date_to_predict: date = None):
    """
    Predict regime for a specific date or the latest date in the data.
    
    Args:
        model: Trained PPO model
        market_data: DataFrame with market features
        date_to_predict: Specific date to predict (default: latest date)
    
    Returns:
        Tuple of (regime_name, action_probabilities, observation)
    """
    # Create environment
    env = create_rl_environment_from_data(
        market_data=market_data,
        reward_type="portfolio",
        lookahead_days=5,
    )
    
    # Find the index for the date
    if date_to_predict is None:
        date_to_predict = market_data['date'].max()
    
    # Find closest date in data (use positional index, not DataFrame index)
    date_mask = market_data['date'] <= date_to_predict
    if not date_mask.any():
        raise ValueError(f"No data available before {date_to_predict}")
    
    # Get positional index (not DataFrame index)
    date_positions = market_data[date_mask].index.tolist()
    date_position_in_data = market_data.index.get_loc(date_positions[-1])
    
    # Ensure we have enough lookahead days
    max_start = len(market_data) - env.lookahead_days - 1
    date_position_in_data = min(date_position_in_data, max_start)
    
    # Reset environment to that date
    obs, info = env.reset(options={"start_idx": date_position_in_data})
    
    # Get prediction
    action, _ = model.predict(obs, deterministic=True)
    
    # Convert action to int
    if isinstance(action, (np.ndarray, np.integer)):
        action = int(action.item() if hasattr(action, 'item') else action)
    elif isinstance(action, (list, tuple)):
        action = int(action[0])
    else:
        action = int(action)
    
    # Get action probabilities (for confidence)
    import torch as th
    obs_tensor = th.as_tensor(obs, device=model.device).unsqueeze(0)  # Add batch dimension
    action_probs = model.policy.get_distribution(obs_tensor).distribution.probs
    if hasattr(action_probs, 'detach'):
        action_probs = action_probs.detach().cpu().numpy()
    elif hasattr(action_probs, 'cpu'):
        action_probs = action_probs.cpu().numpy()
    else:
        action_probs = np.array(action_probs)
    
    regime_name = RegimeAction(action).name
    confidence = float(action_probs[0][action]) if len(action_probs.shape) > 1 else float(action_probs[action])
    
    return regime_name, action_probs, obs, env._get_state()


def test_on_multiple_dates(model, market_data: pd.DataFrame, dates: list):
    """Test model predictions on multiple dates."""
    print("\n" + "=" * 70)
    print("TESTING ON MULTIPLE DATES")
    print("=" * 70)
    print(f"\n{'Date':<12} {'Predicted Regime':<20} {'Confidence':<12} {'Market State'}")
    print("-" * 70)
    
    for test_date in dates:
        try:
            regime, probs, obs, state = predict_regime(model, market_data, test_date)
            confidence = float(probs[0][RegimeAction[regime].value]) if len(probs.shape) > 1 else float(probs[RegimeAction[regime].value])
            
            # Get market indicators
            market_state = f"VIX={state.vix:.1f}, MOVE={state.move_index:.1f}, Fed={state.fed_funds:.2f}%"
            
            print(f"{test_date} {regime:<20} {confidence:>10.2%} {market_state}")
        except Exception as e:
            print(f"{test_date} ERROR: {e}")


def get_action_probabilities(model, obs):
    """Get probability distribution over all actions."""
    import torch as th
    obs_tensor = th.as_tensor(obs, device=model.device).unsqueeze(0)  # Add batch dimension
    action_probs = model.policy.get_distribution(obs_tensor).distribution.probs
    if hasattr(action_probs, 'detach'):
        action_probs = action_probs.detach().cpu().numpy()
    elif hasattr(action_probs, 'cpu'):
        action_probs = action_probs.cpu().numpy()
    else:
        action_probs = np.array(action_probs)
    
    if len(action_probs.shape) > 1:
        action_probs = action_probs[0]
    
    return action_probs


def main():
    """Main testing function."""
    print("=" * 70)
    print("PPO MODEL TESTING")
    print("=" * 70)
    
    # Load model
    print("\n1. Loading model...")
    model = load_model()
    
    # Load market data
    print("\n2. Loading market data...")
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    df = pipeline.build_feature_matrix(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 27),
        include_labels=False,
    )
    
    if df is None or len(df) == 0:
        print("ERROR: No data available")
        return
    
    # Ensure returns are available
    if 'spy_return' not in df.columns:
        if 'spy_close' in df.columns:
            df['spy_return'] = df['spy_close'].pct_change()
        else:
            df['spy_return'] = 0.0
    
    if 'tlt_return' not in df.columns:
        if 'tlt_close' in df.columns:
            df['tlt_return'] = df['tlt_close'].pct_change()
        else:
            df['tlt_return'] = 0.0
    
    df['spy_return'] = df['spy_return'].fillna(0.0)
    df['tlt_return'] = df['tlt_return'].fillna(0.0)
    
    print(f"   Loaded {len(df)} samples")
    print(f"   Date range: {df['date'].min()} to {df['date'].max()}")
    
    # Test on latest date
    print("\n3. Predicting on latest date...")
    latest_date = df['date'].max()
    regime, probs, obs, state = predict_regime(model, df, latest_date)
    
    confidence = float(probs[0][RegimeAction[regime].value]) if len(probs.shape) > 1 else float(probs[RegimeAction[regime].value])
    
    print(f"\n   Date: {latest_date}")
    print(f"   Predicted Regime: {regime}")
    print(f"   Confidence: {confidence:.2%}")
    print(f"\n   Market State:")
    print(f"     VIX: {state.vix:.2f}")
    print(f"     MOVE Index: {state.move_index:.2f}")
    print(f"     Fed Funds: {state.fed_funds:.2f}%")
    print(f"     CPI YoY: {state.cpi_yoy:.2f}%")
    print(f"     Curve (10Y-2Y): {state.curve_10y2y:.2f}%")
    print(f"     SPY-TLT Correlation: {state.spy_tlt_corr:.3f}")
    
    # Show all action probabilities
    print(f"\n   All Regime Probabilities:")
    action_probs = get_action_probabilities(model, obs)
    for i, regime_name in enumerate(RegimeAction):
        prob = float(action_probs[i])
        marker = " <-- PREDICTED" if i == RegimeAction[regime].value else ""
        print(f"     {regime_name.name:<20} {prob:>6.2%}{marker}")
    
    # Test on key historical dates
    print("\n4. Testing on key historical dates...")
    key_dates = [
        date(2020, 3, 20),   # COVID crash
        date(2022, 3, 15),   # Fed tightening start
        date(2022, 6, 15),   # Peak inflation
        date(2023, 3, 15),   # Banking crisis
        date(2023, 10, 15),  # Recent
        date(2024, 12, 15),  # Latest
    ]
    
    test_on_multiple_dates(model, df, key_dates)
    
    print("\n" + "=" * 70)
    print("TESTING COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()

