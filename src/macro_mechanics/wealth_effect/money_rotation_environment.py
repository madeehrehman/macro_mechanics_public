"""
Money Rotation RL Environment
=============================

DEPRECATED: This module has been moved to macro_mechanics.market_agent

This file provides backwards compatibility. Import from the new location:

    from macro_mechanics.market_agent import (
        MoneyRotationEnvironment,
        MoneyFlowAction,
        MoneyRotationState,
        create_money_rotation_environment,
    )
"""

import warnings

# Re-export from new location for backwards compatibility
from macro_mechanics.market_agent.environments import (
    MoneyRotationEnvironment,
    MoneyFlowAction,
    MoneyRotationState,
    create_money_rotation_environment,
    ACTION_ASSET_WEIGHTS,
    detect_rotation_regime,
)

# Also export the signal computation function
def compute_rotation_signals(df):
    """
    Compute composite rotation signals from raw features.
    
    DEPRECATED: This function is kept for backwards compatibility.
    """
    import pandas as pd
    import numpy as np
    
    df = df.copy()
    
    # Risk Appetite Signal
    if all(c in df.columns for c in ['consumer_strength_zscore_252d', 'tech_dominance_zscore_252d', 'defensive_tilt_zscore_252d']):
        df['risk_appetite_signal'] = (
            df['consumer_strength_zscore_252d'] +
            df['tech_dominance_zscore_252d'] -
            df['defensive_tilt_zscore_252d']
        ) / 3.0
    
    # Inflation Signal
    if all(c in df.columns for c in ['oil_velocity_zscore', 'copper_velocity_zscore', 'gold_velocity_zscore']):
        df['inflation_signal'] = (
            df['oil_velocity_zscore'] +
            df['copper_velocity_zscore'] +
            df['gold_velocity_zscore']
        ) / 3.0
    
    # Stagflation Signal
    if all(c in df.columns for c in ['gold_velocity_zscore', 'copper_velocity_zscore']):
        df['stagflation_signal'] = df['gold_velocity_zscore'] - df['copper_velocity_zscore']
    
    # Breadth Signal
    if all(c in df.columns for c in ['rsp_momentum_20d', 'spy_return']):
        df['breadth_signal'] = df['rsp_momentum_20d'] - df['spy_return'] * 100
    
    # Quality Rotation Signal
    if all(c in df.columns for c in ['defensive_tilt_zscore_252d', 'financial_stress_zscore_252d']):
        df['quality_rotation_signal'] = (
            df['defensive_tilt_zscore_252d'] - 
            df['financial_stress_zscore_252d']
        ) / 2.0
    
    # Rotation Momentum
    if 'risk_appetite_signal' in df.columns:
        df['rotation_momentum'] = df['risk_appetite_signal'].diff(5)
    
    # Daily returns from prices
    price_cols = {
        'xlk_price': 'xlk_return',
        'xly_price': 'xly_return', 
        'xlp_price': 'xlp_return',
        'xlu_price': 'xlu_return',
        'xli_price': 'xli_return',
        'xme_price': 'xme_return',
        'xlf_price': 'xlf_return',
        'rsp_price': 'rsp_return',
        'gold_price': 'gold_return',
        'oil_price': 'oil_return',
        'copper_price': 'copper_return',
        'bitcoin_price': 'bitcoin_return',
    }
    
    for price_col, return_col in price_cols.items():
        if price_col in df.columns and return_col not in df.columns:
            df[return_col] = df[price_col].pct_change(1)
            df[return_col] = df[return_col].fillna(0.0)
    
    # Regime velocity features
    if 'vix' in df.columns:
        df['vix_1d_change'] = df['vix'].pct_change(1) * 100
        df['vix_1d_change'] = df['vix_1d_change'].fillna(0.0)
    
    if 'move_index' in df.columns:
        df['move_1d_change'] = df['move_index'].pct_change(1) * 100
        df['move_1d_change'] = df['move_1d_change'].fillna(0.0)
    
    if 'spy_return' in df.columns:
        df['spy_1d_return'] = df['spy_return']
    
    if all(c in df.columns for c in ['vix_1d_change', 'spy_1d_return']):
        df['regime_velocity'] = (
            df['vix_1d_change'].abs() / 10.0 +
            df['spy_1d_return'].abs() * 50.0
        ) / 2.0
        vix_up = df['vix_1d_change'] > 0
        spy_down = df['spy_1d_return'] < 0
        df.loc[vix_up & spy_down, 'regime_velocity'] *= 1
        df.loc[~vix_up & ~spy_down, 'regime_velocity'] *= -1
        df['regime_velocity'] = df['regime_velocity'].fillna(0.0)
    
    if 'risk_appetite_signal' in df.columns:
        df['risk_appetite_acceleration'] = df['risk_appetite_signal'].diff(1)
        df['risk_appetite_acceleration'] = df['risk_appetite_acceleration'].fillna(0.0)
    
    return df


__all__ = [
    "MoneyRotationEnvironment",
    "MoneyFlowAction",
    "MoneyRotationState",
    "create_money_rotation_environment",
    "ACTION_ASSET_WEIGHTS",
    "detect_rotation_regime",
    "compute_rotation_signals",
]
