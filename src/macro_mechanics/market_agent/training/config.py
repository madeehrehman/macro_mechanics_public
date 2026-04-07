"""
Training Configuration for Market Agent

Contains hyperparameters and configuration dataclasses for training.
"""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class TrainingConfig:
    """
    Configuration for RL agent training.
    
    Default values are tuned for market regime detection.
    """
    
    # =========================================================================
    # Training Duration
    # =========================================================================
    total_timesteps: int = 500_000
    learning_starts: int = 100_000  # Wait before updating (see diverse data)
    
    # =========================================================================
    # DQN Hyperparameters
    # =========================================================================
    learning_rate: float = 1e-4
    buffer_size: int = 1_000_000  # Large buffer for PER
    batch_size: int = 256
    gamma: float = 0.99
    tau: float = 0.005  # Soft update coefficient
    target_update_interval: int = 2000
    
    # Exploration
    exploration_fraction: float = 0.5  # Fraction of training with exploration
    exploration_initial_eps: float = 1.0
    exploration_final_eps: float = 0.05
    
    # Gradient clipping
    max_grad_norm: float = 0.5
    
    # =========================================================================
    # Network Architecture
    # =========================================================================
    net_arch: List[int] = field(default_factory=lambda: [2048, 1024, 1024, 512, 512, 256])
    
    # =========================================================================
    # Environment
    # =========================================================================
    lookahead_days: int = 5
    transaction_cost_bps: float = 15.0
    reward_scaling: float = 100.0
    
    # =========================================================================
    # Evaluation
    # =========================================================================
    eval_freq: int = 10_000
    n_eval_episodes: int = 5
    
    # =========================================================================
    # Early Stopping
    # =========================================================================
    patience: int = 15
    min_timesteps: int = 300_000
    collapse_threshold: float = 0.80
    
    # =========================================================================
    # Data
    # =========================================================================
    val_start_year: int = 2023  # Validation data starts here
    train_start_year: int = 2005
    
    # =========================================================================
    # Logging
    # =========================================================================
    log_path: str = "logs/money_rotation"
    model_path: str = "models/money_rotation"
    tensorboard_log: str = "logs/money_rotation"
    
    # =========================================================================
    # Device
    # =========================================================================
    device: str = "auto"  # "cuda", "cpu", or "auto"


@dataclass
class StressWeightConfig:
    """
    Configuration for stress period weighting in replay buffer.
    
    Stress periods are weighted higher to ensure the agent learns
    from crisis scenarios.
    """
    
    # Weight multiplier for stress periods
    stress_weight: float = 10.0
    
    # Stress periods (year ranges)
    stress_periods: List[tuple] = field(default_factory=lambda: [
        (1998, 1998),  # LTCM crisis
        (2000, 2002),  # Dot-com crash
        (2007, 2009),  # GFC
        (2020, 2020),  # COVID crash
        (2022, 2022),  # Fed tightening
    ])
    
    def is_stress_period(self, year: int) -> bool:
        """Check if a year falls in a stress period."""
        for start, end in self.stress_periods:
            if start <= year <= end:
                return True
        return False
    
    def get_weight(self, year: int) -> float:
        """Get the sample weight for a given year."""
        return self.stress_weight if self.is_stress_period(year) else 1.0

