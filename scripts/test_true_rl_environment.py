"""
Test the True RL Environment

This demonstrates how the agent learns from market outcomes,
not ground truth labels.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from pathlib import Path

sys.path.insert(0, "src")
from macro_mechanics.wealth_effect.true_rl_environment import (
    TrueRLMarketEnvironment,
    create_rl_environment_from_data,
    RegimeAction,
)
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline

print("=" * 70)
print("TESTING TRUE RL ENVIRONMENT")
print("=" * 70)

# Load market data
print("\n1. Loading market data...")
config = Config()
pipeline = RegimeFeaturePipeline(config.database)

df = pipeline.build_feature_matrix(
    start_date=pd.to_datetime("2016-01-01").date(),
    end_date=pd.to_datetime("2024-12-27").date(),
    include_labels=False,  # NO LABELS NEEDED!
)

if df is None or len(df) == 0:
    print("ERROR: No data available")
    sys.exit(1)

print(f"   Loaded {len(df)} samples")
print(f"   Date range: {df['date'].min()} to {df['date'].max()}")

# Ensure we have return columns
if 'spy_return' not in df.columns:
    print("   WARNING: spy_return not found, using 0.0")
    df['spy_return'] = 0.0
if 'tlt_return' not in df.columns:
    print("   WARNING: tlt_return not found, using 0.0")
    df['tlt_return'] = 0.0

# Create environment
print("\n2. Creating RL environment...")
env = create_rl_environment_from_data(
    market_data=df,
    reward_type="portfolio",  # Reward based on portfolio performance
    lookahead_days=5,  # 5-day lookahead for rewards
)

print(f"   State space: {env.observation_space}")
print(f"   Action space: {env.action_space}")
print(f"   Reward type: portfolio-based")

# Test episode
print("\n3. Running test episode with random actions...")
print("-" * 70)

obs, info = env.reset()
total_reward = 0.0
steps = 0
max_steps = 20

for step in range(max_steps):
    # Random action (in real RL, this would come from agent policy)
    action = env.action_space.sample()
    
    obs, reward, done, truncated, info = env.step(action)
    total_reward += reward
    steps += 1
    
    print(f"Step {step+1}: {info['date']} | Action: {RegimeAction(action).name:20} | Reward: {reward:7.3f} | Total: {total_reward:7.3f}")
    
    if done or truncated:
        break

print(f"\nEpisode complete: {steps} steps, total reward: {total_reward:.3f}")

# Test different reward types
print("\n4. Testing different reward types...")
print("-" * 70)

reward_types = ["portfolio", "accuracy", "transition"]

for reward_type in reward_types:
    env = create_rl_environment_from_data(
        market_data=df,
        reward_type=reward_type,
        lookahead_days=5,
    )
    
    obs, info = env.reset()
    rewards = []
    
    for _ in range(10):
        action = env.action_space.sample()
        obs, reward, done, truncated, info = env.step(action)
        rewards.append(reward)
        if done or truncated:
            break
    
    avg_reward = sum(rewards) / len(rewards) if rewards else 0.0
    print(f"  {reward_type:15} reward: avg={avg_reward:7.3f}, range=[{min(rewards):7.3f}, {max(rewards):7.3f}]")

print("\n" + "=" * 70)
print("KEY DIFFERENCES FROM SUPERVISED LEARNING")
print("=" * 70)

print("\n1. NO GROUND TRUTH LABELS:")
print("   - Agent doesn't know 'correct' regime")
print("   - Learns from market outcomes only")

print("\n2. DELAYED REWARDS:")
print("   - Reward based on future market behavior")
print("   - Agent must learn to predict outcomes")

print("\n3. TRIAL AND ERROR:")
print("   - Agent explores different predictions")
print("   - Learns which predictions lead to better rewards")

print("\n4. PORTFOLIO-BASED REWARDS:")
print("   - Reward = portfolio performance if following regime strategy")
print("   - Agent learns to predict regimes that lead to profits")

print("\n✅ True RL environment ready for training!")

