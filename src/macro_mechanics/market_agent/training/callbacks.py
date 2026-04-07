"""
Training Callbacks for Market Agent

Custom callbacks for monitoring training progress and implementing
intelligent early stopping.
"""

import json
from pathlib import Path
from typing import Dict, Optional, TYPE_CHECKING

import numpy as np
import torch
from stable_baselines3.common.callbacks import BaseCallback

from macro_mechanics.market_agent.environments.actions import MoneyFlowAction

if TYPE_CHECKING:
    from macro_mechanics.market_agent.tracking import MLflowExperimentTracker


class LearningInsightsCallback(BaseCallback):
    """
    Comprehensive callback to log what the agent has learned.
    
    Tracks:
    - Action distribution (what actions are taken)
    - Q-value distribution (what the agent "thinks" about each action)
    - Per-action performance (actual rewards achieved per action)
    - Action switches (trading frequency)
    
    Saves learning history to JSON for post-training analysis.
    Optionally logs to MLflow if a tracker is provided.
    """
    
    def __init__(
        self, 
        log_freq: int = 10000, 
        verbose: int = 0, 
        log_path: str = "logs/money_rotation",
        mlflow_tracker: "MLflowExperimentTracker" = None,
    ):
        super().__init__(verbose)
        self.log_freq = log_freq
        self.log_path = Path(log_path)
        self.mlflow_tracker = mlflow_tracker
        self.n_actions = 8
        self.action_counts = {i: 0 for i in range(self.n_actions)}
        self.action_rewards = {i: [] for i in range(self.n_actions)}
        self.action_switches = 0
        self.last_action = None
        self.q_value_history = []
        self.learning_history = []
        self._last_obs = None
        
    def _on_step(self) -> bool:
        # Track actions and rewards
        if self.locals.get('actions') is not None:
            for action in self.locals['actions']:
                action_int = int(action)
                self.action_counts[action_int] += 1
                
                if self.last_action is not None and action_int != self.last_action:
                    self.action_switches += 1
                self.last_action = action_int
        
        if self.locals.get('rewards') is not None and self.locals.get('actions') is not None:
            for action, reward in zip(self.locals['actions'], self.locals['rewards']):
                self.action_rewards[int(action)].append(reward)
        
        if self.num_timesteps % self.log_freq == 0 and self.num_timesteps > 0:
            self._log_insights()
            self._reset_tracking()
        
        return True
    
    def _log_insights(self):
        """Log comprehensive learning insights."""
        total = sum(self.action_counts.values())
        if total == 0:
            return
            
        print(f"\n{'='*70}")
        print(f"   LEARNING INSIGHTS @ Step {self.num_timesteps:,}")
        print(f"{'='*70}")
        
        print(f"\n   ACTION DISTRIBUTION & PERFORMANCE:")
        print(f"   {'Action':<22} {'Freq':>7} {'Avg Reward':>12} {'Learned?':<10}")
        print(f"   {'-'*55}")
        
        action_insights = []
        for action_id in range(self.n_actions):
            count = self.action_counts[action_id]
            pct = count / total * 100
            rewards = self.action_rewards[action_id]
            avg_reward = np.mean(rewards) if rewards else 0.0
            
            if len(rewards) > 10 and avg_reward > 0:
                learned = "YES"
            elif len(rewards) > 10 and avg_reward < -10:
                learned = "AVOID"
            elif count < total * 0.02:
                learned = "RARE"
            else:
                learned = "MIXED"
            
            name = MoneyFlowAction(action_id).name
            print(f"   {name:<22} {pct:>5.1f}% {avg_reward:>+10.2f}   {learned}")
            
            action_insights.append({
                'action': name,
                'freq': pct,
                'avg_reward': avg_reward,
                'learned': learned
            })
        
        switch_rate = self.action_switches / total * 100 if total > 0 else 0
        print(f"\n   TRADING BEHAVIOR:")
        print(f"      Switch Rate: {switch_rate:.1f}% (lower = more conviction)")
        
        # Q-value logging
        try:
            if hasattr(self.model, 'q_net') and self._last_obs is not None:
                with torch.no_grad():
                    obs_tensor = torch.FloatTensor(self._last_obs).to(self.model.device)
                    q_values = self.model.q_net(obs_tensor).cpu().numpy().flatten()
                    
                    print(f"\n   Q-VALUES (Agent's Action Preferences):")
                    sorted_actions = np.argsort(q_values)[::-1]
                    for rank, action_id in enumerate(sorted_actions):
                        name = MoneyFlowAction(action_id).name
                        q = q_values[action_id]
                        marker = "<- PREFERRED" if rank == 0 else ""
                        print(f"      {rank+1}. {name:<22} Q={q:>8.2f} {marker}")
        except Exception:
            pass
        
        # Warning for action collapse
        max_pct = max(self.action_counts[i] / total * 100 for i in range(self.n_actions))
        if max_pct > 70:
            dominant = max(self.action_counts.items(), key=lambda x: x[1])[0]
            print(f"\n   WARNING: ACTION COLLAPSE: {MoneyFlowAction(dominant).name} at {max_pct:.1f}%")
        
        if self.locals.get('new_obs') is not None:
            self._last_obs = self.locals['new_obs']
        
        print(f"{'='*70}\n")
        
        # Save to learning history
        try:
            q_values_dict = {}
            if hasattr(self.model, 'q_net') and self._last_obs is not None:
                with torch.no_grad():
                    obs_tensor = torch.FloatTensor(self._last_obs).to(self.model.device)
                    q_vals = self.model.q_net(obs_tensor).cpu().numpy().flatten()
                    for i, q in enumerate(q_vals):
                        q_values_dict[MoneyFlowAction(i).name] = float(q)
            
            snapshot = {
                'timestep': self.num_timesteps,
                'actions': action_insights,
                'switch_rate': switch_rate,
                'q_values': q_values_dict,
            }
            self.learning_history.append(snapshot)
            self._save_learning_history()
            
            # Log to MLflow if tracker is available
            if self.mlflow_tracker:
                # Log action distribution
                action_names = {i: MoneyFlowAction(i).name for i in range(self.n_actions)}
                self.mlflow_tracker.log_action_distribution(
                    action_counts=self.action_counts.copy(),
                    action_names=action_names,
                    step=self.num_timesteps,
                )
                
                # Log switch rate and rewards
                metrics = {"switch_rate": switch_rate}
                for insight in action_insights:
                    metrics[f"reward_{insight['action']}"] = insight['avg_reward']
                self.mlflow_tracker.log_metrics(metrics, step=self.num_timesteps)
                
        except Exception:
            pass
    
    def _save_learning_history(self):
        """Save learning history to JSON file."""
        try:
            self.log_path.mkdir(parents=True, exist_ok=True)
            history_path = self.log_path / "learning_history.json"
            with open(history_path, 'w') as f:
                json.dump(self.learning_history, f, indent=2)
        except Exception:
            pass
    
    def _reset_tracking(self):
        """Reset tracking for next period."""
        self.action_counts = {i: 0 for i in range(self.n_actions)}
        self.action_rewards = {i: [] for i in range(self.n_actions)}
        self.action_switches = 0
        self.last_action = None


class SmartEarlyStopCallback(BaseCallback):
    """
    Intelligent early stopping that detects multiple failure modes.
    
    STOP CONDITIONS:
    1. CONVERGED: Reward plateaued with low variance (success!)
    2. ACTION_COLLAPSE: Single action dominates (>80%)
    3. NO_LEARNING: Reward stuck at initial level after warmup
    4. DEGRADATION: Consistent downward reward trend
    5. UNSTABLE: High variance with no improvement trend
    6. OVERFITTING: Too many data passes
    """
    
    def __init__(
        self,
        eval_env,
        eval_freq: int = 5_000,
        n_eval_episodes: int = 3,
        patience: int = 8,
        min_delta: float = 0.5,
        min_timesteps: int = 30_000,
        collapse_threshold: float = 0.80,
        degradation_window: int = 4,
        training_days: int = 1500,
        max_data_passes: int = 20,
        verbose: int = 1,
    ):
        super().__init__(verbose)
        self.eval_env = eval_env
        self.eval_freq = eval_freq
        self.n_eval_episodes = n_eval_episodes
        self.patience = patience
        self.min_delta = min_delta
        self.min_timesteps = min_timesteps
        self.collapse_threshold = collapse_threshold
        self.degradation_window = degradation_window
        self.training_days = training_days
        self.max_data_passes = max_data_passes
        
        self.best_mean_reward = -np.inf
        self.initial_mean_reward = None
        self.no_improvement_count = 0
        self.reward_history = []
        self.action_history = []
        self.best_reward_step = 0
        self.n_actions = 8
        
        self.termination_reason = None
        self.termination_details = {}
    
    def _on_step(self) -> bool:
        if self.num_timesteps % self.eval_freq != 0:
            return True
        
        # Run evaluation
        episode_rewards_per_step = []
        action_counts = {i: 0 for i in range(self.n_actions)}
        total_actions = 0
        
        for _ in range(self.n_eval_episodes):
            obs, info = self.eval_env.reset()
            done = False
            episode_reward = 0.0
            episode_steps = 0
            while not done:
                action, _ = self.model.predict(obs, deterministic=True)
                action_int = int(action)
                action_counts[action_int] += 1
                total_actions += 1
                obs, reward, terminated, truncated, info = self.eval_env.step(action)
                done = terminated or truncated
                episode_reward += reward
                episode_steps += 1
            mean_reward_per_step = episode_reward / max(episode_steps, 1)
            episode_rewards_per_step.append(mean_reward_per_step)
        
        mean_reward = np.mean(episode_rewards_per_step)
        std_reward = np.std(episode_rewards_per_step)
        self.reward_history.append(mean_reward)
        
        if self.initial_mean_reward is None:
            self.initial_mean_reward = mean_reward
        
        action_dist = {k: v / total_actions for k, v in action_counts.items()}
        max_action_pct = max(action_dist.values())
        dominant_action = max(action_counts.items(), key=lambda x: x[1])[0]
        self.action_history.append({
            'dist': action_dist, 
            'max_pct': max_action_pct, 
            'dominant': MoneyFlowAction(dominant_action).name
        })
        
        improved = False
        if mean_reward > self.best_mean_reward + self.min_delta:
            self.best_mean_reward = mean_reward
            self.best_reward_step = self.num_timesteps
            self.no_improvement_count = 0
            improved = True
        else:
            self.no_improvement_count += 1
        
        if self.verbose:
            status = "NEW BEST" if improved else f"No improve: {self.no_improvement_count}/{self.patience}"
            print(f"\n   Step {self.num_timesteps:,}: Reward={mean_reward:+.2f} (±{std_reward:.2f}) | "
                  f"Top: {MoneyFlowAction(dominant_action).name} ({max_action_pct*100:.0f}%) | {status}")
        
        if self.num_timesteps < self.min_timesteps:
            return True
        
        # Check failure modes
        
        # 1. ACTION COLLAPSE
        if max_action_pct >= self.collapse_threshold:
            if len(self.action_history) >= 3:
                recent_max = [h['max_pct'] for h in self.action_history[-3:]]
                if all(m >= self.collapse_threshold for m in recent_max):
                    self._terminate("ACTION_COLLAPSE", {
                        'dominant_action': MoneyFlowAction(dominant_action).name,
                        'dominance_pct': max_action_pct * 100,
                    })
                    return False
        
        # 2. CONVERGED
        if self.no_improvement_count >= self.patience:
            if len(self.reward_history) >= self.patience:
                recent_std = np.std(self.reward_history[-self.patience:])
                if recent_std < 1.0:
                    self._terminate("CONVERGED", {
                        'final_reward': mean_reward,
                        'best_reward': self.best_mean_reward,
                        'reward_std': recent_std,
                        'steps': self.num_timesteps,
                    })
                    return False
        
        # 3. NO_LEARNING
        if self.num_timesteps >= self.min_timesteps * 2:
            improvement = self.best_mean_reward - self.initial_mean_reward
            if improvement < self.min_delta:
                self._terminate("NO_LEARNING", {
                    'initial_reward': self.initial_mean_reward,
                    'current_reward': mean_reward,
                    'improvement': improvement,
                })
                return False
        
        # 4. DEGRADATION
        if len(self.reward_history) >= self.degradation_window:
            recent = self.reward_history[-self.degradation_window:]
            trend = [recent[i] - recent[i-1] for i in range(1, len(recent))]
            if all(t < 0 for t in trend) and sum(trend) < -5:
                self._terminate("DEGRADATION", {
                    'start_reward': recent[0],
                    'end_reward': recent[-1],
                    'total_drop': sum(trend),
                })
                return False
        
        # 5. UNSTABLE
        if self.no_improvement_count >= self.patience * 2:
            if len(self.reward_history) >= self.patience * 2:
                recent_std = np.std(self.reward_history[-self.patience*2:])
                recent_mean = np.mean(self.reward_history[-self.patience*2:])
                cv = recent_std / abs(recent_mean) if recent_mean != 0 else float('inf')
                if cv > 0.5:
                    self._terminate("UNSTABLE", {
                        'mean_reward': recent_mean,
                        'std_reward': recent_std,
                        'cv': cv,
                    })
                    return False
        
        return True
    
    def _terminate(self, reason: str, details: Dict):
        """Record termination and save report."""
        self.termination_reason = reason
        self.termination_details = details
        self._save_termination_report()
        
        print("\n" + "=" * 70)
        print(f"   TRAINING TERMINATED: {reason}")
        print("=" * 70)
        for k, v in details.items():
            print(f"   {k}: {v}")
        print("=" * 70)
    
    def _save_termination_report(self):
        """Save termination report to JSON."""
        try:
            report = {
                'reason': self.termination_reason,
                'details': self.termination_details,
                'reward_history': self.reward_history,
                'action_history': self.action_history,
            }
            report_path = Path("logs/money_rotation/termination_report.json")
            report_path.parent.mkdir(parents=True, exist_ok=True)
            with open(report_path, 'w') as f:
                json.dump(report, f, indent=2)
        except Exception:
            pass

