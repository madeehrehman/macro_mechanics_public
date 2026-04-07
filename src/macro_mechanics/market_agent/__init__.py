"""
Market Agent Module
====================

A professional, modular RL-based market regime detection and trading agent.

Structure:
    - environments/  : Gym-compatible RL environments
    - features/      : Feature engineering pipelines  
    - models/        : Neural network architectures (DQN, Transformer)
    - training/      : Training loops, callbacks, and configuration
    - analysis/      : Visualization and evaluation tools

Example Usage:
    ```python
    from macro_mechanics.market_agent import (
        MoneyRotationEnvironment,
        MoneyFlowAction,
        create_money_rotation_environment,
    )
    from macro_mechanics.market_agent.models import DuelingQNetwork, DuelingDQNPolicy
    from macro_mechanics.market_agent.training import (
        LearningInsightsCallback,
        SmartEarlyStopCallback,
        TrainingConfig,
    )
    from macro_mechanics.market_agent.features import WaveletFeatureEngineer
    ```
"""

# Core environment exports
from macro_mechanics.market_agent.environments import (
    MoneyRotationEnvironment,
    MoneyFlowAction,
    MoneyRotationState,
    create_money_rotation_environment,
    ACTION_ASSET_WEIGHTS,
    detect_rotation_regime,
)

# Model exports
from macro_mechanics.market_agent.models import (
    DuelingQNetwork,
    DuelingDQNPolicy,
)

# Training exports
from macro_mechanics.market_agent.training import (
    LearningInsightsCallback,
    SmartEarlyStopCallback,
    TrainingConfig,
)

# Experiment tracking exports
from macro_mechanics.market_agent.tracking import (
    MLflowExperimentTracker,
    TrainingRunConfig,
)

__version__ = "1.0.0"

__all__ = [
    # Core environment
    "MoneyRotationEnvironment",
    "MoneyFlowAction", 
    "MoneyRotationState",
    "create_money_rotation_environment",
    "ACTION_ASSET_WEIGHTS",
    "detect_rotation_regime",
    # Models
    "DuelingQNetwork",
    "DuelingDQNPolicy",
    # Training
    "LearningInsightsCallback",
    "SmartEarlyStopCallback",
    "TrainingConfig",
    # Tracking
    "MLflowExperimentTracker",
    "TrainingRunConfig",
]
