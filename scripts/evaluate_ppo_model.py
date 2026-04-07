"""
Evaluate the trained PPO model and analyze its learning behavior.

This script:
1. Loads the trained PPO model
2. Evaluates on validation set
3. Analyzes action distribution and learning patterns
4. Tests on sample predictions
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path
import json
from stable_baselines3 import PPO
import torch

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.true_rl_environment import (
    create_rl_environment_from_data,
    RegimeAction,
)


def evaluate_model(model, env, n_episodes: int = 20):
    """Evaluate trained agent."""
    print(f"\nEvaluating agent on {n_episodes} episodes...")
    
    episode_rewards = []
    episode_lengths = []
    action_distribution = {i: 0 for i in range(7)}
    action_sequences = []
    
    for episode in range(n_episodes):
        obs, info = env.reset()
        done = False
        episode_reward = 0.0
        episode_length = 0
        episode_actions = []
        
        while not done:
            # Get action from model
            action, _ = model.predict(obs, deterministic=True)
            
            # Convert action to int if it's a numpy array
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
            episode_actions.append(action)
            
            if done or truncated:
                break
        
        episode_rewards.append(episode_reward)
        episode_lengths.append(episode_length)
        action_sequences.append(episode_actions)
    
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
    
    return results, action_sequences


def analyze_learning_behavior(log_file: Path):
    """Analyze training logs to understand how the model learned."""
    print("\n" + "=" * 70)
    print("ANALYZING LEARNING BEHAVIOR FROM TRAINING LOGS")
    print("=" * 70)
    
    if not log_file.exists():
        print(f"Log file not found: {log_file}")
        return None
    
    with open(log_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Extract key metrics
    metrics = {}
    
    # Find final training metrics
    if "ep_rew_mean" in content:
        import re
        # Find all ep_rew_mean values
        rewards = re.findall(r'ep_rew_mean\s+\|\s+([\d.]+)', content)
        if rewards:
            metrics['final_mean_reward'] = float(rewards[-1])
            metrics['initial_mean_reward'] = float(rewards[0]) if len(rewards) > 1 else float(rewards[0])
            metrics['reward_improvement'] = metrics['final_mean_reward'] - metrics['initial_mean_reward']
    
    if "explained_variance" in content:
        import re
        variances = re.findall(r'explained_variance\s+\|\s+([\d.]+)', content)
        if variances:
            metrics['final_explained_variance'] = float(variances[-1])
    
    if "entropy_loss" in content:
        import re
        entropies = re.findall(r'entropy_loss\s+\|\s+([-\d.]+)', content)
        if entropies:
            metrics['final_entropy'] = float(entropies[-1])
    
    if "ep_len_mean" in content:
        import re
        lengths = re.findall(r'ep_len_mean\s+\|\s+([\d.]+)', content)
        if lengths:
            metrics['final_mean_length'] = float(lengths[-1])
    
    return metrics


def test_model_predictions(model, env, n_samples: int = 10):
    """Test model on individual predictions."""
    print("\n" + "=" * 70)
    print("TESTING MODEL PREDICTIONS")
    print("=" * 70)
    
    obs, info = env.reset()
    
    print(f"\nSample predictions (first {n_samples} steps):")
    print("-" * 70)
    print(f"{'Step':<6} {'Predicted Regime':<20} {'Reward':<10} {'Cumulative Reward':<18}")
    print("-" * 70)
    
    cumulative_reward = 0.0
    for step in range(n_samples):
        action, _ = model.predict(obs, deterministic=True)
        
        # Convert action to int
        if isinstance(action, (np.ndarray, np.integer)):
            action = int(action.item() if hasattr(action, 'item') else action)
        elif isinstance(action, (list, tuple)):
            action = int(action[0])
        else:
            action = int(action)
        
        obs, reward, done, truncated, info = env.step(action)
        cumulative_reward += reward
        
        regime_name = RegimeAction(action).name
        print(f"{step+1:<6} {regime_name:<20} {reward:>8.3f} {cumulative_reward:>16.3f}")
        
        if done or truncated:
            print("\nEpisode ended.")
            break


def main():
    """Main evaluation function."""
    print("=" * 70)
    print("PPO MODEL EVALUATION AND ANALYSIS")
    print("=" * 70)
    
    # Load model
    print("\n1. Loading trained model...")
    model_path = Path("data/rl_training/models/ppo/ppo_final_model.zip")
    
    if not model_path.exists():
        print(f"ERROR: Model not found at {model_path}")
        return
    
    model = PPO.load(str(model_path))
    print(f"   Model loaded from: {model_path}")
    print(f"   Device: {model.device}")
    
    # Load validation data
    print("\n2. Loading validation data...")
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
    
    # Time series split (use same split as training)
    split_date = df['date'].quantile(0.8)
    val_data = df[df['date'] > split_date].copy()
    
    print(f"   Validation data: {len(val_data)} samples")
    print(f"   Date range: {val_data['date'].min()} to {val_data['date'].max()}")
    
    # Create environment
    print("\n3. Creating validation environment...")
    val_env = create_rl_environment_from_data(
        market_data=val_data,
        reward_type="portfolio",
        lookahead_days=5,
    )
    
    # Evaluate
    print("\n4. Running evaluation...")
    results, action_sequences = evaluate_model(model, val_env, n_episodes=20)
    
    print("\n" + "=" * 70)
    print("EVALUATION RESULTS")
    print("=" * 70)
    print(f"\nPerformance Metrics:")
    print(f"  Mean reward: {results['mean_reward']:.3f} ± {results['std_reward']:.3f}")
    print(f"  Reward range: [{results['min_reward']:.3f}, {results['max_reward']:.3f}]")
    print(f"  Mean episode length: {results['mean_length']:.1f} steps")
    
    print(f"\nAction Distribution:")
    for regime, count in sorted(results['action_distribution'].items(), key=lambda x: x[1], reverse=True):
        pct = results['action_percentages'][regime]
        print(f"  {regime:<20} {count:>4} ({pct:>5.1f}%)")
    
    # Analyze learning behavior
    print("\n5. Analyzing learning behavior...")
    log_file = Path("logs/ppo/training/training_20251227_185044.log")
    learning_metrics = analyze_learning_behavior(log_file)
    
    if learning_metrics:
        print("\n" + "=" * 70)
        print("LEARNING ANALYSIS")
        print("=" * 70)
        print(f"\nTraining Metrics:")
        if 'initial_mean_reward' in learning_metrics:
            print(f"  Initial mean reward: {learning_metrics['initial_mean_reward']:.3f}")
        if 'final_mean_reward' in learning_metrics:
            print(f"  Final mean reward: {learning_metrics['final_mean_reward']:.3f}")
        if 'reward_improvement' in learning_metrics:
            print(f"  Reward improvement: {learning_metrics['reward_improvement']:.3f}")
        if 'final_explained_variance' in learning_metrics:
            print(f"  Explained variance: {learning_metrics['final_explained_variance']:.3f} (higher is better)")
        if 'final_entropy' in learning_metrics:
            print(f"  Policy entropy: {learning_metrics['final_entropy']:.3f} (exploration vs exploitation)")
        if 'final_mean_length' in learning_metrics:
            print(f"  Mean episode length: {learning_metrics['final_mean_length']:.1f} steps")
    
    # Test predictions
    test_model_predictions(model, val_env, n_samples=10)
    
    # Save results
    results_path = Path("data/rl_training/models/ppo/evaluation_results.json")
    results_path.parent.mkdir(parents=True, exist_ok=True)
    
    full_results = {
        "evaluation": results,
        "learning_metrics": learning_metrics,
    }
    
    with open(results_path, 'w') as f:
        json.dump(full_results, f, indent=2)
    
    print(f"\n\nResults saved to: {results_path}")
    print("\n" + "=" * 70)
    print("EVALUATION COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()

