"""
Training Infrastructure for Market Agent
=========================================

Contains training loops, callbacks, and configuration for
training RL agents on market regime detection.
"""

from macro_mechanics.market_agent.training.callbacks import (
    LearningInsightsCallback,
    SmartEarlyStopCallback,
)
from macro_mechanics.market_agent.training.config import (
    TrainingConfig,
    StressWeightConfig,
)

__all__ = [
    "LearningInsightsCallback",
    "SmartEarlyStopCallback",
    "TrainingConfig",
    "StressWeightConfig",
]
