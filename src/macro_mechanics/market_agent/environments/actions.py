"""
Money Flow Actions for RL Environment

Defines the action space for the money rotation RL agent.
Each action represents a money flow destination (asset allocation strategy).
"""

from enum import IntEnum
from typing import Dict


class MoneyFlowAction(IntEnum):
    """
    8 Money Flow Destinations - where should capital rotate to?
    
    Each action implies a specific asset allocation strategy.
    Includes REDUCE_EXPOSURE for expressing uncertainty.
    """
    GROWTH_RISK_ON = 0      # Max equity, growth tilt (XLK, XLY)
    CYCLICAL_EXPANSION = 1  # Cyclicals + commodities (XLI, XME, Copper)
    DEFENSIVE_ROTATION = 2  # Staples + Utilities + Bonds (XLP, XLU, TLT)
    INFLATION_TRADE = 3     # Commodities, short duration (Oil, Gold, Copper)
    QUALITY_FLIGHT = 4      # Large cap + long bonds (SPY, TLT)
    RISK_APPETITE = 5       # Speculative/crypto tilt (BTC leading)
    CRISIS_HEDGE = 6        # Cash + Gold + long vol
    REDUCE_EXPOSURE = 7     # Cash heavy, minimal risk (uncertainty/choppy market)


# Action -> Asset Weights for reward calculation
# Format: {action: {asset: weight}}
ACTION_ASSET_WEIGHTS: Dict[MoneyFlowAction, Dict[str, float]] = {
    MoneyFlowAction.GROWTH_RISK_ON: {
        'xlk_return': 0.4,    # Tech
        'xly_return': 0.3,    # Consumer Discretionary
        'spy_return': 0.3,    # Broad equity
    },
    MoneyFlowAction.CYCLICAL_EXPANSION: {
        'xli_return': 0.3,    # Industrials
        'xme_return': 0.3,    # Metals & Mining
        'copper_return': 0.2, # Copper
        'spy_return': 0.2,    # Broad equity
    },
    MoneyFlowAction.DEFENSIVE_ROTATION: {
        'xlp_return': 0.3,    # Consumer Staples
        'xlu_return': 0.3,    # Utilities
        'tlt_return': 0.4,    # Long bonds
    },
    MoneyFlowAction.INFLATION_TRADE: {
        'oil_return': 0.3,    # Oil
        'gold_return': 0.3,   # Gold
        'copper_return': 0.2, # Copper
        'xme_return': 0.2,    # Metals & Mining
    },
    MoneyFlowAction.QUALITY_FLIGHT: {
        'spy_return': 0.5,    # Large cap (quality)
        'tlt_return': 0.5,    # Long bonds
    },
    MoneyFlowAction.RISK_APPETITE: {
        'spy_return': 0.4,    # Equity
        'bitcoin_return': 0.4,# Crypto
        'xly_return': 0.2,    # Consumer Discretionary
    },
    MoneyFlowAction.CRISIS_HEDGE: {
        'gold_return': 0.4,   # Gold (safe haven)
        'tlt_return': 0.4,    # Long bonds
        'cash_return': 0.2,   # Cash (0% return, but no drawdown)
    },
    MoneyFlowAction.REDUCE_EXPOSURE: {
        'cash_return': 0.70,  # 70% cash (T-bills, ~0% return but no risk)
        'spy_return': 0.15,   # 15% broad equity (small position)
        'tlt_return': 0.15,   # 15% bonds (small position)
    },
}


# Define action "defensiveness" (higher = more defensive)
# Used for asymmetric transaction costs
ACTION_DEFENSIVENESS: Dict[MoneyFlowAction, float] = {
    MoneyFlowAction.CRISIS_HEDGE: 1.0,
    MoneyFlowAction.REDUCE_EXPOSURE: 0.9,
    MoneyFlowAction.DEFENSIVE_ROTATION: 0.8,
    MoneyFlowAction.QUALITY_FLIGHT: 0.7,
    MoneyFlowAction.INFLATION_TRADE: 0.5,
    MoneyFlowAction.CYCLICAL_EXPANSION: 0.3,
    MoneyFlowAction.GROWTH_RISK_ON: 0.1,
    MoneyFlowAction.RISK_APPETITE: 0.0,
}


# Define compatible action pairs for partial credit in reward
COMPATIBLE_REGIMES: Dict[str, list] = {
    "GROWTH_RISK_ON": ["RISK_APPETITE", "CYCLICAL_EXPANSION"],
    "RISK_APPETITE": ["GROWTH_RISK_ON"],
    "CYCLICAL_EXPANSION": ["GROWTH_RISK_ON", "INFLATION_TRADE"],
    "DEFENSIVE_ROTATION": ["QUALITY_FLIGHT", "CRISIS_HEDGE", "REDUCE_EXPOSURE"],
    "QUALITY_FLIGHT": ["DEFENSIVE_ROTATION", "REDUCE_EXPOSURE"],
    "CRISIS_HEDGE": ["DEFENSIVE_ROTATION", "REDUCE_EXPOSURE"],
    "INFLATION_TRADE": ["CYCLICAL_EXPANSION"],
}

