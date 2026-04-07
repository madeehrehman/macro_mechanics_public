"""
Money Rotation RL Environment

Main Gym-compatible environment for training RL agents on market regime detection.
"""

from typing import Dict, Optional, Tuple

import gymnasium as gym
import numpy as np
import pandas as pd
from gymnasium import spaces

from macro_mechanics.market_agent.environments.actions import MoneyFlowAction
from macro_mechanics.market_agent.environments.state import MoneyRotationState
from macro_mechanics.market_agent.environments.rewards import compute_rotation_reward


class MoneyRotationEnvironment(gym.Env):
    """
    Money Rotation RL Environment.
    
    The agent learns to predict WHERE money should flow based on:
    - Sector rotation signals
    - Commodity relationships  
    - Crypto leading indicators
    - Volatility regime
    - Macro context
    
    Reward is based on whether the predicted flow direction was correct.
    """
    
    metadata = {'render_modes': ['human']}
    
    def __init__(
        self,
        market_data: pd.DataFrame,
        lookahead_days: int = 5,
        reward_scaling: float = 100.0,
        transaction_cost_bps: float = 15.0,
    ):
        """
        Initialize Money Rotation Environment.
        
        Args:
            market_data: DataFrame with features and returns
            lookahead_days: Days to look ahead for reward calculation
            reward_scaling: Scale factor for rewards
            transaction_cost_bps: Cost in basis points for switching actions
        """
        super().__init__()
        
        self.market_data = market_data.reset_index(drop=True)
        self.lookahead_days = lookahead_days
        self.reward_scaling = reward_scaling
        self.transaction_cost_bps = transaction_cost_bps
        
        self.state_dim = MoneyRotationState.STATE_DIM
        self.action_space = spaces.Discrete(8)
        
        obs_dim = self.state_dim + 8  # state + one-hot action
        self.observation_space = spaces.Box(
            low=-10.0, high=10.0, shape=(obs_dim,), dtype=np.float32
        )
        
        self.current_idx = 0
        self.max_idx = len(market_data) - lookahead_days - 1
        self.last_action = None
        
        self.episode_rewards = []
        self.action_counts = {a: 0 for a in MoneyFlowAction}
        self.action_switches = 0
    
    def _get_state(self) -> MoneyRotationState:
        """Get current state from market data."""
        row = self.market_data.iloc[self.current_idx]
        return MoneyRotationState.from_dataframe_row(row)
    
    def _get_future_returns(self) -> Dict[str, float]:
        """Get ACTUAL forward returns over lookahead period."""
        if self.current_idx + self.lookahead_days >= len(self.market_data):
            return {}
        
        current_data = self.market_data.iloc[self.current_idx]
        future_data = self.market_data.iloc[self.current_idx + self.lookahead_days]
        
        def calc_return(price_col: str) -> float:
            if price_col not in self.market_data.columns:
                return 0.0
            current_price = current_data.get(price_col, 0.0)
            future_price = future_data.get(price_col, 0.0)
            if pd.isna(current_price) or pd.isna(future_price) or current_price <= 0:
                return 0.0
            return (future_price - current_price) / current_price
        
        def calc_cumulative_return(return_col: str) -> float:
            if return_col not in self.market_data.columns:
                return 0.0
            future_slice = self.market_data.iloc[
                self.current_idx + 1:self.current_idx + self.lookahead_days + 1
            ]
            return future_slice[return_col].sum() if len(future_slice) > 0 else 0.0
        
        returns = {
            'spy_return': calc_cumulative_return('spy_return'),
            'tlt_return': calc_cumulative_return('tlt_return'),
            'xlk_return': calc_return('xlk_price'),
            'xly_return': calc_return('xly_price'),
            'xlp_return': calc_return('xlp_price'),
            'xlu_return': calc_return('xlu_price'),
            'xli_return': calc_return('xli_price'),
            'xme_return': calc_return('xme_price'),
            'xlf_return': calc_return('xlf_price'),
            'rsp_return': calc_return('rsp_price'),
            'gold_return': calc_return('gold_price') if 'gold_price' in self.market_data.columns 
                          else calc_cumulative_return('gold_return'),
            'oil_return': calc_return('oil_price') if 'oil_price' in self.market_data.columns 
                         else calc_cumulative_return('oil_return'),
            'copper_return': calc_return('copper_price') if 'copper_price' in self.market_data.columns 
                            else calc_cumulative_return('copper_return'),
            'bitcoin_return': calc_return('bitcoin_price') if 'bitcoin_price' in self.market_data.columns 
                             else calc_cumulative_return('bitcoin_return'),
            'cash_return': 0.0,
        }
        
        return returns
    
    def _compute_reward(self, action: int, state: MoneyRotationState) -> float:
        """Compute reward for the action."""
        future_returns = self._get_future_returns()
        return compute_rotation_reward(
            action=action,
            state=state,
            future_returns=future_returns,
            last_action=self.last_action,
            reward_scaling=self.reward_scaling,
            transaction_cost_bps=self.transaction_cost_bps,
        )
    
    def _get_observation(self) -> np.ndarray:
        """Get observation: state features + one-hot last action."""
        state = self._get_state()
        state_arr = state.to_array()
        
        action_encoding = np.zeros(8, dtype=np.float32)
        if self.last_action is not None:
            action_encoding[self.last_action] = 1.0
        
        return np.concatenate([state_arr, action_encoding])
    
    def reset(
        self, 
        seed: Optional[int] = None, 
        options: Optional[dict] = None
    ) -> Tuple[np.ndarray, dict]:
        """Reset environment to start of episode."""
        super().reset(seed=seed)
        
        if seed is not None:
            np.random.seed(seed)
        self.current_idx = np.random.randint(0, self.max_idx)
        
        self.last_action = None
        self.episode_rewards = []
        self.action_counts = {a: 0 for a in MoneyFlowAction}
        self.action_switches = 0
        
        return self._get_observation(), {}
    
    def step(self, action: int) -> Tuple[np.ndarray, float, bool, bool, dict]:
        """Take action and return next state, reward, etc."""
        state = self._get_state()
        
        reward = self._compute_reward(action, state)
        self.episode_rewards.append(reward)
        self.action_counts[MoneyFlowAction(action)] += 1
        
        if self.last_action is not None and action != self.last_action:
            self.action_switches += 1
        
        self.current_idx += 1
        self.last_action = action
        
        terminated = self.current_idx >= self.max_idx
        truncated = False
        
        obs = self._get_observation() if not terminated else np.zeros(
            self.observation_space.shape, dtype=np.float32
        )
        
        info = {
            'date': state.date,
            'action_name': MoneyFlowAction(action).name,
            'vix': state.vix,
            'risk_appetite': state.risk_appetite_signal,
            'inflation_signal': state.inflation_signal,
        }
        
        if terminated:
            episode_len = len(self.episode_rewards)
            info['episode_return'] = sum(self.episode_rewards)
            info['action_distribution'] = {
                k.name: v for k, v in self.action_counts.items()
            }
            info['action_switches'] = self.action_switches
            info['switch_rate'] = self.action_switches / max(episode_len - 1, 1)
        
        return obs, reward, terminated, truncated, info
    
    def render(self, mode='human'):
        """Render current state."""
        state = self._get_state()
        print(f"Date: {state.date}")
        print(f"VIX: {state.vix:.1f}, MOVE: {state.move:.1f}")
        print(f"Risk Appetite: {state.risk_appetite_signal:.2f}")
        print(f"Inflation Signal: {state.inflation_signal:.2f}")
        print(f"Last Action: {MoneyFlowAction(self.last_action).name if self.last_action else 'None'}")


def create_money_rotation_environment(
    market_data: pd.DataFrame,
    lookahead_days: int = 5,
    reward_scaling: float = 100.0,
    transaction_cost_bps: float = 15.0,
) -> MoneyRotationEnvironment:
    """Factory function to create Money Rotation Environment."""
    return MoneyRotationEnvironment(
        market_data=market_data,
        lookahead_days=lookahead_days,
        reward_scaling=reward_scaling,
        transaction_cost_bps=transaction_cost_bps,
    )

