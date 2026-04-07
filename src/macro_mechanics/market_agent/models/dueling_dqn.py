"""
Dueling DQN Architecture for Market Regime Detection

Implements the Dueling Q-Network (Wang et al., 2016) which separates
state value estimation from action advantage estimation.

Key insight: Q(s,a) = V(s) + A(s,a) - mean(A(s,:))

This helps the agent understand that:
- REDUCE_EXPOSURE may have high V (safe state value)
- But GROWTH_RISK_ON has higher A (better action advantage) when conditions are right
"""

from typing import List

import torch
import torch.nn as nn
from gymnasium import spaces
from stable_baselines3.dqn.policies import DQNPolicy


class DuelingQNetwork(nn.Module):
    """
    Dueling Q-Network architecture (Wang et al., 2016).
    
    Q(s,a) = V(s) + A(s,a) - mean(A(s,:))
    
    Separates value estimation from advantage estimation:
    - V(s): How good is this state overall?
    - A(s,a): How much better is this action than average?
    """
    
    def __init__(
        self,
        observation_space: spaces.Space,
        action_space: spaces.Discrete,
        features_dim: int = 256,
        net_arch: List[int] = None,
    ):
        """
        Initialize Dueling Q-Network.
        
        Args:
            observation_space: Environment observation space
            action_space: Environment action space (discrete)
            features_dim: Unused (kept for compatibility)
            net_arch: List of hidden layer dimensions
        """
        super().__init__()
        
        if net_arch is None:
            net_arch = [2048, 1024, 1024, 512, 512, 256]
        
        self.n_actions = action_space.n
        obs_dim = observation_space.shape[0]
        
        # Shared feature layers
        layers = []
        in_dim = obs_dim
        for out_dim in net_arch[:-1]:
            layers.extend([
                nn.Linear(in_dim, out_dim),
                nn.SiLU(),  # Swish activation
                nn.LayerNorm(out_dim),  # Layer normalization for stability
            ])
            in_dim = out_dim
        self.shared_net = nn.Sequential(*layers)
        
        # Value stream: V(s) - how good is this state?
        self.value_stream = nn.Sequential(
            nn.Linear(in_dim, net_arch[-1]),
            nn.SiLU(),
            nn.Linear(net_arch[-1], 1),
        )
        
        # Advantage stream: A(s,a) - how good is each action?
        self.advantage_stream = nn.Sequential(
            nn.Linear(in_dim, net_arch[-1]),
            nn.SiLU(),
            nn.Linear(net_arch[-1], self.n_actions),
        )
    
    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        """
        Forward pass through the network.
        
        Args:
            obs: Observation tensor of shape (batch, obs_dim)
            
        Returns:
            Q-values tensor of shape (batch, n_actions)
        """
        features = self.shared_net(obs)
        
        value = self.value_stream(features)
        advantage = self.advantage_stream(features)
        
        # Q = V + (A - mean(A))
        q_values = value + (advantage - advantage.mean(dim=1, keepdim=True))
        
        return q_values
    
    def set_training_mode(self, mode: bool) -> None:
        """Set training mode for the network (required by SB3)."""
        self.train(mode)
    
    def _predict(self, obs: torch.Tensor, deterministic: bool = True) -> torch.Tensor:
        """
        Get the action from an observation (required by SB3 DQN).
        
        Args:
            obs: Observation tensor
            deterministic: Whether to use deterministic action selection
            
        Returns:
            Action tensor (argmax of Q-values)
        """
        q_values = self.forward(obs)
        return q_values.argmax(dim=1)


class DuelingDQNPolicy(DQNPolicy):
    """
    Custom DQN Policy using Dueling architecture.
    
    Wraps DuelingQNetwork to be compatible with stable_baselines3.
    """
    
    def __init__(self, *args, **kwargs):
        """
        Initialize policy with optional custom network architecture.
        
        Args:
            dueling_net_arch: Custom hidden layer dimensions
            *args, **kwargs: Passed to parent DQNPolicy
        """
        self.dueling_net_arch = kwargs.pop('dueling_net_arch', [2048, 1024, 1024, 512, 512, 256])
        super().__init__(*args, **kwargs)
    
    def make_q_net(self) -> DuelingQNetwork:
        """Create the Dueling Q-Network."""
        return DuelingQNetwork(
            self.observation_space,
            self.action_space,
            net_arch=self.dueling_net_arch,
        )


# Default network architecture for market regime detection
DEFAULT_NET_ARCH = [2048, 1024, 1024, 512, 512, 256]

