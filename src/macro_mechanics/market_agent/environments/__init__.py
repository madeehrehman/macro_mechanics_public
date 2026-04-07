"""
RL Environments for Market Regime Detection
============================================

Contains Gym-compatible environments for training RL agents
on market regime detection and portfolio allocation tasks.
"""

from macro_mechanics.market_agent.environments.actions import (
    MoneyFlowAction,
    ACTION_ASSET_WEIGHTS,
    ACTION_DEFENSIVENESS,
    COMPATIBLE_REGIMES,
)
from macro_mechanics.market_agent.environments.state import (
    MoneyRotationState,
    _get_policy_era,
)
from macro_mechanics.market_agent.environments.regime_detection import (
    detect_rotation_regime,
    RegimeThresholds,
)
from macro_mechanics.market_agent.environments.rewards import (
    compute_rotation_reward,
    compute_adaptive_transaction_cost,
)
from macro_mechanics.market_agent.environments.environment import (
    MoneyRotationEnvironment,
    create_money_rotation_environment,
)

__all__ = [
    # Actions
    "MoneyFlowAction",
    "ACTION_ASSET_WEIGHTS",
    "ACTION_DEFENSIVENESS",
    "COMPATIBLE_REGIMES",
    # State
    "MoneyRotationState",
    "_get_policy_era",
    # Regime Detection
    "detect_rotation_regime",
    "RegimeThresholds",
    # Rewards
    "compute_rotation_reward",
    "compute_adaptive_transaction_cost",
    # Environment
    "MoneyRotationEnvironment",
    "create_money_rotation_environment",
]
