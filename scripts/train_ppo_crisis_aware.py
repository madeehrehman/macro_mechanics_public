"""
Train Crisis-Aware PPO Agent with Hardened Environment

MACRO LOGIC: Transform from bull-market classifier to crisis-aware strategist.

IMPROVEMENTS:
1. Environment Hardening:
   - Sharpe Ratio rewards (risk-adjusted, prevents volatility gambling)
   - Regime flip penalty (15 bps slippage, prevents flickering)
   - NO lookahead bias (rewards use future data, observations don't)

2. Stress Testing Curriculum:
   - Oversample high-volatility periods (2000, 2008, 2020, 2022)
   - Force agent to learn crisis-aware strategies
   - Break 88% 'Risk-On' bias

3. Exploration & Diversity:
   - High entropy coefficient (0.08) for rare regime exploration
   - Adaptive reward shaping for regime diversity
   - Multi-objective rewards (portfolio + diversity + transitions)
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path
import json
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import EvalCallback, CheckpointCallback, BaseCallback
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


class EntropyDecayCallback(BaseCallback):
    """
    STRATEGIC ENHANCEMENT: Technical Guardrail 3 - Entropy Decay.
    
    Decay entropy coefficient from 0.15 to 0.05 over 150k steps.
    This allows high exploration early (to find rare regimes) and then
    fine-tunes the policy as training progresses.
    """
    def __init__(self, initial_ent_coef: float = 0.15, final_ent_coef: float = 0.05, 
                 decay_steps: int = 150000, verbose: int = 0):
        super().__init__(verbose)
        self.initial_ent_coef = initial_ent_coef
        self.final_ent_coef = final_ent_coef
        self.decay_steps = decay_steps
        self.current_step = 0
    
    def _on_step(self) -> bool:
        self.current_step += 1
        
        # Calculate decay progress (0.0 to 1.0)
        if self.current_step <= self.decay_steps:
            progress = self.current_step / self.decay_steps
            # Linear decay
            new_ent_coef = self.initial_ent_coef - (self.initial_ent_coef - self.final_ent_coef) * progress
        else:
            # After decay period, keep at final value
            new_ent_coef = self.final_ent_coef
        
        # Update model's entropy coefficient
        if hasattr(self.model, 'ent_coef'):
            self.model.ent_coef = new_ent_coef
        
        # Log every 10k steps
        if self.current_step % 10000 == 0:
            if self.verbose > 0:
                print(f"   Step {self.current_step:,}: ent_coef = {new_ent_coef:.4f}")
        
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
    print("\n2. Creating HARDENED RL environments...")
    
    # Training environment
    train_env = create_rl_environment_from_data(
        market_data=train_data,
        reward_type=reward_type,
        lookahead_days=lookahead_days,
    )
    train_env = Monitor(train_env, "logs/ppo_crisis_aware/train")
    
    # Validation environment
    val_env = create_rl_environment_from_data(
        market_data=val_data,
        reward_type=reward_type,
        lookahead_days=lookahead_days,
    )
    val_env = Monitor(val_env, "logs/ppo_crisis_aware/val")
    
    print(f"   Training env: {train_env.observation_space}, {train_env.action_space}")
    print(f"   Validation env: {val_env.observation_space}, {val_env.action_space}")
    print(f"   Reward type: {reward_type}")
    print(f"   Lookahead: {lookahead_days} days")
    print(f"\n   HARDENING FEATURES:")
    print(f"   - Sharpe Ratio rewards (risk-adjusted)")
    print(f"   - Regime flip penalty (15 bps slippage)")
    print(f"   - NO lookahead bias (observations use current data only)")
    print(f"   - Multi-objective: 70% portfolio + 20% diversity + 10% transitions")
    
    return train_env, val_env


def train_ppo_agent_crisis_aware(
    train_env,
    val_env,
    total_timesteps: int = 500000,
    learning_rate: float = 5e-5,  # VALUATION TRAP FIX: Lower LR to prevent policy vibration
    n_steps: int = 4096,  # VALUATION TRAP FIX: Longer window to see valuation compression effects
    batch_size: int = 256,  # Increased for multi-objective reward stability
    n_epochs: int = 10,
    gamma: float = 0.99,
    gae_lambda: float = 0.95,
    clip_range: float = 0.2,
    ent_coef: float = 0.08,  # HIGH for crisis regime exploration
    vf_coef: float = 0.5,
):
    """Train crisis-aware PPO agent."""
    print("\n3. Creating crisis-aware PPO agent...")
    
    # ASYMMETRIC ARCHITECTURE: Deep Critic for complexity, lean Actor for stability
    policy_kwargs = dict(
        net_arch=dict(
            pi=[256, 256],              # The Actor (Policy): Lean for stability
            vf=[512, 512, 512, 512]     # The Critic (Value Function): The "Big Brain"
        ),
        activation_fn=torch.nn.ReLU     # High-capacity activation
    )
    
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
        ent_coef=ent_coef,  # HIGH exploration for rare regimes
        vf_coef=vf_coef,
        policy_kwargs=policy_kwargs,  # Larger network architecture
        verbose=1,
        tensorboard_log="logs/ppo_crisis_aware/tensorboard",
        device="cuda" if torch.cuda.is_available() else "cpu",
    )
    
    print(f"   Policy: MlpPolicy")
    print(f"   Network architecture: ASYMMETRIC")
    print(f"     - Actor (Policy): [256, 256] (lean for stability)")
    print(f"     - Critic (Value): [512, 512, 512, 512] (deep for complexity)")
    print(f"     - Activation: ReLU")
    print(f"   Learning rate: {learning_rate}")
    print(f"   Steps per update: {n_steps}")
    print(f"   Batch size: {batch_size} (increased for multi-objective stability)")
    print(f"   Epochs per update: {n_epochs}")
    print(f"   Gamma (discount): {gamma}")
    print(f"   GAE lambda: {gae_lambda}")
    print(f"   Clip range: {clip_range}")
    print(f"   Entropy coefficient: {ent_coef} (decays from 0.15 to 0.05 over 150k steps)")
    print(f"   Device: {model.device}")
    print(f"   Total timesteps: {total_timesteps:,}")
    
    # Create callbacks
    eval_callback = EvalCallback(
        val_env,
        best_model_save_path="data/rl_training/models/ppo_crisis_aware/",
        log_path="logs/ppo_crisis_aware/eval",
        eval_freq=10000,  # Evaluate every 10k steps
        deterministic=True,
        render=False,
    )
    
    checkpoint_callback = CheckpointCallback(
        save_freq=50000,  # Save checkpoint every 50k steps
        save_path="data/rl_training/models/ppo_crisis_aware/checkpoints/",
        name_prefix="ppo_crisis_aware_model",
    )
    
    # STRATEGIC ENHANCEMENT: Entropy decay callback (Technical Guardrail 3)
    entropy_decay_callback = EntropyDecayCallback(
        initial_ent_coef=0.15,
        final_ent_coef=0.05,
        decay_steps=150000,
        verbose=1,
    )
    
    print("\n4. Training crisis-aware PPO agent...")
    print("=" * 70)
    print("CRISIS-AWARE IMPROVEMENTS:")
    print("  1. Environment Hardening:")
    print("     - Sharpe Ratio rewards (prevents volatility gambling)")
    print("     - Regime flip penalty (15 bps, prevents flickering)")
    print("     - NO lookahead bias (observations = current data only)")
    print("  2. Stress Testing Curriculum:")
    print("     - Oversampled high-volatility periods")
    print("     - Crisis years: 2000, 2008, 2020, 2022")
    print("  3. Exploration & Diversity:")
    print("     - High entropy (0.08) for rare regime exploration")
    print("     - Adaptive reward shaping")
    print("     - Multi-objective rewards")
    print("=" * 70)
    print()
    
    # Train
    model.learn(
        total_timesteps=total_timesteps,
        callback=[eval_callback, checkpoint_callback, entropy_decay_callback],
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
    
    # Calculate Regime Entropy (Technical Guardrail 4 - Success Metric)
    total_actions = sum(action_distribution.values())
    regime_entropy = 0.0
    if total_actions > 0:
        import math
        for count in action_distribution.values():
            if count > 0:
                prob = count / total_actions
                regime_entropy -= prob * math.log(prob + 1e-10)
        # Normalize by max entropy (log(7) for 7 regimes)
        max_entropy = math.log(7)
        regime_entropy = regime_entropy / max_entropy if max_entropy > 0 else 0.0
    
    # Check for tail-risk regime representation (CRISIS, INFLATION_SHOCK)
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
        "success": regime_entropy > 0.7 and tail_risk_representation > 0.0,  # Success criteria
    }
    
    print(f"\nEvaluation Results:")
    print(f"  Mean reward: {results['mean_reward']:.3f} ± {results['std_reward']:.3f}")
    print(f"  Reward range: [{results['min_reward']:.3f}, {results['max_reward']:.3f}]")
    print(f"  Mean episode length: {results['mean_length']:.1f}")
    print(f"\n  REGIME ENTROPY (Success Metric): {results['regime_entropy']:.3f}")
    print(f"  Target: > 0.7 (Current: {'✓ PASS' if results['regime_entropy'] > 0.7 else '✗ FAIL'})")
    print(f"  Tail-Risk Representation: {results['tail_risk_representation']:.1%}")
    print(f"  Target: > 0% (Current: {'✓ PASS' if results['tail_risk_representation'] > 0.0 else '✗ FAIL'})")
    print(f"  Overall Success: {'✓ PASS' if results['success'] else '✗ FAIL'}")
    print(f"\nAction distribution:")
    for regime, count in sorted(results['action_distribution'].items(), key=lambda x: x[1], reverse=True):
        pct = results['action_percentages'][regime]
        print(f"  {regime:<20} {count:>4} ({pct:>5.1f}%)")
    
    return results


def main():
    """Main training function."""
    print("=" * 70)
    print("TRAINING CRISIS-AWARE PPO AGENT")
    print("=" * 70)
    print("\nObjective: Transform from bull-market classifier to crisis-aware strategist")
    print("\nImprovements:")
    print("  1. Environment Hardening (Sharpe Ratio, regime flip penalty)")
    print("  2. Stress Testing Curriculum (oversample crisis years)")
    print("  3. High Exploration (ent_coef=0.08 for rare regimes)")
    print("=" * 70)
    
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
    
    # Train agent
    model = train_ppo_agent_crisis_aware(
        train_env=train_env,
        val_env=val_env,
        total_timesteps=500000,
        learning_rate=5e-5,  # VALUATION TRAP FIX: Lower LR to prevent policy vibration
        n_steps=4096,  # VALUATION TRAP FIX: Longer window to see valuation compression effects
        batch_size=256,  # Increased for multi-objective reward stability
        n_epochs=10,
        gamma=0.99,
        gae_lambda=0.95,
        clip_range=0.2,
        ent_coef=0.15,  # STRATEGIC: Start high (0.15), decay to 0.05 over 150k steps
        vf_coef=0.5,
    )
    
    # Save final model
    print("\n6. Saving trained model...")
    model_dir = Path("data/rl_training/models/ppo_crisis_aware")
    model_dir.mkdir(parents=True, exist_ok=True)
    
    model_path = model_dir / "ppo_crisis_aware_final_model"
    model.save(str(model_path))
    print(f"   Model saved to: {model_path}")
    
    # Evaluate
    eval_results = evaluate_agent(model, val_env_base, n_episodes=20)
    
    # Save evaluation results
    results_path = model_dir / "evaluation_results.json"
    with open(results_path, 'w') as f:
        json.dump(eval_results, f, indent=2)
    print(f"   Evaluation results saved to: {results_path}")
    
    # Generate regime entropy report
    print("\n7. Generating regime entropy report...")
    import subprocess
    report_path = model_dir / "regime_entropy_report.json"
    try:
        subprocess.run([
            sys.executable,
            "generate_regime_entropy_report.py",
            "--results", str(results_path),
            "--output", str(report_path),
        ], check=True)
        print(f"   Regime entropy report saved to: {report_path}")
    except Exception as e:
        print(f"   WARNING: Could not generate report: {e}")
    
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
    
    # Check tail-risk coverage
    tail_risk_regimes = ['CRISIS', 'TIGHTENING', 'INFLATION_SHOCK']
    tail_risk_covered = sum(1 for regime in tail_risk_regimes 
                           if eval_results['action_distribution'].get(regime, 0) > 0)
    print(f"  Tail-risk regimes covered: {tail_risk_covered}/{len(tail_risk_regimes)}")
    
    if num_regimes_predicted >= 5 and tail_risk_covered >= 2:
        print("  [SUCCESS] Crisis-aware agent - good diversity and tail-risk coverage!")
    elif num_regimes_predicted >= 3:
        print("  [PARTIAL] Moderate diversity")
    else:
        print("  [NEEDS IMPROVEMENT] Low diversity")
    
    print(f"\n[SUCCESS] Crisis-aware PPO agent trained and saved!")
    print(f"   Model: {model_path}")
    print(f"   Results: {results_path}")
    print(f"   Report: {report_path}")
    print(f"   Tensorboard logs: logs/ppo_crisis_aware/tensorboard")
    print(f"\nTo view training progress:")
    print(f"   tensorboard --logdir=logs/ppo_crisis_aware/tensorboard")
    print(f"\nTo view regime entropy report:")
    print(f"   python generate_regime_entropy_report.py --results {results_path}")


if __name__ == "__main__":
    main()

