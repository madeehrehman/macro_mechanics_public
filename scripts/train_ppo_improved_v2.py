"""
Train Improved PPO Agent v2 with High-Priority Improvements

IMPROVEMENTS IMPLEMENTED:
1. Adaptive Reward Shaping: Dynamic penalties/bonuses based on action distribution
   - Penalty (-5.0) if regime > 30% of recent actions
   - Bonus (+5.0) if regime < 5% of recent actions
   - Uses exponential moving average for smooth adaptation

2. Multi-Objective Reward: Combines portfolio + diversity + transitions
   - 70% portfolio performance
   - 20% regime diversity (entropy-based)
   - 10% transition prediction accuracy
   - Plus adaptive shaping

This should result in:
- Better regime diversity (5-7 regimes instead of 1-3)
- Less defensive bias (TIGHTENING < 50% instead of 86.7%)
- More balanced predictions across all regimes
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path
import json
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import EvalCallback, CheckpointCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import DummyVecEnv
import torch

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.true_rl_environment import (
    create_rl_environment_from_data,
    RegimeAction,
)


def create_train_val_environments(
    train_data: pd.DataFrame,
    val_data: pd.DataFrame,
    reward_type: str = "portfolio",
    lookahead_days: int = 5,
):
    """Create training and validation environments."""
    print("\n2. Creating RL environments with IMPROVED reward structure...")
    
    # Training environment
    train_env = create_rl_environment_from_data(
        market_data=train_data,
        reward_type=reward_type,
        lookahead_days=lookahead_days,
    )
    train_env = Monitor(train_env, "logs/ppo_improved_v2/train")
    
    # Validation environment
    val_env = create_rl_environment_from_data(
        market_data=val_data,
        reward_type=reward_type,
        lookahead_days=lookahead_days,
    )
    val_env = Monitor(val_env, "logs/ppo_improved_v2/val")
    
    print(f"   Training env: {train_env.observation_space}, {train_env.action_space}")
    print(f"   Validation env: {val_env.observation_space}, {val_env.action_space}")
    print(f"   Reward type: {reward_type}")
    print(f"   Lookahead: {lookahead_days} days")
    print(f"\n   IMPROVEMENTS:")
    print(f"   - Multi-objective reward: 70% portfolio + 20% diversity + 10% transitions")
    print(f"   - Adaptive shaping: Penalty if >30%, Bonus if <5%")
    
    return train_env, val_env


def train_ppo_agent_improved_v2(
    train_env,
    val_env,
    total_timesteps: int = 500000,
    learning_rate: float = 3e-4,
    n_steps: int = 2048,
    batch_size: int = 64,
    n_epochs: int = 10,
    gamma: float = 0.99,
    gae_lambda: float = 0.95,
    clip_range: float = 0.2,
    ent_coef: float = 0.08,  # INCREASED for more exploration
    vf_coef: float = 0.5,
):
    """Train PPO agent with improved v2 hyperparameters."""
    print("\n3. Creating improved PPO agent v2...")
    
    # Create model
    model = PPO(
        "MlpPolicy",
        train_env,
        learning_rate=learning_rate,
        n_steps=n_steps,
        batch_size=batch_size,
        n_epochs=n_epochs,
        gamma=gamma,
        gae_lambda=gae_lambda,
        clip_range=clip_range,
        ent_coef=ent_coef,  # Higher exploration
        vf_coef=vf_coef,
        verbose=1,
        tensorboard_log="logs/ppo_improved_v2/tensorboard",
        device="cuda" if torch.cuda.is_available() else "cpu",
    )
    
    print(f"   Policy: MlpPolicy")
    print(f"   Learning rate: {learning_rate}")
    print(f"   Steps per update: {n_steps}")
    print(f"   Batch size: {batch_size}")
    print(f"   Epochs per update: {n_epochs}")
    print(f"   Gamma (discount): {gamma}")
    print(f"   GAE lambda: {gae_lambda}")
    print(f"   Clip range: {clip_range}")
    print(f"   Entropy coefficient: {ent_coef} (INCREASED for exploration)")
    print(f"   Device: {model.device}")
    print(f"   Total timesteps: {total_timesteps:,}")
    
    # Create callbacks
    eval_callback = EvalCallback(
        val_env,
        best_model_save_path="data/rl_training/models/ppo_improved_v2/",
        log_path="logs/ppo_improved_v2/eval",
        eval_freq=10000,  # Evaluate every 10k steps
        deterministic=True,
        render=False,
    )
    
    checkpoint_callback = CheckpointCallback(
        save_freq=50000,  # Save checkpoint every 50k steps
        save_path="data/rl_training/models/ppo_improved_v2/checkpoints/",
        name_prefix="ppo_improved_v2_model",
    )
    
    print("\n4. Training improved PPO agent v2...")
    print("=" * 70)
    print("HIGH-PRIORITY IMPROVEMENTS:")
    print("  1. Adaptive Reward Shaping:")
    print("     - Penalty (-5.0) if regime > 30% of recent actions")
    print("     - Bonus (+5.0) if regime < 5% of recent actions")
    print("     - Uses exponential moving average")
    print("  2. Multi-Objective Reward:")
    print("     - 70% portfolio performance")
    print("     - 20% regime diversity (entropy-based)")
    print("     - 10% transition prediction accuracy")
    print("=" * 70)
    print()
    
    # Train
    model.learn(
        total_timesteps=total_timesteps,
        callback=[eval_callback, checkpoint_callback],
        progress_bar=True,
    )
    
    return model


def evaluate_agent(model, env, n_episodes: int = 20):
    """Evaluate trained agent."""
    print(f"\n5. Evaluating agent on {n_episodes} episodes...")
    
    episode_rewards = []
    episode_lengths = []
    action_distribution = {i: 0 for i in range(7)}
    
    for episode in range(n_episodes):
        obs, info = env.reset()
        done = False
        episode_reward = 0.0
        episode_length = 0
        
        while not done:
            action, _ = model.predict(obs, deterministic=True)
            
            # Convert action to int
            if isinstance(action, (np.ndarray, np.integer)):
                action = int(action.item() if hasattr(action, 'item') else action)
            elif isinstance(action, (list, tuple)):
                action = int(action[0])
            else:
                action = int(action)
            
            obs, reward, done, truncated, info = env.step(action)
            
            episode_reward += reward
            episode_length += 1
            action_distribution[action] += 1
            
            if done or truncated:
                break
        
        episode_rewards.append(episode_reward)
        episode_lengths.append(episode_length)
    
    results = {
        "mean_reward": float(np.mean(episode_rewards)),
        "std_reward": float(np.std(episode_rewards)),
        "min_reward": float(np.min(episode_rewards)),
        "max_reward": float(np.max(episode_rewards)),
        "mean_length": float(np.mean(episode_lengths)),
        "action_distribution": {
            RegimeAction(i).name: int(count) for i, count in action_distribution.items()
        },
        "action_percentages": {
            RegimeAction(i).name: float(count / sum(action_distribution.values()) * 100) 
            for i, count in action_distribution.items()
        },
    }
    
    print(f"\nEvaluation Results:")
    print(f"  Mean reward: {results['mean_reward']:.3f} ± {results['std_reward']:.3f}")
    print(f"  Reward range: [{results['min_reward']:.3f}, {results['max_reward']:.3f}]")
    print(f"  Mean episode length: {results['mean_length']:.1f}")
    print(f"\nAction distribution:")
    for regime, count in sorted(results['action_distribution'].items(), key=lambda x: x[1], reverse=True):
        pct = results['action_percentages'][regime]
        print(f"  {regime:<20} {count:>4} ({pct:>5.1f}%)")
    
    return results


def main():
    """Main training function."""
    print("=" * 70)
    print("TRAINING IMPROVED PPO AGENT V2")
    print("=" * 70)
    print("\nHigh-Priority Improvements Implemented:")
    print("  1. Adaptive Reward Shaping:")
    print("     - Dynamic penalties/bonuses based on action distribution")
    print("     - Penalty if regime > 30% of recent actions")
    print("     - Bonus if regime < 5% of recent actions")
    print("  2. Multi-Objective Reward:")
    print("     - 70% portfolio performance")
    print("     - 20% regime diversity (entropy-based)")
    print("     - 10% transition prediction accuracy")
    print("=" * 70)
    
    # Load market data
    print("\n1. Loading market data...")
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
    
    print(f"   Loaded {len(df)} samples")
    print(f"   Date range: {df['date'].min()} to {df['date'].max()}")
    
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
    
    # Time series split (80/20)
    split_date = df['date'].quantile(0.8)
    train_data = df[df['date'] <= split_date].copy()
    val_data = df[df['date'] > split_date].copy()
    
    print(f"\n   Train: {len(train_data)} samples ({train_data['date'].min()} to {train_data['date'].max()})")
    print(f"   Validation: {len(val_data)} samples ({val_data['date'].min()} to {val_data['date'].max()})")
    
    # Create environments
    train_env_base, val_env_base = create_train_val_environments(
        train_data=train_data,
        val_data=val_data,
        reward_type="portfolio",
        lookahead_days=5,
    )
    
    # Wrap in vectorized environment
    train_env = DummyVecEnv([lambda: train_env_base])
    val_env = DummyVecEnv([lambda: val_env_base])
    
    # Train agent
    model = train_ppo_agent_improved_v2(
        train_env=train_env,
        val_env=val_env,
        total_timesteps=500000,
        learning_rate=3e-4,
        n_steps=2048,
        batch_size=64,
        n_epochs=10,
        gamma=0.99,
        gae_lambda=0.95,
        clip_range=0.2,
        ent_coef=0.08,  # INCREASED exploration
        vf_coef=0.5,
    )
    
    # Save final model
    print("\n6. Saving trained model...")
    model_dir = Path("data/rl_training/models/ppo_improved_v2")
    model_dir.mkdir(parents=True, exist_ok=True)
    
    model_path = model_dir / "ppo_improved_v2_final_model"
    model.save(str(model_path))
    print(f"   Model saved to: {model_path}")
    
    # Evaluate
    eval_results = evaluate_agent(model, val_env_base, n_episodes=20)
    
    # Save evaluation results
    results_path = model_dir / "evaluation_results.json"
    with open(results_path, 'w') as f:
        json.dump(eval_results, f, indent=2)
    print(f"   Evaluation results saved to: {results_path}")
    
    # Summary
    print("\n" + "=" * 70)
    print("TRAINING COMPLETE")
    print("=" * 70)
    print(f"\nFinal Validation Performance:")
    print(f"  Mean reward: {eval_results['mean_reward']:.3f} ± {eval_results['std_reward']:.3f}")
    print(f"  Reward range: [{eval_results['min_reward']:.3f}, {eval_results['max_reward']:.3f}]")
    
    # Check regime diversity
    num_regimes_predicted = sum(1 for count in eval_results['action_distribution'].values() if count > 0)
    print(f"\nRegime Diversity:")
    print(f"  Regimes predicted: {num_regimes_predicted}/7")
    
    # Check if TIGHTENING is still dominant
    tightening_pct = eval_results['action_percentages'].get('TIGHTENING', 0.0)
    if tightening_pct < 50.0:
        print(f"  [SUCCESS] TIGHTENING reduced to {tightening_pct:.1f}% (was 86.7%)")
    else:
        print(f"  [PARTIAL] TIGHTENING still dominant at {tightening_pct:.1f}%")
    
    if num_regimes_predicted >= 5:
        print("  [SUCCESS] Good regime diversity!")
    elif num_regimes_predicted >= 3:
        print("  [PARTIAL] Moderate regime diversity")
    else:
        print("  [NEEDS IMPROVEMENT] Low regime diversity")
    
    print(f"\n[SUCCESS] Improved PPO agent v2 trained and saved!")
    print(f"   Model: {model_path}")
    print(f"   Results: {results_path}")
    print(f"   Tensorboard logs: logs/ppo_improved_v2/tensorboard")
    print(f"\nTo view training progress:")
    print(f"   tensorboard --logdir=logs/ppo_improved_v2/tensorboard")


if __name__ == "__main__":
    main()

