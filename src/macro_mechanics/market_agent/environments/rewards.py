"""
Reward Functions for Money Rotation Environment

Contains reward computation logic including:
- Rotation classification reward (primary)
- Velocity alignment reward (secondary)
- Adaptive transaction costs
- Reward hardening (anti-risk-aversion)
"""

from typing import Dict, TYPE_CHECKING
import numpy as np

from macro_mechanics.market_agent.environments.actions import (
    MoneyFlowAction,
    ACTION_DEFENSIVENESS,
    COMPATIBLE_REGIMES,
)
from macro_mechanics.market_agent.environments.regime_detection import detect_rotation_regime

if TYPE_CHECKING:
    from macro_mechanics.market_agent.environments.state import MoneyRotationState


def compute_adaptive_transaction_cost(
    action: int,
    last_action: int,
    state: 'MoneyRotationState',
    base_cost_bps: float,
    reward_scaling: float,
) -> float:
    """
    Compute ASYMMETRIC + ADAPTIVE transaction cost.
    
    Asymmetric: Cheap to go defensive, expensive to chase rallies
    Adaptive: When volatility spikes, reduce cost (speed > cost)
    """
    if last_action is None or action == last_action:
        return 0.0
    
    old_def = ACTION_DEFENSIVENESS.get(MoneyFlowAction(last_action), 0.5)
    new_def = ACTION_DEFENSIVENESS.get(MoneyFlowAction(action), 0.5)
    
    # Going MORE defensive = cheap (urgent, protective)
    # Going MORE aggressive = expensive (chasing, FOMO)
    if new_def > old_def:
        direction_mult = 0.5  # 50% cost
    else:
        direction_mult = 1.5  # 150% cost
    
    # Adaptive: Volatility regime matters
    vix_accel = abs(state.vix_acceleration) if hasattr(state, 'vix_acceleration') else 0.0
    
    if vix_accel > 30:
        vol_mult = 0.3  # Crisis: speed > cost
    elif vix_accel > 15:
        vol_mult = 0.6
    elif vix_accel > 5:
        vol_mult = 0.8
    else:
        vol_mult = 1.0
    
    adjusted_cost = base_cost_bps * direction_mult * vol_mult
    return -adjusted_cost / reward_scaling


def compute_rotation_reward(
    action: int,
    state: 'MoneyRotationState',
    future_returns: Dict[str, float],
    last_action: int,
    reward_scaling: float,
    transaction_cost_bps: float,
) -> float:
    """
    ROTATION CLASSIFICATION reward function.
    
    Reward Structure:
    - 70% Rotation match (primary signal)
    - 20% Regime velocity alignment (speed matters)
    - 10% Transaction cost (avoid excessive switching)
    + Reward hardening adjustments
    """
    if not future_returns:
        return 0.0
    
    # =========================================================================
    # DETECT ACTUAL REGIME FROM SECTOR ROTATION
    # =========================================================================
    actual_regime = detect_rotation_regime(future_returns, state)
    
    action_to_regime = {
        MoneyFlowAction.GROWTH_RISK_ON: "GROWTH_RISK_ON",
        MoneyFlowAction.CYCLICAL_EXPANSION: "CYCLICAL_EXPANSION",
        MoneyFlowAction.DEFENSIVE_ROTATION: "DEFENSIVE_ROTATION",
        MoneyFlowAction.INFLATION_TRADE: "INFLATION_TRADE",
        MoneyFlowAction.QUALITY_FLIGHT: "QUALITY_FLIGHT",
        MoneyFlowAction.RISK_APPETITE: "RISK_APPETITE",
        MoneyFlowAction.CRISIS_HEDGE: "CRISIS_HEDGE",
        MoneyFlowAction.REDUCE_EXPOSURE: "REDUCE_EXPOSURE",
    }
    
    predicted_regime = action_to_regime.get(MoneyFlowAction(action), "UNKNOWN")
    
    # =========================================================================
    # ROTATION CLASSIFICATION REWARD (70% weight)
    # =========================================================================
    rotation_reward = 0.0
    
    if predicted_regime == actual_regime:
        rotation_reward = 1.0
    elif actual_regime == "REDUCE_EXPOSURE":
        rotation_reward = 0.2  # No clear rotation: any action acceptable
    else:
        compatible = COMPATIBLE_REGIMES.get(actual_regime, [])
        if predicted_regime in compatible:
            rotation_reward = 0.3  # Partial match
        elif predicted_regime == "REDUCE_EXPOSURE":
            rotation_reward = -0.2  # Cash during clear rotation
        else:
            rotation_reward = -0.5  # Complete mismatch
    
    # =========================================================================
    # REGIME VELOCITY ALIGNMENT (20% weight)
    # =========================================================================
    velocity_reward = 0.0
    vix_accel = state.vix_acceleration if hasattr(state, 'vix_acceleration') else 0.0
    
    # VIX falling fast = risk-on accelerating
    if vix_accel < -10:
        if action in [MoneyFlowAction.GROWTH_RISK_ON, MoneyFlowAction.RISK_APPETITE]:
            velocity_reward = 0.3
        elif action in [MoneyFlowAction.CRISIS_HEDGE, MoneyFlowAction.DEFENSIVE_ROTATION]:
            velocity_reward = -0.2
    
    # VIX rising fast = risk-off accelerating
    elif vix_accel > 15:
        if action in [MoneyFlowAction.CRISIS_HEDGE, MoneyFlowAction.DEFENSIVE_ROTATION, 
                      MoneyFlowAction.REDUCE_EXPOSURE]:
            velocity_reward = 0.3
        elif action in [MoneyFlowAction.GROWTH_RISK_ON, MoneyFlowAction.RISK_APPETITE]:
            velocity_reward = -0.3
    
    # =========================================================================
    # TRANSACTION COST (10% weight)
    # =========================================================================
    transaction_cost = compute_adaptive_transaction_cost(
        action, last_action, state, transaction_cost_bps, reward_scaling
    )
    
    # =========================================================================
    # REWARD HARDENING (Combat risk-aversion)
    # =========================================================================
    hardening_bonus = 0.0
    
    # 1. DOUBLE reward for GROWTH_RISK_ON when conditions are ideal
    if action == MoneyFlowAction.GROWTH_RISK_ON:
        household_debt = getattr(state, 'household_debt_service', 10.0)
        gdp_momentum = getattr(state, 'real_gdp_momentum', 0.0)
        
        if household_debt < 10.0 and gdp_momentum > 2.0:
            hardening_bonus = rotation_reward * 1.0  # Effectively doubles
    
    # 2. PENALIZE REDUCE_EXPOSURE when clearly wrong
    elif action == MoneyFlowAction.REDUCE_EXPOSURE:
        spy_return = future_returns.get('spy_return', 0)
        intraday_rv = getattr(state, 'intraday_rv', 0.0)
        vix = getattr(state, 'vix', 20.0)
        
        # Market up > 0.5% AND calm (low RV or VIX < 15)
        if spy_return > 0.005 and (intraday_rv < 10.0 or vix < 15.0):
            hardening_bonus = -5.0 / reward_scaling  # Opportunity cost penalty
    
    # =========================================================================
    # COMBINE
    # =========================================================================
    reward = (
        0.70 * rotation_reward * reward_scaling +
        0.20 * velocity_reward * reward_scaling +
        0.10 * transaction_cost * reward_scaling +
        hardening_bonus * reward_scaling
    )
    
    reward = np.clip(reward, -75.0, 75.0)
    return float(reward)

