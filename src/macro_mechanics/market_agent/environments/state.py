"""
Market State Representation for RL Environment

Contains the MoneyRotationState dataclass that represents the observation
space for the money rotation RL agent.
"""

from dataclasses import dataclass
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd


def _get_policy_era(date_val) -> int:
    """
    Determine Policy Era for a given date.
    
    Era 0: Pre-GFC (before 2008) - Normal monetary policy
    Era 1: QE Era (2008-2020) - Zero rates + QE
    Era 2: Monster Fiscal Era (2020+) - Massive fiscal + monetary
    """
    if date_val is None:
        return 2
    
    try:
        if hasattr(date_val, 'year'):
            year = date_val.year
        else:
            year = pd.Timestamp(date_val).year
        
        if year < 2008:
            return 0
        elif year < 2020:
            return 1
        else:
            return 2
    except:
        return 2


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
    6. Wavelet Features (multi-scale temporal analysis)
    7. Intraday Features (sub-daily patterns)
    """
    date: Optional[date] = None
    
    # =========================================================================
    # RISK APPETITE SIGNALS (Sector Rotation)
    # =========================================================================
    consumer_strength_zscore: float = 0.0
    tech_dominance_zscore: float = 0.0
    financial_stress_zscore: float = 0.0
    defensive_tilt_zscore: float = 0.0
    
    xly_momentum: float = 0.0
    xlp_momentum: float = 0.0
    xlk_momentum: float = 0.0
    xlf_momentum: float = 0.0
    xlu_momentum: float = 0.0
    xli_momentum: float = 0.0
    xme_momentum: float = 0.0
    rsp_momentum: float = 0.0
    
    risk_appetite_signal: float = 0.0
    rotation_momentum: float = 0.0
    
    # =========================================================================
    # INFLATION SIGNALS (Commodity Relationships)
    # =========================================================================
    oil_velocity_zscore: float = 0.0
    gold_velocity_zscore: float = 0.0
    copper_velocity_zscore: float = 0.0
    
    oil_zscore_50d: float = 0.0
    gold_zscore_50d: float = 0.0
    copper_zscore_50d: float = 0.0
    
    inflation_signal: float = 0.0
    stagflation_signal: float = 0.0
    
    # =========================================================================
    # CRYPTO/RISK APPETITE LEADING INDICATOR
    # =========================================================================
    bitcoin_velocity_zscore: float = 0.0
    bitcoin_zscore_50d: float = 0.0
    bitcoin_rsi: float = 50.0
    bitcoin_spy_divergence: float = 0.0
    
    # =========================================================================
    # QUALITY/BREADTH SIGNALS
    # =========================================================================
    breadth_signal: float = 0.0
    quality_rotation: float = 0.0
    
    # =========================================================================
    # VOLATILITY REGIME
    # =========================================================================
    vix: float = 15.0
    move: float = 80.0
    vxv_vix_ratio: float = 1.0
    skew_index: float = 100.0
    vix_acceleration: float = 0.0
    
    # =========================================================================
    # REGIME VELOCITY
    # =========================================================================
    vix_1d_change: float = 0.0
    move_1d_change: float = 0.0
    spy_1d_return: float = 0.0
    regime_velocity: float = 0.0
    risk_appetite_acceleration: float = 0.0
    
    # =========================================================================
    # MACRO CONTEXT
    # =========================================================================
    fed_funds: float = 0.0
    curve_10y2y: float = 0.0
    curve_10y3m: float = 0.0
    yield_10y: float = 2.0
    yield_2y: float = 2.0
    real_yield_10y: float = 0.0
    cpi_yoy: float = 0.0
    net_liquidity: float = 5.0
    net_liquidity_roc: float = 0.0
    fed_hawkish_score: float = 0.5
    hy_spread: float = 4.0
    
    # =========================================================================
    # INTRADAY & ERA FEATURES
    # =========================================================================
    intraday_rv: float = 0.0
    morn_to_close_roc: float = 0.0
    vwap_relative: float = 0.0
    policy_era: int = 2
    
    # =========================================================================
    # REWARD HARDENING INPUTS
    # =========================================================================
    household_debt_service: float = 10.0
    real_gdp_momentum: float = 2.0
    
    # =========================================================================
    # WAVELET DECOMPOSITION FEATURES (Daily)
    # =========================================================================
    vix_wavelet_trend_energy: float = 0.25
    vix_wavelet_trend_direction: float = 0.0
    vix_wavelet_noise_ratio: float = 0.5
    vix_regime_change_signal: float = 0.0
    
    spy_wavelet_trend_energy: float = 0.25
    spy_wavelet_trend_direction: float = 0.0
    spy_wavelet_noise_ratio: float = 0.5
    spy_regime_change_signal: float = 0.0
    
    move_wavelet_trend_energy: float = 0.25
    move_wavelet_trend_direction: float = 0.0
    move_regime_change_signal: float = 0.0
    
    curve_wavelet_trend_direction: float = 0.0
    curve_wavelet_trend_strength: float = 0.0
    curve_regime_change_signal: float = 0.0
    
    # =========================================================================
    # INTRADAY WAVELET FEATURES (5-min bars)
    # =========================================================================
    spy_intraday_trend_energy: float = 0.25
    spy_intraday_noise_ratio: float = 0.5
    spy_intraday_regime_change: float = 0.0
    spy_morning_trend: float = 0.0
    spy_afternoon_trend: float = 0.0
    spy_closing_acceleration: float = 0.0
    
    vix_intraday_trend_energy: float = 0.25
    vix_intraday_noise_ratio: float = 0.5
    vix_intraday_regime_change: float = 0.0
    vix_morning_trend: float = 0.0
    vix_afternoon_trend: float = 0.0
    
    tlt_intraday_regime_change: float = 0.0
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
    
    # Total state dimension: 83 features
    STATE_DIM: int = 83
    
    def to_array(self) -> np.ndarray:
        """
        Convert state to numpy array for RL with feature-specific scaling.
        
        Total: 83 features (+ 8 one-hot action = 91 observation dim)
        """
        def clip(v, lo, hi):
            return max(lo, min(hi, v))
        
        arr = np.array([
            # RISK APPETITE SIGNALS (14 features)
            self.consumer_strength_zscore,
            self.tech_dominance_zscore,
            self.financial_stress_zscore,
            self.defensive_tilt_zscore,
            self.xly_momentum / 20.0,
            self.xlp_momentum / 20.0,
            self.xlk_momentum / 20.0,
            self.xlf_momentum / 20.0,
            self.xlu_momentum / 20.0,
            self.xli_momentum / 20.0,
            self.xme_momentum / 20.0,
            self.rsp_momentum / 20.0,
            self.risk_appetite_signal,
            self.rotation_momentum / 10.0,
            
            # INFLATION SIGNALS (8 features)
            self.oil_velocity_zscore,
            self.gold_velocity_zscore,
            self.copper_velocity_zscore,
            self.oil_zscore_50d / 3.0,
            self.gold_zscore_50d / 3.0,
            self.copper_zscore_50d / 3.0,
            self.inflation_signal,
            self.stagflation_signal,
            
            # CRYPTO (4 features)
            self.bitcoin_velocity_zscore,
            self.bitcoin_zscore_50d / 3.0,
            self.bitcoin_rsi / 100.0,
            self.bitcoin_spy_divergence / 20.0,
            
            # BREADTH (2 features)
            self.breadth_signal / 10.0,
            self.quality_rotation,
            
            # VOLATILITY REGIME (5 features)
            self.vix / 10.0,
            self.move / 20.0,
            self.vxv_vix_ratio,
            (self.skew_index - 100) / 30.0,
            clip(self.vix_acceleration, -60, 60) / 30.0,
            
            # REGIME VELOCITY (5 features)
            clip(self.vix_1d_change, -30, 30) / 15.0,
            clip(self.move_1d_change, -20, 20) / 10.0,
            clip(self.spy_1d_return * 100, -5, 5) / 2.5,
            clip(self.regime_velocity, -3, 3),
            clip(self.risk_appetite_acceleration, -2, 2),
            
            # MACRO CONTEXT (11 features)
            self.fed_funds / 6.0,
            self.curve_10y2y / 3.0,
            clip(self.curve_10y3m, -3, 4) / 2.0,
            self.yield_10y / 6.0,
            self.yield_2y / 6.0,
            clip(self.real_yield_10y, -7, 6) / 5.0,
            self.cpi_yoy / 10.0,
            (self.net_liquidity - 5.0) / 2.0,
            clip(self.net_liquidity_roc, -15, 20) / 10.0,
            self.fed_hawkish_score,
            clip(self.hy_spread - 4.0, -2, 8) / 4.0,
            
            # INTRADAY & ERA (4 features)
            clip(self.intraday_rv, 0, 50) / 25.0,
            clip(self.morn_to_close_roc, -5, 5) / 2.5,
            clip(self.vwap_relative - 1.0, -0.1, 0.1) * 10,
            self.policy_era / 2.0,
            
            # REWARD HARDENING INPUTS (2 features)
            clip(self.household_debt_service, 5, 15) / 10.0,
            clip(self.real_gdp_momentum, -5, 10) / 5.0,
            
            # WAVELET FEATURES (14 features)
            self.vix_wavelet_trend_energy,
            self.vix_wavelet_trend_direction,
            self.vix_wavelet_noise_ratio,
            self.vix_regime_change_signal,
            self.spy_wavelet_trend_energy,
            self.spy_wavelet_trend_direction,
            self.spy_wavelet_noise_ratio,
            self.spy_regime_change_signal,
            self.move_wavelet_trend_energy,
            self.move_wavelet_trend_direction,
            self.move_regime_change_signal,
            self.curve_wavelet_trend_direction,
            clip(self.curve_wavelet_trend_strength, 0, 5) / 5.0,
            self.curve_regime_change_signal,
            
            # INTRADAY WAVELET FEATURES (14 features)
            self.spy_intraday_trend_energy,
            self.spy_intraday_noise_ratio,
            self.spy_intraday_regime_change,
            self.spy_morning_trend,
            self.spy_afternoon_trend,
            clip(self.spy_closing_acceleration, -5, 5) / 5.0,
            self.vix_intraday_trend_energy,
            self.vix_intraday_noise_ratio,
            self.vix_intraday_regime_change,
            self.vix_morning_trend,
            self.vix_afternoon_trend,
            self.tlt_intraday_regime_change,
            self.xlk_intraday_regime_change,
            self.xlk_morning_trend,
        ], dtype=np.float32)
        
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
        
        risk_appetite = (consumer_z + tech_z - defensive_z) / 3.0
        
        oil_vel = safe_get('oil_velocity_zscore', 0.0)
        copper_vel = safe_get('copper_velocity_zscore', 0.0)
        gold_vel = safe_get('gold_velocity_zscore', 0.0)
        inflation_sig = (oil_vel + copper_vel + gold_vel) / 3.0
        stagflation_sig = gold_vel - copper_vel
        
        rsp_mom = safe_get('rsp_momentum_20d', 0.0)
        spy_return = safe_get('spy_return', 0.0)
        breadth = rsp_mom - spy_return * 100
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
            rotation_momentum=0.0,
            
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
            
            # Regime Velocity
            vix_1d_change=safe_get('vix_1d_change', 0.0),
            move_1d_change=safe_get('move_1d_change', 0.0),
            spy_1d_return=safe_get('spy_1d_return', spy_return),
            regime_velocity=safe_get('regime_velocity', 0.0),
            risk_appetite_acceleration=safe_get('risk_appetite_acceleration', 0.0),
            
            # Macro
            fed_funds=safe_get('fed_funds', 0.0),
            curve_10y2y=safe_get('curve_10y2y', 0.0),
            curve_10y3m=safe_get('curve_10y3m', safe_get('curve_10y2y', 0.0)),
            yield_10y=safe_get('yield_10y', 2.0),
            yield_2y=safe_get('yield_2y', 2.0),
            real_yield_10y=safe_get('real_yield_10y', 
                                    safe_get('yield_10y', 2.0) - safe_get('cpi_yoy', 2.0)),
            cpi_yoy=safe_get('cpi_yoy', 0.0),
            net_liquidity=safe_get('net_liquidity', 5.0),
            net_liquidity_roc=safe_get('net_liquidity_4w_roc', 0.0),
            fed_hawkish_score=safe_get('fed_hawkish_score', 0.5),
            hy_spread=safe_get('hy_spread', 4.0),
            
            # Intraday & Era
            intraday_rv=safe_get('intraday_rv', 0.0),
            morn_to_close_roc=safe_get('morn_to_close_roc', 0.0),
            vwap_relative=safe_get('vwap_relative', 1.0),
            policy_era=_get_policy_era(row.get('date', None)),
            
            # Reward hardening
            household_debt_service=safe_get('household_debt_service_ratio', 10.0),
            real_gdp_momentum=safe_get('real_gdp_momentum', 2.0),
            
            # Asset returns
            spy_return=safe_get('spy_return', 0.0),
            tlt_return=safe_get('tlt_return', 0.0),
            xlk_return=safe_get('xlk_momentum_20d', 0.0) / 100.0,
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
            
            # Wavelet features (daily)
            vix_wavelet_trend_energy=safe_get('vix_wavelet_trend_energy', 0.25),
            vix_wavelet_trend_direction=safe_get('vix_wavelet_trend_direction', 0.0),
            vix_wavelet_noise_ratio=safe_get('vix_wavelet_noise_ratio', 0.5),
            vix_regime_change_signal=safe_get('vix_regime_change_signal', 0.0),
            spy_wavelet_trend_energy=safe_get('spy_wavelet_trend_energy', 0.25),
            spy_wavelet_trend_direction=safe_get('spy_wavelet_trend_direction', 0.0),
            spy_wavelet_noise_ratio=safe_get('spy_wavelet_noise_ratio', 0.5),
            spy_regime_change_signal=safe_get('spy_regime_change_signal', 0.0),
            move_wavelet_trend_energy=safe_get('move_wavelet_trend_energy', 0.25),
            move_wavelet_trend_direction=safe_get('move_wavelet_trend_direction', 0.0),
            move_regime_change_signal=safe_get('move_regime_change_signal', 0.0),
            curve_wavelet_trend_direction=safe_get('curve_10y2y_wavelet_trend_direction', 0.0),
            curve_wavelet_trend_strength=safe_get('curve_10y2y_wavelet_trend_strength', 0.0),
            curve_regime_change_signal=safe_get('curve_10y2y_regime_change_signal', 0.0),
            
            # Intraday wavelet features
            spy_intraday_trend_energy=safe_get('spy_intraday_trend_energy', 0.25),
            spy_intraday_noise_ratio=safe_get('spy_intraday_noise_ratio', 0.5),
            spy_intraday_regime_change=safe_get('spy_intraday_regime_change', 0.0),
            spy_morning_trend=safe_get('spy_morning_trend', 0.0),
            spy_afternoon_trend=safe_get('spy_afternoon_trend', 0.0),
            spy_closing_acceleration=safe_get('spy_closing_acceleration', 0.0),
            vix_intraday_trend_energy=safe_get('vix_intraday_trend_energy', 0.25),
            vix_intraday_noise_ratio=safe_get('vix_intraday_noise_ratio', 0.5),
            vix_intraday_regime_change=safe_get('vix_intraday_regime_change', 0.0),
            vix_morning_trend=safe_get('vix_morning_trend', 0.0),
            vix_afternoon_trend=safe_get('vix_afternoon_trend', 0.0),
            tlt_intraday_regime_change=safe_get('tlt_intraday_regime_change', 0.0),
            xlk_intraday_regime_change=safe_get('xlk_intraday_regime_change', 0.0),
            xlk_morning_trend=safe_get('xlk_morning_trend', 0.0),
        )

