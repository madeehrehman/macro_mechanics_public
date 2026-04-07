"""
Train DQN Agent for Money Rotation Strategy

PHILOSOPHY: Instead of predicting abstract "regimes," predict WHERE money should flow.
This approach leverages the rich feature space (sectors, commodities, crypto) that
wasn't available in the original solvency-driven framework.

ACTION SPACE (8 Money Flow Destinations):
0. GROWTH_RISK_ON     - Tech + Consumer Discretionary (XLK, XLY)
1. CYCLICAL_EXPANSION - Industrials + Materials + Commodities (XLI, XME, Copper)
2. DEFENSIVE_ROTATION - Staples + Utilities + Bonds (XLP, XLU, TLT)
3. INFLATION_TRADE    - Commodities (Oil, Gold, Copper), Short Duration
4. QUALITY_FLIGHT     - Large Cap + Long Bonds (SPY, TLT)
5. RISK_APPETITE      - Speculative/Crypto tilt (BTC leading)
6. CRISIS_HEDGE       - Cash + Gold + Long Volatility
7. REDUCE_EXPOSURE    - Cash heavy (70%), minimal equity (express uncertainty)

REWARD STRUCTURE:
- 70% Outperformance vs SPY benchmark
- 20% Rotation direction correct
- 10% Risk-adjusted (Sharpe proxy)

Much simpler than the original 12+ component reward function!
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import argparse
import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path
import json
import shutil
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import EvalCallback, CheckpointCallback, BaseCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from stable_baselines3.dqn.policies import DQNPolicy, QNetwork
import torch
import torch.nn as nn
from gymnasium import spaces
from typing import Dict, List, Tuple, Type, Union

# GPU Configuration
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


# =============================================================================
# IMPORTS FROM REFACTORED MARKET_AGENT MODULE
# =============================================================================
sys.path.insert(0, "src")

from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline

# Import from the new market_agent module
from macro_mechanics.market_agent import (
    MoneyRotationEnvironment,
    MoneyFlowAction,
    create_money_rotation_environment,
)
from macro_mechanics.market_agent.models import DuelingQNetwork, DuelingDQNPolicy
from macro_mechanics.market_agent.training import LearningInsightsCallback, SmartEarlyStopCallback
from macro_mechanics.market_agent.tracking import MLflowExperimentTracker, TrainingRunConfig

# Keep compute_rotation_signals from old location for compatibility
from macro_mechanics.wealth_effect.money_rotation_environment import compute_rotation_signals


# =============================================================================
# DATA LOADING AND PREPARATION
# =============================================================================

def load_and_prepare_data(
    start_date: date = date(2001, 1, 1),  # Changed from 2016 to use full IBKR history
    end_date: date = None,  # Default to today
) -> pd.DataFrame:
    """Load data and compute rotation signals."""
    # Use today if no end_date specified
    if end_date is None:
        end_date = date.today()
    
    print("1. Loading and preparing data...")
    print(f"   Date range: {start_date} to {end_date}")
    
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    df = pipeline.build_feature_matrix(
        start_date=start_date,
        end_date=end_date,
        include_labels=False,
    )
    
    print(f"   Raw data: {len(df)} rows, {len(df.columns)} columns")
    
    # Add rotation signals
    df = compute_rotation_signals(df)
    print(f"   After rotation signals: {len(df.columns)} columns")
    
    # Check for required columns
    required = [
        'spy_return', 'tlt_return', 'vix', 'move_index',
        'xly_momentum_20d', 'xlp_momentum_20d', 'xlk_momentum_20d',
        'xlu_momentum_20d', 'xlf_momentum_20d', 'xli_momentum_20d',
        'xme_momentum_20d', 'rsp_momentum_20d',
        'oil_velocity_zscore', 'gold_velocity_zscore', 'copper_velocity_zscore',
        'bitcoin_velocity_zscore',
    ]
    
    missing = [c for c in required if c not in df.columns]
    if missing:
        print(f"   ⚠️ Missing columns: {missing}")
    
    return df


def create_train_val_split(
    df: pd.DataFrame,
    val_start: date = date(2023, 1, 1),
) -> tuple:
    """Split data into train and validation sets."""
    print("2. Creating train/val split...")
    
    # Time-based split (no look-ahead bias)
    # Convert to pd.Timestamp for comparison with datetime64[ns]
    val_start_ts = pd.Timestamp(val_start)
    train_df = df[df['date'] < val_start_ts].copy()
    val_df = df[df['date'] >= val_start_ts].copy()
    
    print(f"   Train: {len(train_df)} rows ({train_df['date'].min()} to {train_df['date'].max()})")
    print(f"   Val:   {len(val_df)} rows ({val_df['date'].min()} to {val_df['date'].max()})")
    
    return train_df, val_df


def create_environments(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    lookahead_days: int = 5,
    transaction_cost_bps: float = 15.0,
) -> tuple:
    """Create training and validation environments."""
    print("3. Creating environments...")
    
    train_env = create_money_rotation_environment(
        market_data=train_df,
        lookahead_days=lookahead_days,
        reward_scaling=100.0,  # Rewards in basis points
        transaction_cost_bps=transaction_cost_bps,
    )
    train_env = Monitor(train_env)
    train_env = DummyVecEnv([lambda: train_env])
    
    val_env = create_money_rotation_environment(
        market_data=val_df,
        lookahead_days=lookahead_days,
        reward_scaling=100.0,
        transaction_cost_bps=transaction_cost_bps,
    )
    val_env = Monitor(val_env)
    
    print(f"   Train env: obs_space={train_env.observation_space.shape}, action_space={train_env.action_space}")
    print(f"   Val env:   obs_space={val_env.observation_space.shape}, action_space={val_env.action_space}")
    print(f"   Transaction cost: {transaction_cost_bps} bps per switch")
    
    return train_env, val_env


def train_agent(
    train_env,
    val_env,
    total_timesteps: int = 500_000,
    learning_rate: float = 1e-4,
    buffer_size: int = 1_000_000,
    batch_size: int = 256,
    gamma: float = 0.99,
    exploration_fraction: float = 0.4,
    exploration_final_eps: float = 0.05,
    learning_starts: int = 100_000,
    patience: int = 5,
    early_stopping: bool = True,
    log_dir: str = "logs/money_rotation",
    model_dir: str = "models/money_rotation",
    tracker: MLflowExperimentTracker = None,
):
    """Train DQN agent on Money Rotation environment."""
    print("4. Training agent...")
    print()
    print("=" * 70)
    print("MONEY ROTATION TRAINING")
    print("=" * 70)
    print()
    print("Configuration:")
    print(f"   Total timesteps:     {total_timesteps:,}")
    print(f"   Learning rate:       {learning_rate}")
    print(f"   Buffer size:         {buffer_size:,}")
    print(f"   Batch size:          {batch_size}")
    print(f"   Gamma:               {gamma}")
    print(f"   Exploration:         {exploration_fraction*100:.0f}% → {exploration_final_eps*100:.0f}%")
    print(f"   Learning starts:     {learning_starts:,} steps (fill buffer before training)")
    print()
    print("Action Space (8 Money Flow Destinations):")
    for action in MoneyFlowAction:
        print(f"   {action.value}. {action.name}")
    print()
    
    # Create directories
    log_path = Path(log_dir)
    model_path = Path(model_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    model_path.mkdir(parents=True, exist_ok=True)
    
    # Callbacks
    eval_callback = EvalCallback(
        val_env,
        best_model_save_path=str(model_path / "best"),
        log_path=str(log_path),
        eval_freq=10_000,
        n_eval_episodes=5,
        deterministic=True,
        verbose=1,
    )
    
    checkpoint_callback = CheckpointCallback(
        save_freq=50_000,
        save_path=str(model_path / "checkpoints"),
        name_prefix="money_rotation",
        verbose=0,
    )
    
    learning_callback = LearningInsightsCallback(
        log_freq=20_000, 
        verbose=1, 
        log_path=str(log_path),
        mlflow_tracker=tracker,
    )
    
    # Early stopping callback (monitors convergence)
    early_stop_callback = None
    if early_stopping:
        # EXPANDED DATA (20 years from IBKR, 2005-2025):
        # - Training: ~4,300 days (2005-2022)
        # - Validation: ~700 days (2023-2025)
        # - At 200 steps/episode, 100K steps = 500 episodes = ~25 passes through data
        # - More data = more room to train, but still watch for overfitting
        early_stop_callback = SmartEarlyStopCallback(
            eval_env=val_env,
            eval_freq=10_000,  # Standard evaluation frequency
            n_eval_episodes=5,  # Full episodes for robust estimate
            patience=patience,  # Use CLI argument
            min_delta=0.5,  # For per-step normalized rewards (~5-15 range with scaling=100)
            min_timesteps=300_000,  # Wait until 60% of training before early stop decisions
            collapse_threshold=0.95,  # Allow regime persistence
            degradation_window=5,  # Standard window
            training_days=4300,  # Expanded IBKR dataset size
            max_data_passes=200,  # INCREASED: Allow much longer training
            verbose=1,
        )
        print(f"   Early stopping:      Enabled (patience={patience})")
    
    # Create DQN model
    # Larger network to capture complex cross-asset rotation patterns
    # SiLU (Swish) handles high-variance Z-scores better than ReLU
    print(f"   Device:              {DEVICE.upper()}" + (" (GPU accelerated)" if DEVICE == "cuda" else " (CPU only)"))
    if DEVICE == "cuda":
        print(f"   GPU:                 {torch.cuda.get_device_name(0)}")
        print(f"   VRAM:                {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB")
    print()
    
    # ==========================================================================
    # TASK 1: DUELING DQN WITH EXPANDED BRAIN
    # ==========================================================================
    # Network: [2048, 1024, 1024, 512, 512, 256] with SiLU + LayerNorm
    # Dueling: Separates V(s) from A(s,a) to understand that:
    #   - REDUCE_EXPOSURE has high V (safe) but lower A
    #   - GROWTH_RISK_ON has higher A when conditions are right
    
    dueling_net_arch = [2048, 1024, 1024, 512, 512, 256]
    
    print(f"   Dueling Network:     {dueling_net_arch}")
    print(f"   Architecture:        V(s) + A(s,a) - mean(A)")
    
    model = DQN(
        DuelingDQNPolicy,  # Custom Dueling policy
        train_env,
        learning_rate=learning_rate,
        buffer_size=buffer_size,
        learning_starts=learning_starts,  # Wait for diverse experiences before training
        batch_size=batch_size,
        gamma=gamma,
        exploration_fraction=exploration_fraction,
        exploration_final_eps=exploration_final_eps,
        train_freq=4,
        gradient_steps=2,  # More gradient steps per env step for larger network
        target_update_interval=2000,  # Increased for stability with large network
        max_grad_norm=0.5,  # Gradient clipping for training stability
        policy_kwargs={
            "dueling_net_arch": dueling_net_arch,  # Pass to custom policy
            "optimizer_kwargs": {"weight_decay": 1e-5},  # L2 regularization
        },
        device=DEVICE,  # Use GPU if available
        tensorboard_log=str(log_path),
        verbose=1,
    )
    
    print(f"Model architecture: {model.policy}")
    print()
    print("Starting training...")
    print("-" * 70)
    
    # Build callback list
    callbacks = [eval_callback, checkpoint_callback, learning_callback]
    if early_stop_callback is not None:
        callbacks.append(early_stop_callback)
    
    # Train
    model.learn(
        total_timesteps=total_timesteps,
        callback=callbacks,
        progress_bar=True,
    )
    
    # Save final model
    final_path = model_path / "final_model"
    model.save(str(final_path))
    print(f"\nFinal model saved to: {final_path}")
    
    # Log to MLflow if tracker is active
    if tracker:
        # Log model artifacts
        tracker.log_model(model, "final_model")
        
        # Log learning history
        history_path = log_path / "learning_history.json"
        if history_path.exists():
            tracker.log_learning_history(str(history_path))
        
        # Log termination report if exists
        termination_path = log_path / "termination_report.json"
        if termination_path.exists():
            tracker.log_artifact(str(termination_path), "reports")
            # Parse and log termination metrics
            try:
                with open(termination_path) as f:
                    term_report = json.load(f)
                tracker.log_training_terminated(
                    reason=term_report.get("reason", "COMPLETED"),
                    final_reward=term_report.get("details", {}).get("final_reward", 0),
                    final_step=total_timesteps,
                    details=term_report.get("details"),
                )
            except Exception:
                pass
        
        # Log checkpoints
        checkpoints_path = model_path / "checkpoints"
        if checkpoints_path.exists():
            tracker.log_artifact(str(checkpoints_path), "checkpoints")
        
        # Log best model
        best_path = model_path / "best"
        if best_path.exists():
            tracker.log_artifact(str(best_path), "best_model")
    
    return model


def evaluate_agent(model, env, n_episodes: int = 10):
    """Evaluate trained agent."""
    print(f"\n5. Evaluating agent on {n_episodes} episodes...")
    
    episode_rewards = []
    episode_lengths = []
    action_distribution = {i: 0 for i in range(8)}  # 8 actions including REDUCE_EXPOSURE
    
    for episode in range(n_episodes):
        obs, info = env.reset()
        done = False
        episode_reward = 0.0
        episode_length = 0
        
        while not done:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
            obs, reward, terminated, truncated, info = env.step(action)
            done = terminated or truncated
            episode_reward += reward
            episode_length += 1
            action_distribution[action] += 1
        
        episode_rewards.append(episode_reward)
        episode_lengths.append(episode_length)
    
    # Statistics (both cumulative and per-step normalized)
    mean_reward = np.mean(episode_rewards)
    std_reward = np.std(episode_rewards)
    mean_episode_length = np.mean(episode_lengths)
    
    # Per-step normalized rewards (consistent with early stopping callback)
    rewards_per_step = [r / l for r, l in zip(episode_rewards, episode_lengths)]
    mean_reward_per_step = np.mean(rewards_per_step)
    std_reward_per_step = np.std(rewards_per_step)
    
    total_actions = sum(action_distribution.values())
    
    print()
    print("=" * 70)
    print("EVALUATION RESULTS")
    print("=" * 70)
    print(f"Episodes: {n_episodes}")
    print(f"Mean Reward (cumulative): {mean_reward:.2f} ± {std_reward:.2f}")
    print(f"Mean Reward (per step):   {mean_reward_per_step:.3f} ± {std_reward_per_step:.3f}")
    print(f"Mean Episode Length: {mean_episode_length:.1f}")
    print()
    print("Action Distribution:")
    for action_id, count in sorted(action_distribution.items()):
        pct = count / total_actions * 100 if total_actions > 0 else 0
        name = MoneyFlowAction(action_id).name
        bar = '*' * int(pct / 2)
        print(f"   {action_id}. {name:20s}: {pct:5.1f}% {bar}")
    
    # Check for diversity
    entropy = -sum(
        (c/total_actions) * np.log(c/total_actions + 1e-10)
        for c in action_distribution.values()
        if c > 0
    )
    max_entropy = np.log(8)  # 8 actions
    print(f"\nAction Entropy: {entropy:.2f} / {max_entropy:.2f} ({entropy/max_entropy*100:.1f}% of max)")
    
    return {
        'mean_reward': mean_reward,
        'std_reward': std_reward,
        'action_distribution': action_distribution,
        'entropy': entropy,
    }


def main():
    parser = argparse.ArgumentParser(description="Train Money Rotation DQN Agent")
    parser.add_argument("--timesteps", type=int, default=500_000, help="Total training timesteps")
    parser.add_argument("--lr", type=float, default=5e-5, help="Learning rate (lower for larger network)")
    parser.add_argument("--buffer-size", type=int, default=1_000_000, help="Replay buffer size (1M for Rainbow-style learning)")
    parser.add_argument("--batch-size", type=int, default=256, help="Batch size")
    parser.add_argument("--gamma", type=float, default=0.99, help="Discount factor")
    parser.add_argument("--explore-frac", type=float, default=0.4, help="Exploration fraction (higher for larger network)")
    parser.add_argument("--learning-starts", type=int, default=100_000, help="Steps before training starts (see 90s/00s before updating)")
    parser.add_argument("--patience", type=int, default=5, help="Early stopping patience (evals without improvement)")
    parser.add_argument("--no-early-stop", action="store_true", help="Disable early stopping")
    parser.add_argument("--lookahead", type=int, default=5, help="Lookahead days for reward")
    parser.add_argument("--tx-cost", type=float, default=15.0, help="Transaction cost in bps for switching (default 15)")
    parser.add_argument("--eval-episodes", type=int, default=10, help="Evaluation episodes")
    parser.add_argument("--clean", action="store_true", help="Clean logs/models before training")
    parser.add_argument("--start-year", type=int, default=2001, help="Start year for data (default: 2001 for full history)")
    parser.add_argument("--no-mlflow", action="store_true", help="Disable MLflow experiment tracking")
    parser.add_argument("--run-name", type=str, default=None, help="Custom MLflow run name")
    args = parser.parse_args()
    
    print()
    print("=" * 70)
    print("MONEY ROTATION RL AGENT")
    print("=" * 70)
    print()
    print("Philosophy: Predict WHERE money flows, not abstract regimes")
    print("Feature Space: Sectors, Commodities, Crypto, Volatility, Macro")
    print("Reward: Outperformance-based (simple, aligned)")
    print()
    
    # Clean if requested
    if args.clean:
        for path in [Path("logs/money_rotation"), Path("models/money_rotation")]:
            if path.exists():
                shutil.rmtree(path)
                print(f"   Cleaned: {path}")
    
    # Load data with specified start year
    df = load_and_prepare_data(start_date=date(args.start_year, 1, 1))
    
    # Split
    train_df, val_df = create_train_val_split(df)
    
    # Create environments
    train_env, val_env = create_environments(train_df, val_df, args.lookahead, args.tx_cost)
    
    # Initialize MLflow tracking
    tracker = None
    if not args.no_mlflow:
        try:
            # Create run configuration
            run_config = TrainingRunConfig(
                total_timesteps=args.timesteps,
                learning_rate=args.lr,
                buffer_size=args.buffer_size,
                batch_size=args.batch_size,
                gamma=args.gamma,
                exploration_fraction=args.explore_frac,
                exploration_final_eps=0.05,
                learning_starts=args.learning_starts,
                patience=args.patience,
                early_stopping=not args.no_early_stop,
                lookahead_days=args.lookahead,
                transaction_cost_bps=args.tx_cost,
                start_year=args.start_year,
            )
            
            tracker = MLflowExperimentTracker(experiment_name="money_rotation")
            tracker.start_run(config=run_config, run_name=args.run_name)
            
            # Log dataset info
            tracker.log_data_info(
                train_size=len(train_df),
                val_size=len(val_df),
                feature_count=len(train_df.columns),
                train_date_range=f"{train_df['date'].min()} to {train_df['date'].max()}",
                val_date_range=f"{val_df['date'].min()} to {val_df['date'].max()}",
            )
        except Exception as e:
            print(f"   Warning: MLflow tracking disabled - {e}")
            tracker = None
    
    try:
        # Train
        model = train_agent(
            train_env=train_env,
            val_env=val_env,
            total_timesteps=args.timesteps,
            learning_rate=args.lr,
            buffer_size=args.buffer_size,
            batch_size=args.batch_size,
            gamma=args.gamma,
            exploration_fraction=args.explore_frac,
            learning_starts=args.learning_starts,
            patience=args.patience,
            early_stopping=not args.no_early_stop,
            tracker=tracker,
        )
        
        # Evaluate
        results = evaluate_agent(model, val_env, args.eval_episodes)
        
        # Log evaluation to MLflow
        if tracker:
            # Calculate per-step reward for tracking
            mean_reward_per_step = results['mean_reward'] / 300  # Approximate episode length
            tracker.log_evaluation_results(
                mean_reward=results['mean_reward'],
                std_reward=results['std_reward'],
                mean_reward_per_step=mean_reward_per_step,
                action_distribution={
                    MoneyFlowAction(k).name: v 
                    for k, v in results['action_distribution'].items()
                },
                entropy=results['entropy'],
            )
        
        # Save results
        results_path = Path("models/money_rotation/evaluation_results.json")
        with open(results_path, 'w') as f:
            json.dump({
                'mean_reward': float(results['mean_reward']),
                'std_reward': float(results['std_reward']),
                'entropy': float(results['entropy']),
                'action_distribution': {
                    MoneyFlowAction(k).name: v 
                    for k, v in results['action_distribution'].items()
                },
            }, f, indent=2)
        print(f"\nResults saved to: {results_path}")
        
        # Log results file to MLflow
        if tracker:
            tracker.log_artifact(str(results_path), "evaluation")
            
    finally:
        # End MLflow run
        if tracker:
            tracker.end_run()
    
    print()
    print("=" * 70)
    print("TRAINING COMPLETE")
    print("=" * 70)
    print()
    print("Next steps:")
    print("   1. tensorboard --logdir=logs/money_rotation")
    print("   2. Compare action distribution to market conditions")
    print("   3. Backtest on held-out data")


if __name__ == "__main__":
    main()

