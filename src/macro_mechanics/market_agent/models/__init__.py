"""
Neural Network Architectures for Market Agent
==============================================

Contains model architectures for the RL agent including:
    - DuelingDQN: Dueling Deep Q-Network for value/advantage separation
"""

from macro_mechanics.market_agent.models.dueling_dqn import (
    DuelingQNetwork,
    DuelingDQNPolicy,
    DEFAULT_NET_ARCH,
)

__all__ = [
    "DuelingQNetwork",
    "DuelingDQNPolicy",
    "DEFAULT_NET_ARCH",
]
