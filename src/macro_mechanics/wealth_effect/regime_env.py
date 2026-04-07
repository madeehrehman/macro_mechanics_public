"""
Market Regime RL Environment

Gymnasium-compatible environment for regime classification.
The agent observes market state + Fed sentiment and predicts regime.

State Space (20+ features):
- Market: MOVE, VIX, yields, spreads, correlations
- Fed: Hawkish score, rate direction, inflation concern
- Momentum: Price changes, regime persistence

Action Space (8 regimes):
- 0: CRISIS
- 1: STAGFLATION  
- 2: INFLATION_SHOCK
- 3: TIGHTENING
- 4: EASING
- 5: RISK_OFF
- 6: RISK_ON
- 7: GOLDILOCKS

Reward Function:
- Correct regime: +1.0
- Wrong regime (adjacent): -0.3
- Wrong regime (opposite): -1.0
- Regime flip penalty: -0.2 (prevents jitter)
"""

import numpy as np
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import IntEnum
import gymnasium as gym
from gymnasium import spaces
from loguru import logger


class RegimeAction(IntEnum):
    """Regime classification actions."""
    CRISIS = 0
    STAGFLATION = 1
    INFLATION_SHOCK = 2
    TIGHTENING = 3
    EASING = 4
    RISK_OFF = 5
    RISK_ON = 6
    GOLDILOCKS = 7


# Regime adjacency matrix (1 = adjacent, can transition easily)
REGIME_ADJACENCY = {
    RegimeAction.CRISIS: [RegimeAction.RISK_OFF, RegimeAction.EASING],
    RegimeAction.STAGFLATION: [RegimeAction.INFLATION_SHOCK, RegimeAction.TIGHTENING],
    RegimeAction.INFLATION_SHOCK: [RegimeAction.STAGFLATION, RegimeAction.TIGHTENING],
    RegimeAction.TIGHTENING: [RegimeAction.INFLATION_SHOCK, RegimeAction.RISK_OFF],
    RegimeAction.EASING: [RegimeAction.CRISIS, RegimeAction.GOLDILOCKS, RegimeAction.RISK_ON],
    RegimeAction.RISK_OFF: [RegimeAction.CRISIS, RegimeAction.TIGHTENING],
    RegimeAction.RISK_ON: [RegimeAction.GOLDILOCKS, RegimeAction.EASING],
    RegimeAction.GOLDILOCKS: [RegimeAction.RISK_ON, RegimeAction.EASING],
}

# Opposite regimes (high penalty for confusion)
REGIME_OPPOSITES = {
    RegimeAction.CRISIS: RegimeAction.GOLDILOCKS,
    RegimeAction.GOLDILOCKS: RegimeAction.CRISIS,
    RegimeAction.TIGHTENING: RegimeAction.EASING,
    RegimeAction.EASING: RegimeAction.TIGHTENING,
    RegimeAction.RISK_ON: RegimeAction.RISK_OFF,
    RegimeAction.RISK_OFF: RegimeAction.RISK_ON,
    RegimeAction.INFLATION_SHOCK: RegimeAction.GOLDILOCKS,
    RegimeAction.STAGFLATION: RegimeAction.GOLDILOCKS,
}


@dataclass
class MarketState:
    """Market state at a point in time."""
    date: date
    
    # Market indicators (normalized 0-1)
    move_percentile: float = 0.5
    vix_percentile: float = 0.5
    move_vix_ratio: float = 1.0
    
    # Yields and spreads
    fed_funds: float = 0.0
    yield_2y: float = 0.0
    yield_10y: float = 0.0
    curve_10y2y: float = 0.0
    real_rate: float = 0.0
    
    # Inflation
    cpi_yoy: float = 0.0
    cpi_momentum: float = 0.0
    
    # Correlations
    spy_tlt_corr: float = 0.0
    
    # Fed sentiment (from NLP)
    fed_hawkish_score: float = 0.0
    fed_rate_direction: float = 0.0
    fed_inflation_concern: float = 0.0
    
    # Momentum
    vix_acceleration: float = 0.0
    curve_slope_change: float = 0.0
    
    # Ground truth (if available)
    true_regime: Optional[int] = None
    
    def to_array(self) -> np.ndarray:
        """Convert to numpy array for RL."""
        return np.array([
            self.move_percentile,
            self.vix_percentile,
            self.move_vix_ratio,
            self.fed_funds / 10.0,  # Normalize
            self.yield_2y / 10.0,
            self.yield_10y / 10.0,
            self.curve_10y2y / 5.0,  # Typically -2 to +3
            self.real_rate / 5.0,
            self.cpi_yoy / 10.0,
            self.cpi_momentum,
            self.spy_tlt_corr,
            self.fed_hawkish_score,
            self.fed_rate_direction,
            self.fed_inflation_concern,
            self.vix_acceleration,
            self.curve_slope_change,
        ], dtype=np.float32)


class MarketRegimeEnv(gym.Env):
    """
    Gymnasium environment for market regime classification.
    
    The agent observes market state and predicts the current regime.
    Rewards are based on classification accuracy and regime stability.
    """
    
    metadata = {"render_modes": ["human"]}
    
    def __init__(
        self,
        states: List[MarketState],
        window_size: int = 20,
        regime_persistence_bonus: float = 0.1,
        render_mode: Optional[str] = None,
    ):
        """
        Initialize the environment.
        
        Args:
            states: List of MarketState objects (chronological)
            window_size: Number of past states to include in observation
            regime_persistence_bonus: Bonus for maintaining regime
        """
        super().__init__()
        
        self.states = states
        self.window_size = window_size
        self.regime_persistence_bonus = regime_persistence_bonus
        self.render_mode = render_mode
        
        # State dimension
        self.state_dim = 16  # From MarketState.to_array()
        
        # Action and observation spaces
        self.action_space = spaces.Discrete(8)
        
        # Observation: current state + regime history encoding
        obs_dim = self.state_dim + 8  # state features + one-hot last regime
        self.observation_space = spaces.Box(
            low=-10.0, high=10.0, shape=(obs_dim,), dtype=np.float32
        )
        
        # Episode state
        self.current_idx = 0
        self.last_action = None
        self.episode_rewards = []
        self.episode_actions = []
        
    def _get_observation(self) -> np.ndarray:
        """Get current observation."""
        state = self.states[self.current_idx]
        state_array = state.to_array()
        
        # Add one-hot encoding of last action
        last_action_onehot = np.zeros(8, dtype=np.float32)
        if self.last_action is not None:
            last_action_onehot[self.last_action] = 1.0
        
        return np.concatenate([state_array, last_action_onehot])
    
    def _compute_reward(self, action: int) -> float:
        """Compute reward for action."""
        state = self.states[self.current_idx]
        reward = 0.0
        
        # If we have ground truth, reward accuracy
        if state.true_regime is not None:
            true = state.true_regime
            
            if action == true:
                reward = 1.0
            elif RegimeAction(true) in REGIME_ADJACENCY.get(RegimeAction(action), []):
                reward = -0.3  # Adjacent regime - small penalty
            elif REGIME_OPPOSITES.get(RegimeAction(action)) == RegimeAction(true):
                reward = -1.0  # Opposite regime - large penalty
            else:
                reward = -0.5  # Other wrong regime
        
        # Regime persistence bonus (prevent jitter)
        if self.last_action is not None:
            if action == self.last_action:
                reward += self.regime_persistence_bonus
            else:
                reward -= 0.1  # Small penalty for regime change
        
        return reward
    
    def reset(
        self, 
        seed: Optional[int] = None,
        options: Optional[Dict] = None,
    ) -> Tuple[np.ndarray, Dict]:
        """Reset environment to start of episode."""
        super().reset(seed=seed)
        
        # Start at beginning (or random point)
        if options and "start_idx" in options:
            self.current_idx = options["start_idx"]
        else:
            self.current_idx = 0
        
        self.last_action = None
        self.episode_rewards = []
        self.episode_actions = []
        
        return self._get_observation(), {}
    
    def step(self, action: int) -> Tuple[np.ndarray, float, bool, bool, Dict]:
        """
        Take a step in the environment.
        
        Args:
            action: Regime classification (0-7)
            
        Returns:
            observation, reward, terminated, truncated, info
        """
        # Compute reward
        reward = self._compute_reward(action)
        self.episode_rewards.append(reward)
        self.episode_actions.append(action)
        
        # Store last action
        self.last_action = action
        
        # Move to next state
        self.current_idx += 1
        
        # Check if done
        terminated = self.current_idx >= len(self.states)
        truncated = False
        
        # Get next observation
        if not terminated:
            obs = self._get_observation()
        else:
            obs = np.zeros(self.observation_space.shape, dtype=np.float32)
        
        # Info
        info = {
            "date": self.states[self.current_idx - 1].date,
            "action": action,
            "action_name": RegimeAction(action).name,
            "true_regime": self.states[self.current_idx - 1].true_regime,
        }
        
        return obs, reward, terminated, truncated, info
    
    def render(self):
        """Render current state."""
        if self.render_mode != "human":
            return
        
        if self.current_idx > 0:
            state = self.states[self.current_idx - 1]
            action = self.episode_actions[-1] if self.episode_actions else None
            
            print(f"Date: {state.date}")
            print(f"  VIX: {state.vix_percentile:.2f}, MOVE: {state.move_percentile:.2f}")
            print(f"  Fed Hawkish: {state.fed_hawkish_score:.2f}")
            if action is not None:
                print(f"  Predicted: {RegimeAction(action).name}")
            if state.true_regime is not None:
                print(f"  True: {RegimeAction(state.true_regime).name}")


def create_env_from_data(
    feature_df,
    ground_truth: Optional[Dict[date, int]] = None,
) -> MarketRegimeEnv:
    """
    Create environment from feature DataFrame.
    
    Args:
        feature_df: DataFrame with features (from RegimeFeatureEngineer)
        ground_truth: Optional dict mapping date -> regime int
        
    Returns:
        MarketRegimeEnv instance
    """
    states = []
    
    for _, row in feature_df.iterrows():
        row_date = row.get('Date')
        if hasattr(row_date, 'date'):
            row_date = row_date.date()
        
        state = MarketState(
            date=row_date,
            move_percentile=row.get('move_percentile', 0.5),
            vix_percentile=row.get('vix_percentile', 0.5),
            move_vix_ratio=row.get('move_vix_ratio', 1.0),
            fed_funds=row.get('fed_funds', 0.0),
            yield_2y=row.get('yield_2y', 0.0),
            yield_10y=row.get('yield_10y', 0.0),
            curve_10y2y=row.get('curve_10y2y', 0.0),
            real_rate=row.get('real_rate', 0.0),
            cpi_yoy=row.get('cpi_yoy', 0.0),
            cpi_momentum=row.get('cpi_momentum', 0.0),
            spy_tlt_corr=row.get('spy_tlt_corr', 0.0),
            fed_hawkish_score=row.get('fed_hawkish_score', 0.0),
            fed_rate_direction=row.get('fed_rate_direction', 0.0),
            fed_inflation_concern=row.get('fed_inflation_concern', 0.0),
            vix_acceleration=row.get('vix_acceleration', 0.0),
            curve_slope_change=row.get('curve_slope_change', 0.0),
            true_regime=ground_truth.get(row_date) if ground_truth else None,
        )
        states.append(state)
    
    return MarketRegimeEnv(states)


# =============================================================================
# Demo
# =============================================================================

if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    
    print("=" * 60)
    print("MARKET REGIME RL ENVIRONMENT")
    print("=" * 60)
    
    # Create dummy states for testing
    dummy_states = []
    for i in range(100):
        state = MarketState(
            date=date(2020, 1, 1) + timedelta(days=i),
            move_percentile=0.3 + 0.4 * np.sin(i / 10),
            vix_percentile=0.4 + 0.3 * np.sin(i / 8),
            fed_funds=0.25 if i < 50 else 2.0,
            cpi_yoy=2.0 + 3.0 * (i / 100),
            true_regime=RegimeAction.EASING.value if i < 50 else RegimeAction.TIGHTENING.value,
        )
        dummy_states.append(state)
    
    # Create environment
    env = MarketRegimeEnv(dummy_states, render_mode="human")
    
    print(f"\nState space: {env.observation_space}")
    print(f"Action space: {env.action_space}")
    print(f"Actions: {[r.name for r in RegimeAction]}")
    
    # Run a few steps
    print("\n" + "-" * 40)
    print("Running 5 steps with random actions...")
    print("-" * 40)
    
    obs, info = env.reset()
    for _ in range(5):
        action = env.action_space.sample()
        obs, reward, done, trunc, info = env.step(action)
        print(f"\n{info['date']}: {info['action_name']} -> reward={reward:.2f}")
        if done:
            break
    
    print("\n" + "=" * 60)
    print("Environment ready for training!")
    print("=" * 60)

