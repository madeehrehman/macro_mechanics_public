"""
Money Rotation RL Environment for Tactical Asset Allocation

PHILOSOPHY: Instead of predicting abstract "regimes," predict WHERE money is flowing.
Money rotation is the leading indicator of regime change.

KEY INSIGHT: 
- Sector relationships (XLY/XLP, XLK/SPY, XLU/SPY) signal risk appetite
- Commodity relationships (Copper vs Gold) signal growth vs inflation
- Crypto (Bitcoin) is a leading indicator of risk appetite
- Breadth (RSP vs SPY) signals quality of rallies

ACTION SPACE (8 Money Flow Destinations):
0. GROWTH_RISK_ON    - Tech + Consumer Discretionary (XLK, XLY)
1. CYCLICAL_EXPANSION - Industrials + Materials + Commodities (XLI, XME, Copper)
2. DEFENSIVE_ROTATION - Staples + Utilities + Bonds (XLP, XLU, TLT)
3. INFLATION_TRADE    - Commodities (Oil, Gold, Copper), Short Duration
4. QUALITY_FLIGHT     - Large Cap + Long Bonds (SPY, TLT)
5. RISK_APPETITE      - Speculative/Crypto tilt (BTC leading)
6. CRISIS_HEDGE       - Cash + Gold + Long Volatility
7. REDUCE_EXPOSURE    - Cash heavy, minimal equity (express uncertainty)

REWARD STRUCTURE (Simplified, Rotation-Based):
1. PRIMARY (70%): Did the action's asset class outperform?
2. SECONDARY (20%): Was the rotation direction correct?
3. TERTIARY (10%): Risk-adjusted (Sharpe bonus)
"""

from dataclasses import dataclass
from datetime import date
from enum import IntEnum
from typing import Dict, Optional, Tuple

import gymnasium as gym
import numpy as np
import pandas as pd
from gymnasium import spaces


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
ACTION_ASSET_WEIGHTS = {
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


def _get_policy_era(date_val) -> int:
    """
    Determine Policy Era for a given date.
    
    Era 0: Pre-GFC (before 2008) - Normal monetary policy
    Era 1: QE Era (2008-2020) - Zero rates + QE
    Era 2: Monster Fiscal Era (2020+) - Massive fiscal + monetary
    
    This helps the agent understand that different eras have different dynamics.
    """
    if date_val is None:
        return 2  # Default to current era
    
    try:
        if hasattr(date_val, 'year'):
            year = date_val.year
        else:
            year = pd.Timestamp(date_val).year
        
        if year < 2008:
            return 0  # Pre-GFC
        elif year < 2020:
            return 1  # QE Era
        else:
            return 2  # Monster Fiscal Era
    except:
        return 2  # Default to current era


@dataclass
class MoneyRotationState:
    """
    State representation for Money Rotation environment.
    
    Groups features by their role in money rotation decisions:
    1. Risk Appetite Signals (sector rotation)
    2. Inflation Signals (commodity relationships)
    3. Quality/Breadth Signals (market internals)
    4. Volatility Regime (VIX, MOVE, term structure)
    5. Macro Context (Fed, yields, liquidity)
    """
    date: Optional[date] = None
    
    # =========================================================================
    # RISK APPETITE SIGNALS (Sector Rotation)
    # =========================================================================
    consumer_strength_zscore: float = 0.0    # XLY/XLP ratio Z-score (>0 = risk-on)
    tech_dominance_zscore: float = 0.0       # XLK/SPY ratio Z-score (>0 = growth)
    financial_stress_zscore: float = 0.0     # XLF/SPY ratio Z-score (<0 = stress)
    defensive_tilt_zscore: float = 0.0       # XLU/SPY ratio Z-score (>0 = defensive)
    
    # Individual sector momentums
    xly_momentum: float = 0.0   # Consumer Discretionary
    xlp_momentum: float = 0.0   # Consumer Staples
    xlk_momentum: float = 0.0   # Technology
    xlf_momentum: float = 0.0   # Financials
    xlu_momentum: float = 0.0   # Utilities
    xli_momentum: float = 0.0   # Industrials
    xme_momentum: float = 0.0   # Metals & Mining
    rsp_momentum: float = 0.0   # Equal-weight S&P (breadth)
    
    # Composite rotation signals
    risk_appetite_signal: float = 0.0        # Composite risk appetite
    rotation_momentum: float = 0.0           # Speed of rotation
    
    # =========================================================================
    # INFLATION SIGNALS (Commodity Relationships)
    # =========================================================================
    oil_velocity_zscore: float = 0.0
    gold_velocity_zscore: float = 0.0
    copper_velocity_zscore: float = 0.0
    
    oil_zscore_50d: float = 0.0
    gold_zscore_50d: float = 0.0
    copper_zscore_50d: float = 0.0
    
    # Composite inflation signals
    inflation_signal: float = 0.0            # (Oil + Copper + Gold) / 3
    stagflation_signal: float = 0.0          # Gold up, Copper down
    
    # =========================================================================
    # CRYPTO/RISK APPETITE LEADING INDICATOR
    # =========================================================================
    bitcoin_velocity_zscore: float = 0.0
    bitcoin_zscore_50d: float = 0.0
    bitcoin_rsi: float = 50.0                # RSI 0-100
    bitcoin_spy_divergence: float = 0.0      # BTC momentum - SPY momentum
    
    # =========================================================================
    # QUALITY/BREADTH SIGNALS
    # =========================================================================
    breadth_signal: float = 0.0              # RSP momentum - SPY momentum
    quality_rotation: float = 0.0            # XLF weak + XLU strong = quality flight
    
    # =========================================================================
    # VOLATILITY REGIME
    # =========================================================================
    vix: float = 15.0
    move: float = 80.0
    vxv_vix_ratio: float = 1.0               # Term structure (<1 = inversion)
    skew_index: float = 100.0                # Tail risk
    vix_acceleration: float = 0.0
    
    # =========================================================================
    # REGIME VELOCITY (Fast-moving market detection)
    # =========================================================================
    vix_1d_change: float = 0.0               # VIX change in last day (%)
    move_1d_change: float = 0.0              # MOVE change in last day (%)
    spy_1d_return: float = 0.0               # SPY return yesterday (%)
    regime_velocity: float = 0.0             # Composite: how fast is regime shifting
    risk_appetite_acceleration: float = 0.0  # Change in risk appetite signal
    
    # =========================================================================
    # MACRO CONTEXT (Research-validated indicators)
    # =========================================================================
    fed_funds: float = 0.0
    curve_10y2y: float = 0.0
    curve_10y3m: float = 0.0                 # NY Fed preferred recession predictor
    yield_10y: float = 2.0                   # 10Y nominal yield
    yield_2y: float = 2.0                    # 2Y nominal yield
    real_yield_10y: float = 0.0              # 10Y TIPS or calculated: Nominal - CPI
    cpi_yoy: float = 0.0
    net_liquidity: float = 5.0               # Trillions
    net_liquidity_roc: float = 0.0           # 4-week rate of change
    fed_hawkish_score: float = 0.5
    hy_spread: float = 4.0                   # High yield spread (HYG-TLT proxy)
    
    # =========================================================================
    # INTRADAY & ERA FEATURES
    # =========================================================================
    intraday_rv: float = 0.0                 # Realized Variance (intraday volatility)
    morn_to_close_roc: float = 0.0           # Morning to close rate of change
    vwap_relative: float = 0.0               # VWAP relative to price (>1 = above VWAP)
    policy_era: int = 2                      # 0=Pre-GFC, 1=QE-Era, 2=Monster-Fiscal
    
    # =========================================================================
    # REWARD HARDENING INPUTS
    # =========================================================================
    household_debt_service: float = 10.0     # Household Debt Service Ratio (% of income)
    real_gdp_momentum: float = 2.0           # Real GDP YoY growth (%)
    
    # =========================================================================
    # WAVELET DECOMPOSITION FEATURES (Multi-scale temporal analysis)
    # =========================================================================
    # VIX decomposition - volatility regime detection
    vix_wavelet_trend_energy: float = 0.25    # Energy in trend vs cycles
    vix_wavelet_trend_direction: float = 0.0  # Trend up (+1) or down (-1)
    vix_wavelet_noise_ratio: float = 0.5      # Choppy (high) vs clean (low)
    vix_regime_change_signal: float = 0.0     # Cross-scale activity spike
    
    # SPY decomposition - market regime detection
    spy_wavelet_trend_energy: float = 0.25
    spy_wavelet_trend_direction: float = 0.0
    spy_wavelet_noise_ratio: float = 0.5
    spy_regime_change_signal: float = 0.0
    
    # MOVE decomposition - bond stress regime
    move_wavelet_trend_energy: float = 0.25
    move_wavelet_trend_direction: float = 0.0
    move_regime_change_signal: float = 0.0
    
    # Yield curve decomposition - rate regime
    curve_wavelet_trend_direction: float = 0.0
    curve_wavelet_trend_strength: float = 0.0
    curve_regime_change_signal: float = 0.0
    
    # =========================================================================
    # INTRADAY WAVELET FEATURES (5-min bar decomposition)
    # =========================================================================
    # SPY intraday - sub-hourly regime detection
    spy_intraday_trend_energy: float = 0.25
    spy_intraday_noise_ratio: float = 0.5
    spy_intraday_regime_change: float = 0.0
    spy_morning_trend: float = 0.0           # -1 down, 0 flat, +1 up
    spy_afternoon_trend: float = 0.0
    spy_closing_acceleration: float = 0.0    # Last 30 min momentum
    
    # VIX intraday - volatility micro-structure
    vix_intraday_trend_energy: float = 0.25
    vix_intraday_noise_ratio: float = 0.5
    vix_intraday_regime_change: float = 0.0
    vix_morning_trend: float = 0.0
    vix_afternoon_trend: float = 0.0
    
    # TLT intraday - bond micro-structure
    tlt_intraday_regime_change: float = 0.0
    
    # XLK intraday - tech as leading indicator
    xlk_intraday_regime_change: float = 0.0
    xlk_morning_trend: float = 0.0
    
    # =========================================================================
    # ASSET RETURNS (for reward calculation)
    # =========================================================================
    spy_return: float = 0.0
    tlt_return: float = 0.0
    xlk_return: float = 0.0
    xly_return: float = 0.0
    xlp_return: float = 0.0
    xlu_return: float = 0.0
    xli_return: float = 0.0
    xme_return: float = 0.0
    xlf_return: float = 0.0
    gold_return: float = 0.0
    oil_return: float = 0.0
    copper_return: float = 0.0
    bitcoin_return: float = 0.0
    
    def to_array(self) -> np.ndarray:
        """
        Convert state to numpy array for RL with feature-specific scaling.
        
        Feature Groups:
        1. Risk Appetite (14 features): 4 Z-scores + 8 momenta + 2 signals
        2. Inflation (8 features): 3 velocities + 3 Z-scores + 2 signals
        3. Crypto (4 features): velocity + Z-score + RSI + divergence
        4. Breadth (2 features): breadth signal + quality rotation
        5. Volatility (5 features): VIX + MOVE + ratio + skew + accel
        6. Regime Velocity (5 features): 1d changes + velocity + accel
        7. Macro (11 features): fed + curves + yields + real_yield + CPI + 
                                liquidity + roc + hawkish + hy_spread
        8. Intraday & Era (4 features): RV + morning_close + VWAP + policy_era
        9. Reward Hardening (2 features): debt_service + gdp_momentum
        10. Wavelet (14 features): VIX(4) + SPY(4) + MOVE(3) + Curve(3)
        11. Intraday Wavelet (14 features): SPY(6) + VIX(5) + TLT(1) + XLK(2)
        
        Total: 83 features (+ 8 one-hot action = 91 observation dim)
        """
        # Helper for soft clipping
        def clip(v, lo, hi):
            return max(lo, min(hi, v))
        
        arr = np.array([
            # RISK APPETITE SIGNALS (12 features)
            self.consumer_strength_zscore,      # Z-score, typically [-3, +3]
            self.tech_dominance_zscore,
            self.financial_stress_zscore,
            self.defensive_tilt_zscore,
            self.xly_momentum / 20.0,           # Momentum %, /20 for scaling
            self.xlp_momentum / 20.0,
            self.xlk_momentum / 20.0,
            self.xlf_momentum / 20.0,
            self.xlu_momentum / 20.0,
            self.xli_momentum / 20.0,
            self.xme_momentum / 20.0,
            self.rsp_momentum / 20.0,
            
            # Composite signals (2 features)
            self.risk_appetite_signal,          # Already normalized
            self.rotation_momentum / 10.0,
            
            # INFLATION SIGNALS (8 features)
            self.oil_velocity_zscore,
            self.gold_velocity_zscore,
            self.copper_velocity_zscore,
            self.oil_zscore_50d / 3.0,
            self.gold_zscore_50d / 3.0,
            self.copper_zscore_50d / 3.0,
            self.inflation_signal,              # Already normalized
            self.stagflation_signal,            # Already normalized
            
            # CRYPTO (4 features)
            self.bitcoin_velocity_zscore,
            self.bitcoin_zscore_50d / 3.0,
            self.bitcoin_rsi / 100.0,           # 0-1 scale
            self.bitcoin_spy_divergence / 20.0,
            
            # BREADTH (2 features)
            self.breadth_signal / 10.0,
            self.quality_rotation,
            
            # VOLATILITY REGIME (5 features)
            self.vix / 10.0,                    # VIX scaled
            self.move / 20.0,                   # MOVE scaled
            self.vxv_vix_ratio,                 # Already ~0.8-1.2
            (self.skew_index - 100) / 30.0,     # Centered at 100
            clip(self.vix_acceleration, -60, 60) / 30.0,
            
            # REGIME VELOCITY (5 features) - How fast is market changing
            clip(self.vix_1d_change, -30, 30) / 15.0,           # VIX 1d change
            clip(self.move_1d_change, -20, 20) / 10.0,          # MOVE 1d change
            clip(self.spy_1d_return * 100, -5, 5) / 2.5,        # SPY 1d return (%)
            clip(self.regime_velocity, -3, 3),                   # Composite velocity
            clip(self.risk_appetite_acceleration, -2, 2),        # Risk appetite accel
            
            # MACRO CONTEXT (11 features) - Research-validated indicators
            self.fed_funds / 6.0,                         # Fed funds rate
            self.curve_10y2y / 3.0,                       # Yield curve 10Y-2Y
            clip(self.curve_10y3m, -3, 4) / 2.0,          # NY Fed recession predictor
            self.yield_10y / 6.0,                         # 10Y nominal yield
            self.yield_2y / 6.0,                          # 2Y nominal yield
            clip(self.real_yield_10y, -7, 6) / 5.0,       # Real yield (critical!)
            self.cpi_yoy / 10.0,                          # CPI YoY
            (self.net_liquidity - 5.0) / 2.0,             # Net liquidity level
            clip(self.net_liquidity_roc, -15, 20) / 10.0, # Liquidity velocity
            self.fed_hawkish_score,                       # Fed stance 0-1
            clip(self.hy_spread - 4.0, -2, 8) / 4.0,      # HY spread (centered at 4%)
            
            # INTRADAY & ERA (4 features)
            clip(self.intraday_rv, 0, 50) / 25.0,         # Realized variance (intraday vol)
            clip(self.morn_to_close_roc, -5, 5) / 2.5,    # Morning to close momentum
            clip(self.vwap_relative - 1.0, -0.1, 0.1) * 10, # VWAP relative (centered at 1)
            self.policy_era / 2.0,                        # Era: 0=Pre-GFC, 1=QE, 2=Fiscal
            
            # REWARD HARDENING INPUTS (2 features)
            clip(self.household_debt_service, 5, 15) / 10.0,  # Debt service ratio
            clip(self.real_gdp_momentum, -5, 10) / 5.0,       # Real GDP momentum
            
            # WAVELET FEATURES (14 features) - Multi-scale temporal analysis (daily)
            # VIX decomposition (4 features)
            self.vix_wavelet_trend_energy,                    # 0-1 range (energy fraction)
            self.vix_wavelet_trend_direction,                 # -1 to +1
            self.vix_wavelet_noise_ratio,                     # 0-1 range
            self.vix_regime_change_signal,                    # 0-1 range
            
            # SPY decomposition (4 features)
            self.spy_wavelet_trend_energy,
            self.spy_wavelet_trend_direction,
            self.spy_wavelet_noise_ratio,
            self.spy_regime_change_signal,
            
            # MOVE decomposition (3 features)
            self.move_wavelet_trend_energy,
            self.move_wavelet_trend_direction,
            self.move_regime_change_signal,
            
            # Yield curve decomposition (3 features)
            self.curve_wavelet_trend_direction,
            clip(self.curve_wavelet_trend_strength, 0, 5) / 5.0,  # Normalize strength
            self.curve_regime_change_signal,
            
            # INTRADAY WAVELET FEATURES (15 features) - Sub-hourly patterns from 5-min bars
            # SPY intraday (6 features)
            self.spy_intraday_trend_energy,                   # 0-1 range
            self.spy_intraday_noise_ratio,                    # 0-1 range
            self.spy_intraday_regime_change,                  # 0-1 range
            self.spy_morning_trend,                           # -1, 0, +1
            self.spy_afternoon_trend,                         # -1, 0, +1
            clip(self.spy_closing_acceleration, -5, 5) / 5.0, # Normalize to [-1, 1]
            
            # VIX intraday (5 features)
            self.vix_intraday_trend_energy,
            self.vix_intraday_noise_ratio,
            self.vix_intraday_regime_change,
            self.vix_morning_trend,
            self.vix_afternoon_trend,
            
            # TLT intraday (1 feature)
            self.tlt_intraday_regime_change,
            
            # XLK intraday (2 features) - tech as leading indicator
            self.xlk_intraday_regime_change,
            self.xlk_morning_trend,
        ], dtype=np.float32)
        
        # Safety: replace NaN/Inf and clip
        arr = np.nan_to_num(arr, nan=0.0, posinf=5.0, neginf=-5.0)
        arr = np.clip(arr, -10.0, 10.0)
        return arr
    
    @classmethod
    def from_dataframe_row(cls, row: pd.Series) -> 'MoneyRotationState':
        """Create state from feature DataFrame row."""
        def safe_get(key, default=0.0):
            val = row.get(key, default)
            if pd.isna(val):
                return default
            return float(val)
        
        # Compute composite signals
        consumer_z = safe_get('consumer_strength_zscore_252d', 0.0)
        tech_z = safe_get('tech_dominance_zscore_252d', 0.0)
        financial_z = safe_get('financial_stress_zscore_252d', 0.0)
        defensive_z = safe_get('defensive_tilt_zscore_252d', 0.0)
        
        # Risk appetite = (consumer + tech - defensive) / 3
        risk_appetite = (consumer_z + tech_z - defensive_z) / 3.0
        
        # Inflation signal = (oil + copper + gold velocity) / 3
        oil_vel = safe_get('oil_velocity_zscore', 0.0)
        copper_vel = safe_get('copper_velocity_zscore', 0.0)
        gold_vel = safe_get('gold_velocity_zscore', 0.0)
        inflation_sig = (oil_vel + copper_vel + gold_vel) / 3.0
        
        # Stagflation = gold rising + copper falling
        stagflation_sig = gold_vel - copper_vel
        
        # Breadth = RSP - SPY momentum
        rsp_mom = safe_get('rsp_momentum_20d', 0.0)
        spy_return = safe_get('spy_return', 0.0)
        breadth = rsp_mom - spy_return * 100  # Convert to %
        
        # Quality rotation = defensive strong + financials weak
        quality_rot = (defensive_z - financial_z) / 2.0
        
        return cls(
            date=row.get('date', None),
            
            # Risk appetite signals
            consumer_strength_zscore=consumer_z,
            tech_dominance_zscore=tech_z,
            financial_stress_zscore=financial_z,
            defensive_tilt_zscore=defensive_z,
            xly_momentum=safe_get('xly_momentum_20d', 0.0),
            xlp_momentum=safe_get('xlp_momentum_20d', 0.0),
            xlk_momentum=safe_get('xlk_momentum_20d', 0.0),
            xlf_momentum=safe_get('xlf_momentum_20d', 0.0),
            xlu_momentum=safe_get('xlu_momentum_20d', 0.0),
            xli_momentum=safe_get('xli_momentum_20d', 0.0),
            xme_momentum=safe_get('xme_momentum_20d', 0.0),
            rsp_momentum=rsp_mom,
            risk_appetite_signal=risk_appetite,
            rotation_momentum=0.0,  # Computed from state changes
            
            # Inflation signals
            oil_velocity_zscore=oil_vel,
            gold_velocity_zscore=gold_vel,
            copper_velocity_zscore=copper_vel,
            oil_zscore_50d=safe_get('oil_zscore_50d', 0.0),
            gold_zscore_50d=safe_get('gold_zscore_50d', 0.0),
            copper_zscore_50d=safe_get('copper_zscore_50d', 0.0),
            inflation_signal=inflation_sig,
            stagflation_signal=stagflation_sig,
            
            # Crypto
            bitcoin_velocity_zscore=safe_get('bitcoin_velocity_zscore', 0.0),
            bitcoin_zscore_50d=safe_get('bitcoin_zscore_50d', 0.0),
            bitcoin_rsi=safe_get('bitcoin_rsi_14d', 50.0),
            bitcoin_spy_divergence=safe_get('bitcoin_spy_divergence', 0.0),
            
            # Breadth
            breadth_signal=breadth,
            quality_rotation=quality_rot,
            
            # Volatility
            vix=safe_get('vix', 15.0),
            move=safe_get('move_index', 80.0),
            vxv_vix_ratio=safe_get('vxv_vix_ratio', 1.0),
            skew_index=safe_get('skew_index', 100.0),
            vix_acceleration=safe_get('vix_acceleration', 0.0),
            
            # Regime Velocity (computed or from data)
            vix_1d_change=safe_get('vix_1d_change', 0.0),
            move_1d_change=safe_get('move_1d_change', 0.0),
            spy_1d_return=safe_get('spy_1d_return', spy_return),  # Use current if not available
            regime_velocity=safe_get('regime_velocity', 0.0),
            risk_appetite_acceleration=safe_get('risk_appetite_acceleration', 0.0),
            
            # Macro (research-validated indicators)
            fed_funds=safe_get('fed_funds', 0.0),
            curve_10y2y=safe_get('curve_10y2y', 0.0),
            curve_10y3m=safe_get('curve_10y3m', safe_get('curve_10y2y', 0.0)),  # Fallback to 10y2y
            yield_10y=safe_get('yield_10y', 2.0),
            yield_2y=safe_get('yield_2y', 2.0),
            real_yield_10y=safe_get('real_yield_10y', 
                                    safe_get('yield_10y', 2.0) - safe_get('cpi_yoy', 2.0)),
            cpi_yoy=safe_get('cpi_yoy', 0.0),
            net_liquidity=safe_get('net_liquidity', 5.0),
            net_liquidity_roc=safe_get('net_liquidity_4w_roc', 0.0),
            fed_hawkish_score=safe_get('fed_hawkish_score', 0.5),
            hy_spread=safe_get('hy_spread', 4.0),
            
            # Intraday & Era features
            intraday_rv=safe_get('intraday_rv', 0.0),
            morn_to_close_roc=safe_get('morn_to_close_roc', 0.0),
            vwap_relative=safe_get('vwap_relative', 1.0),
            policy_era=_get_policy_era(row.get('date', None)),
            
            # Reward hardening inputs
            household_debt_service=safe_get('household_debt_service_ratio', 10.0),
            real_gdp_momentum=safe_get('real_gdp_momentum', 2.0),
            
            # Asset returns (for reward)
            spy_return=safe_get('spy_return', 0.0),
            tlt_return=safe_get('tlt_return', 0.0),
            xlk_return=safe_get('xlk_momentum_20d', 0.0) / 100.0,  # Approx return
            xly_return=safe_get('xly_momentum_20d', 0.0) / 100.0,
            xlp_return=safe_get('xlp_momentum_20d', 0.0) / 100.0,
            xlu_return=safe_get('xlu_momentum_20d', 0.0) / 100.0,
            xli_return=safe_get('xli_momentum_20d', 0.0) / 100.0,
            xme_return=safe_get('xme_momentum_20d', 0.0) / 100.0,
            xlf_return=safe_get('xlf_momentum_20d', 0.0) / 100.0,
            gold_return=safe_get('gold_momentum_20d', 0.0) / 100.0,
            oil_return=safe_get('oil_momentum_20d', 0.0) / 100.0,
            copper_return=safe_get('copper_momentum_20d', 0.0) / 100.0,
            bitcoin_return=safe_get('bitcoin_momentum_20d', 0.0) / 100.0,
            
            # WAVELET FEATURES (from wavelet_features.py pipeline - daily multi-scale)
            # VIX decomposition
            vix_wavelet_trend_energy=safe_get('vix_wavelet_trend_energy', 0.25),
            vix_wavelet_trend_direction=safe_get('vix_wavelet_trend_direction', 0.0),
            vix_wavelet_noise_ratio=safe_get('vix_wavelet_noise_ratio', 0.5),
            vix_regime_change_signal=safe_get('vix_regime_change_signal', 0.0),
            
            # SPY decomposition
            spy_wavelet_trend_energy=safe_get('spy_wavelet_trend_energy', 0.25),
            spy_wavelet_trend_direction=safe_get('spy_wavelet_trend_direction', 0.0),
            spy_wavelet_noise_ratio=safe_get('spy_wavelet_noise_ratio', 0.5),
            spy_regime_change_signal=safe_get('spy_regime_change_signal', 0.0),
            
            # MOVE decomposition
            move_wavelet_trend_energy=safe_get('move_wavelet_trend_energy', 0.25),
            move_wavelet_trend_direction=safe_get('move_wavelet_trend_direction', 0.0),
            move_regime_change_signal=safe_get('move_regime_change_signal', 0.0),
            
            # Yield curve decomposition
            curve_wavelet_trend_direction=safe_get('curve_10y2y_wavelet_trend_direction', 0.0),
            curve_wavelet_trend_strength=safe_get('curve_10y2y_wavelet_trend_strength', 0.0),
            curve_regime_change_signal=safe_get('curve_10y2y_regime_change_signal', 0.0),
            
            # INTRADAY WAVELET FEATURES (from intraday_wavelet_features.py - 5-min bars)
            # SPY intraday
            spy_intraday_trend_energy=safe_get('spy_intraday_trend_energy', 0.25),
            spy_intraday_noise_ratio=safe_get('spy_intraday_noise_ratio', 0.5),
            spy_intraday_regime_change=safe_get('spy_intraday_regime_change', 0.0),
            spy_morning_trend=safe_get('spy_morning_trend', 0.0),
            spy_afternoon_trend=safe_get('spy_afternoon_trend', 0.0),
            spy_closing_acceleration=safe_get('spy_closing_acceleration', 0.0),
            
            # VIX intraday
            vix_intraday_trend_energy=safe_get('vix_intraday_trend_energy', 0.25),
            vix_intraday_noise_ratio=safe_get('vix_intraday_noise_ratio', 0.5),
            vix_intraday_regime_change=safe_get('vix_intraday_regime_change', 0.0),
            vix_morning_trend=safe_get('vix_morning_trend', 0.0),
            vix_afternoon_trend=safe_get('vix_afternoon_trend', 0.0),
            
            # TLT intraday
            tlt_intraday_regime_change=safe_get('tlt_intraday_regime_change', 0.0),
            
            # XLK intraday
            xlk_intraday_regime_change=safe_get('xlk_intraday_regime_change', 0.0),
            xlk_morning_trend=safe_get('xlk_morning_trend', 0.0),
        )


# Import the environment class and regime detection from the core module
# This avoids code duplication while making the module self-contained
from macro_mechanics.market_agent.environments.regime_detection import (
    detect_rotation_regime,
    COMPATIBLE_REGIMES,
)
from macro_mechanics.market_agent.environments.environment import (
    MoneyRotationEnvironment,
    create_money_rotation_environment,
)

