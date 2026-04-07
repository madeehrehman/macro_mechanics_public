"""
Train Deep Q-Network (DQN) Agent for Solvency-Driven Tactical Allocation

MACRO LOGIC: Shift from 'Static Valuation Bearishness' to 'Solvency-Driven Tactical Allocation.'

CORE STRATEGY: High valuations (CAPE > 25) are not a risk if Household Solvency is high and
Fiscal Impulse is strong. The agent must learn to ride the 'Monster Rip' while using ERP and
Volatility Surface as its only exit signals.

NOTE: Using DQN instead of SAC because:
- SAC only supports continuous action spaces (Box)
- Our environment uses discrete actions (6 regimes: Discrete(6), GOLDILOCKS removed)
- DQN provides the same off-policy benefits as SAC for discrete actions

DQN ADVANTAGES OVER PPO:
1. Off-Policy Learning: Can re-study the 2020-2024 paradox repeatedly via replay buffer
2. Exploration Strategies: Supports both Epsilon-Greedy and Noisy Networks
3. Sample Efficiency: Better for complex multi-objective reward functions
4. Stability: Less sensitive to hyperparameter tuning than PPO
5. Discrete Action Support: Native support for discrete action spaces

EXPLORATION STRATEGIES:
- Epsilon-Greedy: Simple, tunable exploration schedule (default)
- Noisy Networks: Parameter-space exploration, no epsilon schedule needed

ENVIRONMENT ENHANCEMENTS:
1. Solvency Greenlights: Debt Service < 10% AND GDP Momentum > 2% → +50 Monster Bonus
2. Dynamic ERP: Only penalize if ERP < 0% (stocks expensive vs real bonds)
3. Reduced Friction: 5bps flip penalty, -2.0 cap on stagnation
4. No Static Penalties: All penalties are dynamic and context-aware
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
from stable_baselines3.dqn.policies import DQNPolicy
import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Type

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.true_rl_environment import (
    create_rl_environment_from_data,
    RegimeAction,
)


class NoisyLinear(nn.Module):
    """
    Noisy Linear Layer for Noisy Networks exploration.
    
    Based on "Noisy Networks for Exploration" (Fortunato et al., 2018).
    Replaces epsilon-greedy with parameter-space exploration by adding learnable noise
    to network weights.
    """
    def __init__(self, in_features: int, out_features: int, std_init: float = 0.5):
        super(NoisyLinear, self).__init__()
        self.in_features = in_features
        self.out_features = out_features
        self.std_init = std_init
        
        # Learnable parameters (mu = mean, sigma = std)
        self.weight_mu = nn.Parameter(torch.empty(out_features, in_features))
        self.weight_sigma = nn.Parameter(torch.empty(out_features, in_features))
        self.bias_mu = nn.Parameter(torch.empty(out_features))
        self.bias_sigma = nn.Parameter(torch.empty(out_features))
        
        # Noise buffers (reset each forward pass)
        self.register_buffer('weight_epsilon', torch.empty(out_features, in_features))
        self.register_buffer('bias_epsilon', torch.empty(out_features))
        
        self.reset_parameters()
        self.reset_noise()
    
    def reset_parameters(self):
        """Initialize mu and sigma parameters."""
        mu_range = 1.0 / np.sqrt(self.in_features)
        self.weight_mu.data.uniform_(-mu_range, mu_range)
        self.weight_sigma.data.fill_(self.std_init / np.sqrt(self.in_features))
        self.bias_mu.data.uniform_(-mu_range, mu_range)
        self.bias_sigma.data.fill_(self.std_init / np.sqrt(self.out_features))
    
    def reset_noise(self):
        """Reset noise buffers (called each forward pass during training)."""
        epsilon_in = self._scale_noise(self.in_features)
        epsilon_out = self._scale_noise(self.out_features)
        self.weight_epsilon.copy_(epsilon_out.ger(epsilon_in))
        self.bias_epsilon.copy_(self._scale_noise(self.out_features))
    
    def _scale_noise(self, size: int) -> torch.Tensor:
        """Generate factorized Gaussian noise."""
        x = torch.randn(size)
        return x.sign().mul_(x.abs().sqrt_())
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass with noisy weights during training, deterministic during eval."""
        if self.training:
            # Reset noise each forward pass
            self.reset_noise()
            weight = self.weight_mu + self.weight_sigma * self.weight_epsilon
            bias = self.bias_mu + self.bias_sigma * self.bias_epsilon
        else:
            # Deterministic during evaluation
            weight = self.weight_mu
            bias = self.bias_mu
        return F.linear(x, weight, bias)


class NoisyQNetwork(nn.Module):
    """
    Custom Q-Network with Noisy Linear Layers for parameter-space exploration.
    
    This replaces the standard Q-network in DQN with one that uses NoisyLinear layers,
    enabling exploration through parameter noise instead of epsilon-greedy.
    """
    def __init__(self, observation_dim: int, action_dim: int, net_arch: list = [256, 256], activation_fn=nn.ReLU):
        super(NoisyQNetwork, self).__init__()
        
        layers = []
        input_dim = observation_dim
        
        # Build hidden layers with NoisyLinear
        for hidden_size in net_arch:
            layers.append(NoisyLinear(input_dim, hidden_size, std_init=0.5))
            layers.append(activation_fn())
            input_dim = hidden_size
        
        # Output layer (also noisy)
        layers.append(NoisyLinear(input_dim, action_dim, std_init=0.5))
        
        self.q_net = nn.Sequential(*layers)
    
    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        """Forward pass with noisy weights."""
        return self.q_net(obs)
    
    def reset_noise(self):
        """Reset noise in all NoisyLinear layers."""
        for module in self.modules():
            if isinstance(module, NoisyLinear):
                module.reset_noise()


class NoisyDQNPolicy(DQNPolicy):
    """
    Custom DQN Policy with Noisy Networks.
    
    Uses NoisyQNetwork instead of standard Q-network for parameter-space exploration.
    Note: This is a simplified implementation. For production, consider using
    a more sophisticated approach that properly integrates with stable_baselines3's
    DQN architecture.
    """
    def __init__(self, *args, **kwargs):
        # Temporarily store policy_kwargs to extract net_arch and activation_fn
        policy_kwargs = kwargs.get('policy_kwargs', {})
        net_arch = policy_kwargs.get('net_arch', [256, 256])
        activation_fn = policy_kwargs.get('activation_fn', nn.ReLU)
        
        # Call parent init (this will create standard q_net)
        super().__init__(*args, **kwargs)
        
        # Replace q_net with noisy version after parent init
        obs_dim = self.observation_space.shape[0]
        action_dim = self.action_space.n
        
        # Create noisy Q-networks
        self.q_net = NoisyQNetwork(obs_dim, action_dim, net_arch, activation_fn)
        self.q_net_target = NoisyQNetwork(obs_dim, action_dim, net_arch, activation_fn)
        
        # Initialize target network with same weights
        self.q_net_target.load_state_dict(self.q_net.state_dict())
    
    def reset_noise(self):
        """Reset noise in both Q-networks."""
        if hasattr(self, 'q_net'):
            self.q_net.reset_noise()
        if hasattr(self, 'q_net_target'):
            self.q_net_target.reset_noise()


class EpsilonDecayCallback(BaseCallback):
    """
    STRATEGIC ENHANCEMENT: Epsilon Decay for DQN.
    
    DQN uses epsilon-greedy exploration. This callback logs epsilon evolution
    to track exploration vs exploitation balance.
    """
    def __init__(self, verbose: int = 0):
        super().__init__(verbose)
        self.epsilon_history = []
    
    def _on_step(self) -> bool:
        # DQN manages epsilon automatically, but we can log it
        if hasattr(self.model, 'exploration_rate'):
            epsilon = self.model.exploration_rate
            self.epsilon_history.append(epsilon)
            
            # Log every 10k steps
            if self.num_timesteps % 10000 == 0:
                if self.verbose > 0:
                    avg_eps = np.mean(self.epsilon_history[-1000:]) if len(self.epsilon_history) > 1000 else epsilon
                    print(f"   Step {self.num_timesteps:,}: epsilon = {epsilon:.4f} (avg: {avg_eps:.4f})")
        
        return True


def load_curriculum_data(curriculum_path: Path = None) -> pd.DataFrame:
    """
    Load stress testing curriculum dataset.
    
    MACRO LOGIC: Uses oversampled dataset with high-volatility periods
    to force crisis-aware learning.
    """
    if curriculum_path is None:
        curriculum_path = Path("data/rl_training/curriculum/stress_testing_curriculum.csv")
    
    if curriculum_path.exists():
        print(f"   Loading curriculum dataset: {curriculum_path}")
        df = pd.read_csv(curriculum_path)
        # Convert date column to date type if it's a string
        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date']).dt.date
        print(f"   Curriculum samples: {len(df)}")
        return df
    else:
        print(f"   WARNING: Curriculum not found, using standard dataset")
        return None


def create_train_val_environments(
    train_data: pd.DataFrame,
    val_data: pd.DataFrame,
    reward_type: str = "portfolio",
    lookahead_days: int = 5,
):
    """Create training and validation environments."""
    print("\n2. Creating SOLVENCY-DRIVEN RL environments...")
    
    # Training environment
    train_env = create_rl_environment_from_data(
        market_data=train_data,
        reward_type=reward_type,
        lookahead_days=lookahead_days,
    )
    train_env = Monitor(train_env, "logs/dqn_monster/train")
    
    # Validation environment
    val_env = create_rl_environment_from_data(
        market_data=val_data,
        reward_type=reward_type,
        lookahead_days=lookahead_days,
    )
    val_env = Monitor(val_env, "logs/dqn_monster/val")
    
    print(f"   Training env: {train_env.observation_space}, {train_env.action_space}")
    print(f"   Validation env: {val_env.observation_space}, {val_env.action_space}")
    print(f"   Reward type: {reward_type}")
    print(f"   Lookahead: {lookahead_days} days")
    print(f"\n   SOLVENCY-DRIVEN FEATURES:")
    print(f"   - Solvency Greenlights: Debt Service < 10% + GDP > 2% → +50 Monster Bonus")
    print(f"   - Dynamic ERP: Only penalize if ERP < 0% (stocks vs real bonds)")
    print(f"   - Reduced Friction: 5bps flip penalty, -2.0 cap on stagnation")
    print(f"   - NO Static Penalties: All penalties are dynamic and context-aware")
    
    return train_env, val_env


def train_dqn_agent_monster(
    train_env,
    val_env,
    total_timesteps: int = 300000,
    learning_rate: float = 1e-4,  # DQN default
    buffer_size: int = 200000,  # Large buffer to re-study 2020-2024 paradox
    batch_size: int = 128,  # DQN typically uses smaller batches
    gamma: float = 0.99,
    exploration_strategy: str = "epsilon_greedy",  # "epsilon_greedy" or "noisy_networks"
    exploration_fraction: float = 0.1,  # 10% of training for exploration (epsilon-greedy only)
    exploration_initial_eps: float = 1.0,  # Start with full exploration (epsilon-greedy only)
    exploration_final_eps: float = 0.05,  # End with 5% exploration (epsilon-greedy only)
    target_update_interval: int = 1000,  # Update target network every 1000 steps
    train_freq: int = 4,  # Train every 4 steps
    gradient_steps: int = 1,  # Steps per training call
):
    """Train solvency-driven DQN agent with configurable exploration strategy."""
    print("\n3. Creating DQN agent for Solvency-Driven Tactical Allocation...")
    print(f"   Exploration Strategy: {exploration_strategy.upper()}")
    
    # High-capacity network for variance-preserving observation space
    # State space: 61 features (redundancy removed - Z-scores, velocity, deltas, raw values only where unique)
    # Observation space: 61 + 6 (one-hot action) = 67 dimensions
    # TASK 4: Use [1024, 1024, 512, 512] with LeakyReLU to capture high-variance spikes
    
    # Select policy class based on exploration strategy
    if exploration_strategy == "noisy_networks":
        policy_class = NoisyDQNPolicy
        print("   Using Noisy Networks: Parameter-space exploration (no epsilon schedule)")
    else:
        policy_class = "MlpPolicy"  # Standard DQN policy
        print(f"   Using Epsilon-Greedy: {exploration_initial_eps:.2f} → {exploration_final_eps:.2f} over {exploration_fraction*100:.0f}% of training")
    
    policy_kwargs = dict(
        net_arch=[1024, 1024, 512, 512],  # Optimized for variance-preserving features
        activation_fn=torch.nn.LeakyReLU,  # LeakyReLU prevents dying neurons on high-variance spikes
    )
    
    # Build DQN arguments
    dqn_kwargs = dict(
        policy=policy_class,
        env=train_env,
        learning_rate=learning_rate,
        buffer_size=buffer_size,  # Large buffer to re-study paradox periods
        batch_size=batch_size,
        gamma=gamma,
        target_update_interval=target_update_interval,
        train_freq=train_freq,
        gradient_steps=gradient_steps,
        policy_kwargs=policy_kwargs,
        verbose=1,
        tensorboard_log=f"logs/dqn_monster/{exploration_strategy}/tensorboard",
        device="cuda" if torch.cuda.is_available() else "cpu",
    )
    
    # Add epsilon-greedy parameters only if using epsilon-greedy
    if exploration_strategy == "epsilon_greedy":
        dqn_kwargs.update({
            'exploration_fraction': exploration_fraction,
            'exploration_initial_eps': exploration_initial_eps,
            'exploration_final_eps': exploration_final_eps,
        })
    else:
        # Noisy Networks: Set epsilon to 0 (no epsilon-greedy needed)
        dqn_kwargs.update({
            'exploration_fraction': 0.0,  # No epsilon schedule
            'exploration_initial_eps': 0.0,  # No random actions
            'exploration_final_eps': 0.0,  # No random actions
        })
    
    model = DQN(**dqn_kwargs)
    
    print(f"   Algorithm: Deep Q-Network (DQN)")
    print(f"   Network architecture: [1024, 1024, 512, 512] hidden layers with LeakyReLU")
    print(f"   Observation space: 67 dimensions (61 state + 6 one-hot action)")
    print(f"   Features: Redundancy removed - Z-scores, velocity, deltas only (no raw duplicates)")
    print(f"   Features: Variance-preserving (Z-scores, velocity, raw values, deltas)")
    print(f"   Learning rate: {learning_rate}")
    print(f"   Buffer size: {buffer_size:,} (off-policy learning)")
    print(f"   Batch size: {batch_size}")
    print(f"   Gamma (discount): {gamma}")
    if exploration_strategy == "epsilon_greedy":
        print(f"   Exploration: {exploration_initial_eps:.2f} → {exploration_final_eps:.2f} ({exploration_fraction*100:.0f}% of training)")
    else:
        print(f"   Exploration: Noisy Networks (parameter-space exploration, no epsilon schedule)")
    print(f"   Target update interval: {target_update_interval} steps")
    print(f"   Device: {model.device}")
    print(f"   Total timesteps: {total_timesteps:,}")
    
    # Create callbacks
    model_dir = f"data/rl_training/models/dqn_monster_{exploration_strategy}"
    eval_callback = EvalCallback(
        val_env,
        best_model_save_path=f"{model_dir}/",
        log_path=f"logs/dqn_monster/{exploration_strategy}/eval",
        eval_freq=10000,  # Evaluate every 10k steps
        deterministic=True,
        render=False,
    )
    
    checkpoint_callback = CheckpointCallback(
        save_freq=50000,  # Save checkpoint every 50k steps
        save_path=f"{model_dir}/checkpoints/",
        name_prefix=f"dqn_monster_{exploration_strategy}_model",
    )
    
    # Epsilon tracking callback (only for epsilon-greedy)
    callbacks = [eval_callback, checkpoint_callback]
    if exploration_strategy == "epsilon_greedy":
        epsilon_callback = EpsilonDecayCallback(verbose=1)
        callbacks.append(epsilon_callback)
    
    print("\n4. Training DQN agent...")
    print("=" * 70)
    print("SOLVENCY-DRIVEN TACTICAL ALLOCATION:")
    print("  1. Environment Logic:")
    print("     - Solvency Greenlights: Debt Service < 10% + GDP > 2% → +50 bonus")
    print("     - Dynamic ERP: Only penalize if ERP < 0% (stocks vs real bonds)")
    print("     - Reduced Friction: 5bps flip penalty, -2.0 cap on stagnation")
    print("     - NO Static Penalties: All penalties are dynamic")
    print("  2. DQN Advantages:")
    print("     - Off-Policy: Re-study 2020-2024 paradox via replay buffer")
    if exploration_strategy == "epsilon_greedy":
        print("     - Epsilon-Greedy: Simple but effective exploration strategy")
    else:
        print("     - Noisy Networks: Parameter-space exploration, no epsilon schedule")
    print("     - Sample Efficiency: Better for complex multi-objective rewards")
    print("     - Discrete Actions: Native support for 6 regime actions (GOLDILOCKS removed)")
    print("  3. Exit Signals:")
    print("     - ERP < 0% (stocks expensive vs real bonds)")
    print("     - Volatility Surface: VXV/VIX, Skew indicating crisis")
    print("=" * 70)
    print()
    
    # Train
    model.learn(
        total_timesteps=total_timesteps,
        callback=callbacks,
        progress_bar=True,
    )
    
    return model


def evaluate_agent(model, env, n_episodes: int = 20):
    """Evaluate trained agent."""
    print(f"\n5. Evaluating agent on {n_episodes} episodes...")
    
    episode_rewards = []
    episode_lengths = []
    action_distribution = {i: 0 for i in range(6)}  # 6 regimes (GOLDILOCKS removed)
    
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
    
    # Calculate Regime Entropy
    total_actions = sum(action_distribution.values())
    regime_entropy = 0.0
    if total_actions > 0:
        import math
        for count in action_distribution.values():
            if count > 0:
                prob = count / total_actions
                regime_entropy -= prob * math.log(prob + 1e-10)
        # Normalize by max entropy (log(6) for 6 regimes)
        max_entropy = math.log(6)
        regime_entropy = regime_entropy / max_entropy if max_entropy > 0 else 0.0
    
    # Check for tail-risk regime representation
    tail_risk_regimes = {RegimeAction.CRISIS, RegimeAction.INFLATION_SHOCK}
    tail_risk_representation = sum(
        action_distribution[i] for i in tail_risk_regimes
    ) / total_actions if total_actions > 0 else 0.0
    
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
            RegimeAction(i).name: float(count / total_actions * 100) 
            for i, count in action_distribution.items()
        },
        "regime_entropy": float(regime_entropy),
        "tail_risk_representation": float(tail_risk_representation),
        "success": regime_entropy > 0.7 and tail_risk_representation > 0.0,
    }
    
    print(f"\nEvaluation Results:")
    print(f"  Mean reward: {results['mean_reward']:.3f} ± {results['std_reward']:.3f}")
    print(f"  Reward range: [{results['min_reward']:.3f}, {results['max_reward']:.3f}]")
    print(f"  Mean episode length: {results['mean_length']:.1f}")
    print(f"\n  REGIME ENTROPY: {results['regime_entropy']:.3f}")
    print(f"  Target: > 0.7 (Current: {'✓ PASS' if results['regime_entropy'] > 0.7 else '✗ FAIL'})")
    print(f"  Tail-Risk Representation: {results['tail_risk_representation']:.1%}")
    print(f"  Overall Success: {'✓ PASS' if results['success'] else '✗ FAIL'}")
    print(f"\nAction distribution:")
    for regime, count in sorted(results['action_distribution'].items(), key=lambda x: x[1], reverse=True):
        pct = results['action_percentages'][regime]
        print(f"  {regime:<20} {count:>4} ({pct:>5.1f}%)")
    
    return results


def main():
    """Main training function."""
    # Parse command-line arguments FIRST
    parser = argparse.ArgumentParser(description='Train DQN agent with configurable exploration strategy')
    parser.add_argument(
        '--exploration',
        type=str,
        choices=['epsilon_greedy', 'noisy_networks'],
        default='epsilon_greedy',
        help='Exploration strategy: epsilon_greedy (default) or noisy_networks'
    )
    parser.add_argument(
        '--exploration-fraction',
        type=float,
        default=0.1,
        help='Fraction of training for epsilon decay (epsilon-greedy only, default: 0.1)'
    )
    parser.add_argument(
        '--exploration-initial-eps',
        type=float,
        default=1.0,
        help='Initial epsilon value (epsilon-greedy only, default: 1.0)'
    )
    parser.add_argument(
        '--exploration-final-eps',
        type=float,
        default=0.05,
        help='Final epsilon value (epsilon-greedy only, default: 0.05)'
    )
    parser.add_argument(
        '--test-mode',
        action='store_true',
        help='Run in test mode with reduced timesteps (5k steps)'
    )
    args = parser.parse_args()
    
    print("=" * 70)
    print("TRAINING DQN AGENT FOR SOLVENCY-DRIVEN TACTICAL ALLOCATION")
    print("=" * 70)
    print("\nObjective: Shift from 'Static Valuation Bearishness' to 'Solvency-Driven Tactical Allocation'")
    print("\nCore Strategy:")
    print("  - High valuations (CAPE > 25) are NOT a risk if Solvency is high")
    print("  - Ride the 'Monster Rip' using ERP and Volatility Surface as exit signals")
    print("  - Solvency Greenlights: Debt Service < 10% + GDP > 2% → +50 bonus")
    print("=" * 70)
    
    # Clean logs and models for fresh start
    print("\n0. Cleaning previous training artifacts...")
    log_dirs = [
        Path("logs/dqn_monster"),
        Path("data/rl_training/models/dqn_monster"),
    ]
    for log_dir in log_dirs:
        if log_dir.exists():
            shutil.rmtree(log_dir)
            print(f"   Cleaned: {log_dir}")
        log_dir.mkdir(parents=True, exist_ok=True)
    
    # Load curriculum data (if available)
    print("\n1. Loading training data...")
    curriculum_data = load_curriculum_data()
    
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    if curriculum_data is not None:
        # Use curriculum dataset
        df = curriculum_data.copy()
        print(f"   Using STRESS TESTING CURRICULUM: {len(df)} samples")
    else:
        # Fallback to standard dataset
        df = pipeline.build_feature_matrix(
            start_date=date(2016, 1, 1),
            end_date=date(2024, 12, 27),
            include_labels=False,
        )
        print(f"   Using standard dataset: {len(df)} samples")
    
    if df is None or len(df) == 0:
        print("ERROR: No data available")
        return
    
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
    
    # Extract exploration strategy from args
    exploration_strategy = args.exploration
    
    print(f"\n{'='*70}")
    print(f"EXPLORATION STRATEGY: {exploration_strategy.upper()}")
    print(f"{'='*70}")
    if exploration_strategy == "epsilon_greedy":
        print(f"  Epsilon-Greedy Configuration:")
        print(f"    Initial Epsilon: {args.exploration_initial_eps}")
        print(f"    Final Epsilon: {args.exploration_final_eps}")
        print(f"    Decay Fraction: {args.exploration_fraction*100:.0f}% of training")
    else:
        print(f"  Noisy Networks Configuration:")
        print(f"    Parameter-space exploration (no epsilon schedule)")
        print(f"    Noise std_init: 0.5 (default)")
    
    # Determine timesteps (test mode uses 5k, normal uses 300k)
    total_timesteps = 5000 if args.test_mode else 300000
    
    if args.test_mode:
        print("\n⚠️  TEST MODE: Running with reduced timesteps (5k steps)")
        print("   Use --test-mode for quick sanity checks only\n")
    
    # Train agent
    model = train_dqn_agent_monster(
        train_env=train_env,
        val_env=val_env,
        total_timesteps=total_timesteps,
        learning_rate=1e-4,
        buffer_size=200000,  # Large buffer to re-study 2020-2024 paradox
        batch_size=128,
        gamma=0.99,
        exploration_strategy=exploration_strategy,
        exploration_fraction=args.exploration_fraction,
        exploration_initial_eps=args.exploration_initial_eps,
        exploration_final_eps=args.exploration_final_eps,
        target_update_interval=1000,  # Update target network every 1000 steps
        train_freq=4,
        gradient_steps=1,
    )
    
    # Save final model
    print("\n6. Saving trained model...")
    model_dir = Path(f"data/rl_training/models/dqn_monster_{exploration_strategy}")
    model_dir.mkdir(parents=True, exist_ok=True)
    
    model_path = model_dir / f"dqn_monster_{exploration_strategy}_final_model"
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
    print(f"  Regimes predicted: {num_regimes_predicted}/6")
    
    # Check tail-risk coverage
    tail_risk_regimes = ['CRISIS', 'TIGHTENING', 'INFLATION_SHOCK']
    tail_risk_covered = sum(1 for regime in tail_risk_regimes 
                           if eval_results['action_distribution'].get(regime, 0) > 0)
    print(f"  Tail-risk regimes covered: {tail_risk_covered}/{len(tail_risk_regimes)}")
    
    if num_regimes_predicted >= 5 and tail_risk_covered >= 2:
        print("  [SUCCESS] Solvency-driven agent - good diversity and tail-risk coverage!")
    elif num_regimes_predicted >= 3:
        print("  [PARTIAL] Moderate diversity")
    else:
        print("  [NEEDS IMPROVEMENT] Low diversity")
    
    print(f"\n[SUCCESS] DQN agent trained and saved!")
    print(f"   Exploration Strategy: {exploration_strategy.upper()}")
    print(f"   Model: {model_path}")
    print(f"   Results: {results_path}")
    print(f"   Tensorboard logs: logs/dqn_monster/{exploration_strategy}/tensorboard")
    print(f"\nTo view training progress:")
    print(f"   tensorboard --logdir=logs/dqn_monster/{exploration_strategy}/tensorboard")
    print(f"\nTo test other exploration strategy:")
    print(f"   python train_dqn_monster.py --exploration {'noisy_networks' if exploration_strategy == 'epsilon_greedy' else 'epsilon_greedy'}")
    
    # Macro Logic Justification
    print("\n" + "=" * 70)
    print("MACRO LOGIC JUSTIFICATION: DQN vs PPO")
    print("=" * 70)
    print("""
1. OFF-POLICY LEARNING:
   - DQN can re-study the 2020-2024 paradox repeatedly via replay buffer
   - PPO is on-policy and discards old data, making it harder to learn from rare events
   - The 2020-2024 period (high valuations + strong growth + Fed tightening) is a rare
     but critical pattern that requires repeated study

2. DISCRETE ACTION SPACE SUPPORT:
   - DQN natively supports discrete actions (6 regimes: Discrete(6))
   - SAC only supports continuous actions (Box), which would require environment changes
   - Our environment uses 6 discrete regime actions (GOLDILOCKS removed - theoretical state
     that never materializes), making DQN the natural choice

3. SAMPLE EFFICIENCY:
   - DQN is more sample-efficient for complex multi-objective reward functions
   - Our reward function has: portfolio returns, diversity, transitions, Monster Growth
     bonuses, ERP penalties, liquidity penalties, etc.
   - DQN's off-policy nature allows it to learn from all historical data, not just
     recent policy rollouts

4. STABILITY:
   - DQN is less sensitive to hyperparameter tuning than PPO
   - PPO's clip range and learning rate require careful tuning
   - DQN's epsilon-greedy exploration is simple but effective

5. REPLAY BUFFER BENEFITS:
   - Large buffer (200k) allows re-studying rare but important patterns
   - The 2020-2024 "Monster Growth" period can be sampled repeatedly
   - PPO discards old data, making it harder to learn from historical paradoxes
    """)


if __name__ == "__main__":
    main()

