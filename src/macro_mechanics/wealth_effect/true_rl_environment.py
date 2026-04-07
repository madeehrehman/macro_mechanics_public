"""
True RL Environment for Market Regime Classification

This is a REAL reinforcement learning environment where:
- Agent makes regime predictions
- Environment provides rewards based on ACTUAL market outcomes
- NO ground truth labels needed
- Agent learns through trial and error

Reward Function:
- Based on portfolio performance if following regime-based strategy
- Or based on prediction accuracy over time (delayed rewards)
- Or based on regime transition prediction accuracy
"""

import numpy as np
import math
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import IntEnum
import gymnasium as gym
from gymnasium import spaces
from loguru import logger
import pandas as pd


class RegimeAction(IntEnum):
    """Regime classification actions (6 regimes).
    
    MACRO LOGIC: GOLDILOCKS removed - it's a theoretical state that never materializes.
    The moment markets recognize "Goldilocks" conditions, they shift. RISK_ON captures
    the "good times" state effectively.
    """
    CRISIS = 0
    INFLATION_SHOCK = 1
    TIGHTENING = 2
    EASING = 3
    RISK_OFF = 4
    RISK_ON = 5


@dataclass
class MarketState:
    """Market state at a point in time."""
    date: date
    
    # Market indicators (required fields first - no defaults)
    move_percentile: float
    vix_percentile: float
    move_vix_ratio: float
    fed_funds: float
    curve_10y2y: float  # 10Y-2Y spread (existing, kept for backward compatibility)
    real_rate: float
    cpi_yoy: float
    cpi_momentum: float
    spy_tlt_corr: float
    fed_hawkish_score: float
    fed_rate_direction: float
    fed_inflation_concern: float
    vix_acceleration: float
    curve_slope_change: float
    hy_spread_change: float
    
    # TASK 2: Raw VIX and MOVE (no normalization) to preserve mean-reverting floors/ceilings
    move_raw: float = 0.0  # Raw MOVE Index value
    vix_raw: float = 0.0  # Raw VIX Index value
    
    # Yields and spreads (optional fields with defaults)
    yield_3m: float = 0.0  # 3-Month Treasury Yield
    yield_3m_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    yield_6m: float = 0.0  # 6-Month Treasury Yield
    yield_6m_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    yield_2y: float = 0.0  # 2-Year Treasury Yield
    yield_2y_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    yield_5y: float = 0.0  # 5-Year Treasury Yield
    yield_5y_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    yield_10y: float = 0.0  # 10-Year Treasury Yield
    yield_10y_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    yield_30y: float = 0.0  # 30-Year Treasury Yield
    yield_30y_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    # Key yield curve spreads
    spread_2y_5y: float = 0.0  # 2Y-5Y spread (intermediate term curve shape)
    spread_2y_5y_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    spread_5y_10y: float = 0.0  # 5Y-10Y spread (medium term curve shape)
    spread_5y_10y_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    spread_30y_10y: float = 0.0  # 30Y-10Y spread (long end steepness)
    spread_30y_10y_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    
    # STRATEGIC ENHANCEMENT: Fundamental Valuation Gravity (Task 1)
    cape_ratio: float = 20.0  # Shiller CAPE Ratio (default: historical average ~20)
    cape_zscore_252d: float = 0.0  # CAPE 252-day rolling Z-score (TASK 1: standardization)
    fed_model_spread: float = 0.0  # Earnings Yield - 10Y Yield (Fed Model)
    
    # STRATEGIC ENHANCEMENT: Economic Plumbing & Liquidity Velocity (Task 2)
    net_liquidity: float = 0.0  # Fed Balance Sheet - TGA - RRP (trillions)
    net_liquidity_4w_roc: float = 0.0  # 4-week rate of change (%)
    fed_balance_sheet: float = 0.0  # Fed Total Assets (trillions)
    tga_balance: float = 0.0  # Treasury General Account (trillions)
    rrp_balance: float = 0.0  # Reverse Repo (trillions)
    
    # STRATEGIC ENHANCEMENT: Volatility Surface & Tail Risk (Task 3)
    vxv_vix_ratio: float = 1.0  # VXV/VIX ratio (3-month vs 1-month, default: 1.0 = normal)
    skew_index: float = 100.0  # CBOE Skew Index (default: 100 = normal)
    
    # MONSTER GROWTH ENHANCEMENT: Solvency & Strength Metrics (Task 1)
    household_debt_service_ratio: float = 10.0  # Household Debt Service Ratio (% of disposable income, default: 10%)
    household_debt_service_delta_1y: float = 0.0  # TASK 3: 1-year Delta (structural shift)
    corporate_interest_coverage: float = 5.0  # Corporate Interest Coverage Ratio (EBIT/Interest, default: 5.0)
    
    # MONSTER GROWTH ENHANCEMENT: Growth & Valuation (Task 2-3)
    real_gdp_momentum: float = 0.0  # Real GDP Momentum (% YoY change, annualized)
    real_yield_10y: float = 0.0  # Real Yield (10Y TIPS or calculated: Nominal - Inflation)
    fiscal_impulse: float = 0.0  # Fiscal Impulse (Change in Government Deficit, % of GDP)
    fiscal_impulse_delta_1y: float = 0.0  # TASK 3: 1-year Delta (structural shift)
    
    # COMMODITIES/CRYPTO: Early Warning Sensors (Task 1)
    copper_momentum_20d: float = 0.0  # Copper 20-day momentum (%)
    copper_velocity_zscore: float = 0.0  # TASK 2: Copper momentum vs its own historical volatility
    copper_zscore_50d: float = 0.0  # Copper 50-day Z-score
    oil_momentum_20d: float = 0.0  # Crude Oil 20-day momentum (%)
    oil_zscore_50d: float = 0.0  # Crude Oil 50-day Z-score
    gold_momentum_20d: float = 0.0  # Gold 20-day momentum (%)
    gold_zscore_50d: float = 0.0  # Gold 50-day Z-score
    bitcoin_momentum_20d: float = 0.0  # Bitcoin 20-day momentum (%)
    bitcoin_velocity_zscore: float = 0.0  # TASK 2: Bitcoin momentum vs its own historical volatility
    bitcoin_zscore_50d: float = 0.0  # Bitcoin 50-day Z-score
    bitcoin_rsi_14d: float = 50.0  # Bitcoin 14-day RSI (default: neutral 50)
    bitcoin_spy_divergence: float = 0.0  # TASK 2: BTC_Momentum - SPY_Momentum (leading canary)
    
    # SECTOR ROTATION: Intermarket Divergence (Task 2)
    xly_momentum_20d: float = 0.0  # Consumer Discretionary momentum
    xly_velocity_zscore: float = 0.0  # TASK 2: XLY momentum vs its own historical volatility
    xlp_momentum_20d: float = 0.0  # Consumer Staples momentum
    xlp_velocity_zscore: float = 0.0  # TASK 2: XLP momentum vs its own historical volatility
    xlk_momentum_20d: float = 0.0  # Technology momentum
    xlk_velocity_zscore: float = 0.0  # TASK 2: XLK momentum vs its own historical volatility
    xlf_momentum_20d: float = 0.0  # Financials momentum
    xlf_velocity_zscore: float = 0.0  # TASK 2: XLF momentum vs its own historical volatility
    xlu_momentum_20d: float = 0.0  # Utilities momentum
    xlu_velocity_zscore: float = 0.0  # TASK 2: XLU momentum vs its own historical volatility
    xli_momentum_20d: float = 0.0  # Industrials momentum
    xli_velocity_zscore: float = 0.0  # TASK 2: XLI momentum vs its own historical volatility
    xme_momentum_20d: float = 0.0  # Metals & Mining momentum
    xme_velocity_zscore: float = 0.0  # TASK 2: XME momentum vs its own historical volatility
    rsp_momentum_20d: float = 0.0  # Equal-Weight S&P 500 momentum
    rsp_velocity_zscore: float = 0.0  # TASK 2: RSP momentum vs its own historical volatility
    xly_xlp_ratio_20d: float = 0.0  # XLY/XLP ratio 20-day change (risk-on/risk-off)
    xlu_momentum_zscore: float = 0.0  # XLU momentum Z-score (defensive pivot signal)
    
    # STRATEGIC SECTOR RATIOS: Real-time sector strength indicators
    consumer_strength: float = 1.0  # XLY/XLP ratio (consumer discretionary vs staples)
    consumer_strength_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    tech_dominance: float = 1.0  # XLK/SPY ratio (tech vs market)
    tech_dominance_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    financial_stress: float = 1.0  # XLF/SPY ratio (financials vs market)
    financial_stress_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    defensive_tilt: float = 1.0  # XLU/SPY ratio (utilities vs market)
    defensive_tilt_zscore_252d: float = 0.0  # TASK 1: 252-day rolling Z-score
    
    # Market returns (for reward calculation)
    spy_return: float = 0.0
    tlt_return: float = 0.0
    move_index: float = 0.0
    vix: float = 0.0
    
    def to_array(self) -> np.ndarray:
        """
        MACRO LOGIC: Convert to numpy array for RL with FEATURE-SPECIFIC SOFT SCALING.
        
        SCALING PHILOSOPHY (2024-12-28 Deep Analysis):
        Each feature is scaled based on its statistical profile and domain meaning:
        
        1. VOLATILITY INDICES (VIX, MOVE):
           - VIX: /10 → [0.9, 8.3] - preserves that 1.7-2.0 (17-20 raw) is transitional
           - MOVE: /20 → [1.8, 9.1] - preserves that 5.0 (100 raw) is elevated threshold
           - Key insight: VIX mean-reverts quickly (autocorr 0.39 @ 60d)
           - MOVE is sticky (autocorr 0.80 @ 60d) - can stay elevated for Fed cycles
        
        2. MOMENTUM/CHANGE FEATURES:
           - vix_acceleration: /30 (range: -54 to +68, low persistence)
           - hy_spread_change: clip ±40, /20 (fat tails, kurtosis 5.83)
           - curve_slope_change: /50 (already bounded)
        
        3. LIQUIDITY (Trillion-scale):
           - net_liquidity: (value - 5.0) / 2.0 → centers at 0, captures 3.5T-7.1T drift
           - net_liquidity_4w_roc: clip ±20, /10 (extreme kurtosis 28.23, P99=20.6)
           - fed_balance_sheet: (value - 6.0) / 2.5 → centers at 0, range 3.8T-9T
        
        4. VOLATILITY SURFACE:
           - vxv_vix_ratio: keep raw (already ~0.8-1.2, <1 = inversion signal)
           - skew_index: (value - 100) / 30 → 0 when normal, +2.7 when extreme
             Note: 75% of values are 100 (default), real signal at P95+
        
        5. COMMODITY MOMENTUM (Fat-tailed):
           - oil_momentum_20d: clip ±50, /25 (COVID crash was -268%)
           - gold_momentum_20d: /30 (more bounded than oil)
           - bitcoin_spy_divergence: /20 (leading canary signal)
           - copper/bitcoin: velocity Z-scores (already normalized)
        
        6. SOLVENCY METRICS:
           - household_debt_service_ratio: /15 → [0.5, 1.0] (typical range 8-13%)
           - corporate_interest_coverage: /10 → [0.3, 1.0] (typical range 3-10)
        """
        # Helper for soft clipping (winsorization)
        def soft_clip(value: float, low: float, high: float) -> float:
            return max(low, min(high, value))
        
        arr = np.array([
            # =====================================================================
            # VOLATILITY INDICES (2 features) - Domain-Critical Scaling
            # =====================================================================
            # MOVE: Range 37-183, Mean 79, Median 68. Extremely persistent (0.99 autocorr)
            # /20 keeps pattern: 5.0 = elevated threshold (100 MOVE)
            self.move_raw / 20.0,
            
            # VIX: Range 9-83, Mean 18, Median 16. Mean-reverts (0.39 @ 60d)
            # /10 preserves: 1.7-2.0 = transitional zone (not good for risk assets)
            self.vix_raw / 10.0,
            
            # MOVE/VIX ratio: Independent divergence signal (correlation is regime-dependent)
            self.move_vix_ratio / 5.0,  # Typical range 2-8, /5 → [0.4, 1.6]
            
            # =====================================================================
            # RATES & INFLATION (9 features)
            # =====================================================================
            self.fed_funds / 6.0,          # Range 0-5.5%, /6 → [0, 0.9]
            self.curve_10y2y / 3.0,        # Range -1 to +2.5, /3 → [-0.3, 0.8]
            self.real_rate / 5.0,          # Range -3 to +3, /5 → [-0.6, 0.6]
            self.cpi_yoy / 10.0,           # Range 0-9%, /10 → [0, 0.9]
            self.cpi_momentum / 5.0,       # Scaled for bounded range
            self.spy_tlt_corr,             # Already [-1, 1]
            self.fed_hawkish_score,        # Already normalized [0, 1]
            self.fed_rate_direction,       # Already normalized [-1, 1]
            self.fed_inflation_concern,    # Already normalized [0, 1]
            
            # =====================================================================
            # MOMENTUM/ACCELERATION (3 features) - Fat-Tail Handling
            # =====================================================================
            # VIX acceleration: Range -54 to +68, Std 22, low persistence (0.36)
            soft_clip(self.vix_acceleration, -60.0, 70.0) / 30.0,
            
            # Curve slope change: Bounded momentum
            soft_clip(self.curve_slope_change, -100.0, 100.0) / 50.0,
            
            # HY spread change: Range -69 to +96, Kurtosis 5.83 (credit events)
            # Winsorize at P01/P99 (-31/+38), then scale
            soft_clip(self.hy_spread_change, -40.0, 40.0) / 20.0,
            
            # =====================================================================
            # VALUATION (2 features)
            # =====================================================================
            self.cape_zscore_252d,         # Already Z-score, typically [-3, +3]
            self.fed_model_spread / 4.0,   # Range -2 to +3.2, /4 → [-0.5, 0.8]
            
            # =====================================================================
            # LIQUIDITY VELOCITY (2 features) - Trillion-Scale Centering
            # =====================================================================
            # Net Liquidity: Range 3.5T-7.1T, Mean 5.1T, EXTREMELY persistent (0.999)
            # Center at 5.0T to capture deviation from "normal" liquidity
            (self.net_liquidity - 5.0) / 2.0,  # → [-0.75, +1.05]
            
            # 4-week ROC: Range -9 to +40, but P99=20.6, Kurtosis 28.23 (extreme)
            # Winsorize to handle QE surge outliers
            soft_clip(self.net_liquidity_4w_roc, -15.0, 20.0) / 10.0,
            
            # =====================================================================
            # VOLATILITY SURFACE (2 features)
            # =====================================================================
            # VXV/VIX ratio: Keep raw (0.8-1.2 typical, <1 = term structure inversion)
            self.vxv_vix_ratio,
            
            # Skew Index: 75% are 100 (default), real signal 120-180
            # Center at 100 so 0 = normal, positive = tail risk concern
            (self.skew_index - 100.0) / 30.0,
            
            # =====================================================================
            # SOLVENCY & GROWTH (5 features)
            # =====================================================================
            # Household Debt Service: Typical 8-13%, threshold <10% for Monster Growth
            self.household_debt_service_ratio / 15.0,
            
            # 1-year Delta: Structural shift signal
            self.household_debt_service_delta_1y / 3.0,
            
            # Corporate Interest Coverage: Typical 3-10x
            self.corporate_interest_coverage / 10.0,
            
            # Real GDP Momentum: Range -7 to +12%
            self.real_gdp_momentum / 10.0,
            
            # Real Yield: Range -7 to +2%
            self.real_yield_10y / 5.0,
            
            # =====================================================================
            # FISCAL IMPULSE (2 features) - Million-Scale Normalization
            # =====================================================================
            # Fiscal Impulse: Range ±2M, normalize to ±4
            self.fiscal_impulse / 500_000,
            self.fiscal_impulse_delta_1y / 500_000,
            
            # =====================================================================
            # YIELD CURVE Z-SCORES (9 features) - Already Normalized
            # =====================================================================
            self.yield_3m_zscore_252d,
            self.yield_6m_zscore_252d,
            self.yield_2y_zscore_252d,
            self.yield_5y_zscore_252d,
            self.yield_10y_zscore_252d,
            self.yield_30y_zscore_252d,
            self.spread_2y_5y_zscore_252d,
            self.spread_5y_10y_zscore_252d,
            self.spread_30y_10y_zscore_252d,
            
            # =====================================================================
            # COMMODITIES/CRYPTO (10 features) - Fat-Tail Handling
            # =====================================================================
            self.copper_velocity_zscore,      # Already Z-score
            self.copper_zscore_50d / 3.0,
            
            # Oil momentum: Range -268 to +225 (COVID), P01/P99: -38/+31
            # Clip extreme COVID outliers, then scale
            soft_clip(self.oil_momentum_20d, -50.0, 50.0) / 25.0,
            self.oil_zscore_50d / 3.0,
            
            self.gold_momentum_20d / 30.0,    # More bounded than oil
            self.gold_zscore_50d / 3.0,
            
            self.bitcoin_velocity_zscore,     # Already Z-score
            self.bitcoin_zscore_50d / 3.0,
            self.bitcoin_rsi_14d / 100.0,     # [0, 1]
            
            # BTC-SPY divergence: Leading canary signal (crypto leads risk assets)
            self.bitcoin_spy_divergence / 20.0,  # Typical range ±30%
            
            # =====================================================================
            # SECTOR ROTATION (10 features) - Velocity Z-Scores
            # =====================================================================
            self.xly_velocity_zscore,
            self.xlp_velocity_zscore,
            self.xlk_velocity_zscore,
            self.xlf_velocity_zscore,
            self.xlu_velocity_zscore,
            self.xli_velocity_zscore,
            self.xme_velocity_zscore,
            self.rsp_velocity_zscore,
            self.xly_xlp_ratio_20d / 15.0,    # Range ~±20%
            self.xlu_momentum_zscore / 3.0,
            
            # =====================================================================
            # STRATEGIC SECTOR RATIOS (4 features) - Already Z-Scores
            # =====================================================================
            self.consumer_strength_zscore_252d,
            self.tech_dominance_zscore_252d,
            self.financial_stress_zscore_252d,
            self.defensive_tilt_zscore_252d,
        ], dtype=np.float32)
        
        # Replace NaN/Inf with safe defaults, clip to observation bounds
        arr = np.nan_to_num(arr, nan=0.0, posinf=10.0, neginf=-10.0)
        arr = np.clip(arr, -10.0, 10.0)  # Final safety clip to obs space bounds
        return arr


class TrueRLMarketEnvironment(gym.Env):
    """
    True RL Environment for Market Regime Classification.
    
    The agent predicts regimes and receives rewards based on ACTUAL market outcomes,
    not ground truth labels. The agent learns through trial and error.
    
    Reward Function Options:
    1. Portfolio Performance: Reward based on returns if following regime-based strategy
    2. Prediction Accuracy: Delayed reward based on future market behavior
    3. Transition Prediction: Reward for correctly predicting regime changes
    """
    
    metadata = {"render_modes": ["human"]}
    
    def __init__(
        self,
        market_data: pd.DataFrame,
        reward_type: str = "portfolio",  # "portfolio", "accuracy", "transition"
        lookahead_days: int = 5,  # Days to look ahead for reward
        render_mode: Optional[str] = None,
    ):
        """
        Initialize the RL environment.
        
        Args:
            market_data: DataFrame with market features and future returns
            reward_type: Type of reward function
            lookahead_days: Days to look ahead for delayed rewards
        """
        super().__init__()
        
        self.market_data = market_data.sort_values('date').reset_index(drop=True)
        self.reward_type = reward_type
        self.lookahead_days = lookahead_days
        self.render_mode = render_mode
        
        # State dimension (redundancy removed - variance-preserving features only)
        # Counted from to_array(): 61 features
        # Core (15, removed 2 percentiles) + Valuation (2) + Liquidity (2, removed 3 components)
        # + Volatility (2) + Monster Growth (7) + Yield Curve (9, removed 9 raw values)
        # + Commodities/Crypto (10) + Sector Rotation (10, removed 8 raw momentum) + Strategic Ratios (4, removed 4 raw) = 61
        self.state_dim = 61
        
        # Action space: 6 regimes (GOLDILOCKS removed - theoretical state that never materializes)
        self.action_space = spaces.Discrete(6)
        
        # Observation space: current state + last action encoding
        obs_dim = self.state_dim + 6  # 61 state features + 6 one-hot last action = 67
        self.observation_space = spaces.Box(
            low=-10.0, high=10.0, shape=(obs_dim,), dtype=np.float32
        )
        
        # Episode state
        self.current_idx = 0
        self.last_action: Optional[int] = None
        self.episode_rewards: List[float] = []
        self.episode_actions: List[int] = []
        self.episode_dates: List[date] = []
        
        # Portfolio tracking (for portfolio-based rewards)
        self.portfolio_value = 1.0
        self.position = "neutral"  # "long_stocks", "long_bonds", "neutral", "hedged"
        
        # Adaptive reward shaping: track action frequencies with exponential moving average
        self._action_history: List[int] = []
        self._action_frequency_ema: Dict[int, float] = {i: 1.0/6.0 for i in range(6)}  # Start uniform (6 regimes)
        self._ema_alpha: float = 0.3  # INCREASED: Faster EMA (was 0.1)
        self._adaptive_window_size: int = 100  # Window for adaptive shaping
        
        # Regime flip tracking for slippage penalty
        self._regime_flip_penalty_bps: float = 5.0  # REDUCED: 5 basis points (was 15)
        self._last_regime_action: Optional[int] = None
        self._last_regime_change_step: int = 0  # Track when regime last changed
        
        # STRATEGIC ENHANCEMENT: Regime stagnation tracking (Technical Guardrail 2)
        self._consecutive_same_regime: int = 0
        self._stagnation_penalty_threshold: int = 10  # Penalty after 10 consecutive days
        self._stagnation_penalty_per_day: float = -1.0  # -1.0 per day after threshold
        
        # STRATEGIC ENHANCEMENT: Drawdown tracking (Task 4)
        self._portfolio_peak: float = 1.0  # Track peak portfolio value
        self._current_drawdown: float = 0.0  # Current drawdown from peak
        
        # STRATEGIC ENHANCEMENT: Front-running reward tracking (Task 3)
        self._crisis_prediction_window: int = 5  # Days to look ahead for crisis validation
        self._recent_drawdowns: List[float] = []  # Track recent drawdowns for front-running reward
        
        # VALUATION TRAP FIX: Net Liquidity Z-Score tracking (1-year moving average)
        self._net_liquidity_history: List[float] = []  # Track for Z-score calculation
        self._net_liquidity_window: int = 252  # 1 year of trading days
        
        # VALUATION TRAP FIX: Wealth Flip tracking (regime pivot detection)
        self._previous_action: Optional[int] = None  # Track previous action for pivot detection
        
    def _get_state(self) -> MarketState:
        """Get current market state."""
        row = self.market_data.iloc[self.current_idx]
        
        # Helper to safely get value and replace NaN
        def safe_get(key: str, default: float) -> float:
            val = row.get(key, default)
            if pd.isna(val) or np.isnan(val) or np.isinf(val):
                return default
            return float(val)
        
        return MarketState(
            date=row['date'] if isinstance(row['date'], date) else pd.to_datetime(row['date']).date(),
            move_percentile=safe_get('move_percentile', 0.5),
            vix_percentile=safe_get('vix_percentile', 0.5),
            move_vix_ratio=safe_get('move_vix_ratio', 1.0),
            # TASK 2: Raw VIX and MOVE (no normalization)
            move_raw=safe_get('move_index', 0.0),
            vix_raw=safe_get('vix', 0.0),
            fed_funds=safe_get('fed_funds', 0.0),
            # Individual yields
            yield_3m=safe_get('yield_3m', 0.0),
            yield_3m_zscore_252d=safe_get('yield_3m_zscore_252d', 0.0),
            yield_6m=safe_get('yield_6m', 0.0),
            yield_6m_zscore_252d=safe_get('yield_6m_zscore_252d', 0.0),
            yield_2y=safe_get('yield_2y', 0.0),
            yield_2y_zscore_252d=safe_get('yield_2y_zscore_252d', 0.0),
            yield_5y=safe_get('yield_5y', 0.0),
            yield_5y_zscore_252d=safe_get('yield_5y_zscore_252d', 0.0),
            yield_10y=safe_get('yield_10y', 0.0),
            yield_10y_zscore_252d=safe_get('yield_10y_zscore_252d', 0.0),
            yield_30y=safe_get('yield_30y', 0.0),
            yield_30y_zscore_252d=safe_get('yield_30y_zscore_252d', 0.0),
            # Spreads
            curve_10y2y=safe_get('curve_10y2y', safe_get('spread_10y_2y', 0.0)),  # 10Y-2Y (backward compat)
            spread_2y_5y=safe_get('spread_2y_5y', 0.0),
            spread_2y_5y_zscore_252d=safe_get('spread_2y_5y_zscore_252d', 0.0),
            spread_5y_10y=safe_get('spread_5y_10y', 0.0),
            spread_5y_10y_zscore_252d=safe_get('spread_5y_10y_zscore_252d', 0.0),
            spread_30y_10y=safe_get('spread_30y_10y', 0.0),
            spread_30y_10y_zscore_252d=safe_get('spread_30y_10y_zscore_252d', 0.0),
            real_rate=safe_get('real_rate', 0.0),
            cpi_yoy=safe_get('cpi_yoy', 0.0),
            cpi_momentum=safe_get('cpi_momentum', 0.0),
            spy_tlt_corr=safe_get('spy_tlt_corr', 0.0),
            fed_hawkish_score=safe_get('fed_hawkish_score', 0.0),
            fed_rate_direction=safe_get('fed_rate_direction', 0.0),
            fed_inflation_concern=safe_get('fed_inflation_concern', 0.0),
            vix_acceleration=safe_get('vix_acceleration', 0.0),
            curve_slope_change=safe_get('curve_slope_change', 0.0),
            hy_spread_change=safe_get('hy_spread_change', 0.0),
            # STRATEGIC: Valuation Gravity (Task 1)
            cape_ratio=safe_get('cape_ratio', 20.0),
            cape_zscore_252d=safe_get('cape_zscore_252d', 0.0),
            fed_model_spread=safe_get('fed_model_spread', 0.0),
            # STRATEGIC: Liquidity Velocity (Task 2)
            net_liquidity=safe_get('net_liquidity', 0.0),
            net_liquidity_4w_roc=safe_get('net_liquidity_4w_roc', 0.0),
            fed_balance_sheet=safe_get('fed_balance_sheet', 0.0),
            tga_balance=safe_get('tga_balance', 0.0),
            rrp_balance=safe_get('rrp_balance', 0.0),
            # STRATEGIC: Volatility Surface (Task 3)
            vxv_vix_ratio=safe_get('vxv_vix_ratio', 1.0),
            skew_index=safe_get('skew_index', 100.0),
            # MONSTER GROWTH: Solvency & Strength (Task 1)
            household_debt_service_ratio=safe_get('household_debt_service_ratio', 10.0),
            household_debt_service_delta_1y=safe_get('household_debt_service_delta_1y', 0.0),
            corporate_interest_coverage=safe_get('corporate_interest_coverage', 5.0),
            # MONSTER GROWTH: Growth & Valuation (Task 2-3)
            real_gdp_momentum=safe_get('real_gdp_momentum', 0.0),
            real_yield_10y=safe_get('real_yield_10y', safe_get('yield_10y', 0.0) - safe_get('cpi_yoy', 0.0)),  # Calculate if not available
            fiscal_impulse=safe_get('fiscal_impulse', 0.0),
            fiscal_impulse_delta_1y=safe_get('fiscal_impulse_delta_1y', 0.0),
            # COMMODITIES/CRYPTO: Early Warning Sensors
            copper_momentum_20d=safe_get('copper_momentum_20d', 0.0),
            copper_velocity_zscore=safe_get('copper_velocity_zscore', 0.0),
            copper_zscore_50d=safe_get('copper_zscore_50d', 0.0),
            oil_momentum_20d=safe_get('oil_momentum_20d', 0.0),
            oil_zscore_50d=safe_get('oil_zscore_50d', 0.0),
            gold_momentum_20d=safe_get('gold_momentum_20d', 0.0),
            gold_zscore_50d=safe_get('gold_zscore_50d', 0.0),
            bitcoin_momentum_20d=safe_get('bitcoin_momentum_20d', 0.0),
            bitcoin_velocity_zscore=safe_get('bitcoin_velocity_zscore', 0.0),
            bitcoin_zscore_50d=safe_get('bitcoin_zscore_50d', 0.0),
            bitcoin_rsi_14d=safe_get('bitcoin_rsi_14d', 50.0),
            bitcoin_spy_divergence=safe_get('bitcoin_spy_divergence', 0.0),
            # SECTOR ROTATION: Intermarket Divergence
            xly_momentum_20d=safe_get('xly_momentum_20d', 0.0),
            xly_velocity_zscore=safe_get('xly_velocity_zscore', 0.0),
            xlp_momentum_20d=safe_get('xlp_momentum_20d', 0.0),
            xlp_velocity_zscore=safe_get('xlp_velocity_zscore', 0.0),
            xlk_momentum_20d=safe_get('xlk_momentum_20d', 0.0),
            xlk_velocity_zscore=safe_get('xlk_velocity_zscore', 0.0),
            xlf_momentum_20d=safe_get('xlf_momentum_20d', 0.0),
            xlf_velocity_zscore=safe_get('xlf_velocity_zscore', 0.0),
            xlu_momentum_20d=safe_get('xlu_momentum_20d', 0.0),
            xlu_velocity_zscore=safe_get('xlu_velocity_zscore', 0.0),
            xli_momentum_20d=safe_get('xli_momentum_20d', 0.0),
            xli_velocity_zscore=safe_get('xli_velocity_zscore', 0.0),
            xme_momentum_20d=safe_get('xme_momentum_20d', 0.0),
            xme_velocity_zscore=safe_get('xme_velocity_zscore', 0.0),
            rsp_momentum_20d=safe_get('rsp_momentum_20d', 0.0),
            rsp_velocity_zscore=safe_get('rsp_velocity_zscore', 0.0),
            xly_xlp_ratio_20d=safe_get('xly_xlp_ratio_20d', 0.0),
            xlu_momentum_zscore=safe_get('xlu_momentum_zscore', 0.0),
            # STRATEGIC SECTOR RATIOS
            consumer_strength=safe_get('consumer_strength', safe_get('xly_xlp_ratio', 1.0)),  # XLY/XLP, default 1.0
            consumer_strength_zscore_252d=safe_get('consumer_strength_zscore_252d', 0.0),
            tech_dominance=safe_get('tech_dominance', safe_get('xlk_spy_ratio', 1.0)),  # XLK/SPY, default 1.0
            tech_dominance_zscore_252d=safe_get('tech_dominance_zscore_252d', 0.0),
            financial_stress=safe_get('financial_stress', safe_get('xlf_spy_ratio', 1.0)),  # XLF/SPY, default 1.0
            financial_stress_zscore_252d=safe_get('financial_stress_zscore_252d', 0.0),
            defensive_tilt=safe_get('defensive_tilt', safe_get('xlu_spy_ratio', 1.0)),  # XLU/SPY, default 1.0
            defensive_tilt_zscore_252d=safe_get('defensive_tilt_zscore_252d', 0.0),
            # Market returns
            spy_return=safe_get('spy_return', 0.0),
            tlt_return=safe_get('tlt_return', 0.0),
            move_index=safe_get('move_index', 0.0),
            vix=safe_get('vix', 0.0),
        )
    
    def _get_observation(self) -> np.ndarray:
        """Get current observation."""
        state = self._get_state()
        state_array = state.to_array()
        
        # Replace any NaN or Inf values with 0
        state_array = np.nan_to_num(state_array, nan=0.0, posinf=10.0, neginf=-10.0)
        
        # Clip to observation space bounds
        state_array = np.clip(state_array, -10.0, 10.0)
        
        # Add one-hot encoding of last action
        last_action_onehot = np.zeros(6, dtype=np.float32)
        if self.last_action is not None:
            last_action_onehot[self.last_action] = 1.0
        
        obs = np.concatenate([state_array, last_action_onehot])
        
        # Final check: ensure no NaN or Inf
        obs = np.nan_to_num(obs, nan=0.0, posinf=10.0, neginf=-10.0)
        obs = np.clip(obs, -10.0, 10.0)
        
        return obs.astype(np.float32)
    
    def _compute_valuation_penalty(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: TOTAL RECALIBRATION - Solvency-Adjusted Valuation.
        
        KILLED: Static CAPE penalty entirely.
        
        NEW RULE: High CAPE only triggers penalty if:
        1. ERP (1/CAPE - 10Y Real Yield) < 0% (stocks provide no premium over real bonds)
        2. AND Household Debt Service Ratio >= 10% (weak balance sheets)
        
        If Debt Service < 10% (historical strength), IGNORE high CAPE entirely.
        This aligns with post-2020 reality: strong balance sheets can sustain high valuations.
        
        Penalty structure:
        - ERP < 0% AND Debt Service >= 10% AND long position: Penalty (capped at -10.0)
        - Debt Service < 10%: NO PENALTY (strong balance sheets override valuation concerns)
        - ERP >= 0%: No penalty (stocks still attractive relative to real bonds)
        """
        # Check solvency: If Debt Service < 10%, IGNORE valuation penalties
        if state.household_debt_service_ratio < 10.0:
            return 0.0  # Strong balance sheets - no valuation penalty
        
        # Calculate ERP using Real Yield
        earnings_yield = (1.0 / state.cape_ratio) * 100.0 if state.cape_ratio > 0 else 0.0
        erp = earnings_yield - state.real_yield_10y  # ERP = Earnings Yield - Real Yield
        
        # Only penalize if ERP < 0% (stocks provide no premium over real bonds)
        if erp < 0.0:
            # Check if action is a "long" position (RISK_ON, EASING)
            long_positions = {RegimeAction.RISK_ON, RegimeAction.EASING}
            
            if action in long_positions:
                # Scale penalty based on how negative the ERP is (capped at -10)
                penalty = -10.0 * min(abs(erp) / 2.0, 1.0)  # Scale from 0 to -10 as ERP goes from 0% to -2%
                return max(penalty, -10.0)  # Cap at -10 per day
        
        return 0.0  # No penalty if ERP >= 0% or Debt Service < 10%
    
    def _compute_liquidity_penalty(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: VALUATION TRAP FIX - Liquidity Normalization using Z-Score.
        
        Instead of raw Net Liquidity levels, use Z-Score (distance from 1-year moving average).
        This teaches the agent that absolute Fed balance sheet size matters less than the
        *velocity* of liquidity changes.
        
        Z-Score = (Current Net Liquidity - 1Y MA) / 1Y StdDev
        - Z-Score < -1.0: Liquidity significantly below normal → Penalize RISK_ON
        - Z-Score >= -1.0: Liquidity normal or above → No penalty
        
        Penalty structure (CAPPED at -10 per day):
        - Z-Score < -2.0: Severe liquidity drain → Penalize RISK_ON (-10.0)
        - Z-Score < -1.0: Moderate liquidity drain → Penalize RISK_ON (-5.0)
        """
        if action != RegimeAction.RISK_ON:
            return 0.0  # Only penalize RISK_ON
        
        # Calculate Net Liquidity Z-Score
        current_net_liq = state.net_liquidity
        
        # Update history
        self._net_liquidity_history.append(current_net_liq)
        if len(self._net_liquidity_history) > self._net_liquidity_window:
            self._net_liquidity_history.pop(0)  # Keep only last 252 days
        
        # Need at least 20 days to calculate meaningful Z-score
        if len(self._net_liquidity_history) < 20:
            # Fallback to 4W ROC if insufficient history
            net_liq_roc = state.net_liquidity_4w_roc
            if net_liq_roc < -5.0:
                return -10.0
            elif net_liq_roc < -2.0:
                return -5.0
            return 0.0
        
        # Calculate Z-Score
        mean_net_liq = np.mean(self._net_liquidity_history)
        std_net_liq = np.std(self._net_liquidity_history)
        
        if std_net_liq < 0.01:  # Avoid division by zero
            return 0.0
        
        z_score = (current_net_liq - mean_net_liq) / std_net_liq
        
        # Apply penalty based on Z-Score
        if z_score < -2.0:
            # Severe liquidity drain (2+ std devs below mean)
            return -10.0
        elif z_score < -1.0:
            # Moderate liquidity drain (1-2 std devs below mean)
            return -5.0
        
        return 0.0
    
    def _is_monster_growth_regime(self, state: MarketState) -> bool:
        """
        MACRO LOGIC: SOLVENCY-DRIVEN TACTICAL ALLOCATION - US Economic Exceptionalism Detection.
        
        Identifies periods of 'US Economic Exceptionalism' where:
        - Household Debt Service Ratio < 10% (strong balance sheets)
        - Real GDP Momentum > 2% (annualized YoY)
        
        This is the core of 'Solvency Greenlights': High valuations (CAPE > 25) are NOT a risk
        if Household Solvency is high and growth is strong. The agent must learn to ride the
        'Monster Rip' while using ERP and Volatility Surface as its only exit signals.
        
        NEW CRITERIA: Debt Service < 10% AND GDP Momentum > 2%
        This replaces the previous fiscal deficit check - solvency is the key signal.
        
        Returns:
            True if Monster Growth regime detected, False otherwise
        """
        # SOLVENCY GREENLIGHT: Debt Service < 10% (strong balance sheets)
        solvency_strong = state.household_debt_service_ratio < 10.0
        
        # GROWTH GREENLIGHT: Real GDP Momentum > 2% (annualized YoY)
        gdp_momentum_strong = state.real_gdp_momentum > 2.0
        
        # Monster Growth = Strong Solvency + Strong Growth
        return solvency_strong and gdp_momentum_strong
    
    def _compute_monster_growth_bonus(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: SOLVENCY GREENLIGHTS - Monster Bonus Reward.
        
        Grants a 'Monster Risk-On Reward' (+50) for staying in RISK_ON during Monster Growth periods,
        REGARDLESS of VIX, CAPE, or Liquidity drains. This rewards the 'US Economic Exceptionalism'
        and teaches the agent that High Solvency + Strong Growth = Ride the Rip.
        
        CONSOLIDATION: This combines the previous 'Goldilocks Bonus' and 'Monster Growth Bonus' into
        a single high-conviction RISK_ON reward. GOLDILOCKS regime removed - its utility merged into RISK_ON.
        
        The agent must learn: High valuations (CAPE > 25) are NOT a risk if:
        - Household Debt Service < 10% (strong balance sheets)
        - Real GDP Momentum > 2% (strong growth)
        
        Exit signals are ONLY: ERP < 0% OR Volatility Surface (VXV/VIX, Skew) indicating crisis.
        
        Reward structure:
        - Monster Growth regime detected AND action == RISK_ON: +50.0 bonus (Monster Risk-On Reward)
        - Monster Growth regime detected AND action == EASING: +25.0 bonus
        - Otherwise: 0.0
        """
        if not self._is_monster_growth_regime(state):
            return 0.0
        
        # Grant bonus for staying long during Monster Growth (regardless of VIX/CAPE/liquidity)
        if action == RegimeAction.RISK_ON:
            base_bonus = 50.0
            
            # THE CANARY RULE: BTC RSI < 30 reduces bonus by 30%
            if state.bitcoin_rsi_14d < 30.0:
                base_bonus = base_bonus * 0.7  # Reduce by 30%
                logger.debug(
                    f"Canary Rule: BTC RSI {state.bitcoin_rsi_14d:.1f} < 30, "
                    f"reducing Monster Growth Bonus from 50.0 to {base_bonus:.1f}"
                )
            
            logger.debug(
                f"Monster Growth Bonus: +{base_bonus:.1f} for RISK_ON "
                f"(Debt Service={state.household_debt_service_ratio:.2f}%, "
                f"GDP Momentum={state.real_gdp_momentum:.2f}%, "
                f"BTC RSI={state.bitcoin_rsi_14d:.1f})"
            )
            return base_bonus
        elif action == RegimeAction.EASING:
            # Partial bonus for easing during monster growth
            return 25.0
        
        return 0.0
    
    def _compute_wealth_flip_reward(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: VALUATION TRAP FIX - 'Wealth Flip' Reward (Regime Pivot Bonus).
        
        Rewards the agent for the specific skill of 'anticipating the rollover' by switching
        from RISK_ON to defensive positions (CASH/CRISIS) when:
        - Fed Model Spread < 1.0% (valuation compression)
        - Net Liquidity is declining (liquidity drain)
        
        This teaches the agent to recognize the combination of valuation compression + liquidity
        drain as a signal for regime change, not just static CAPE levels.
        
        Reward: +20.0 bonus for correct pivot
        """
        # Check if agent pivoted from RISK_ON to defensive
        # Use last_action (from previous step) as the "previous" action
        if self.last_action is None:
            return 0.0
        
        # Check for pivot: RISK_ON → CRISIS or RISK_OFF
        pivot_occurred = (
            self.last_action == RegimeAction.RISK_ON and
            action in {RegimeAction.CRISIS, RegimeAction.RISK_OFF}
        )
        
        if not pivot_occurred:
            return 0.0
        
        # Check conditions: Spread < 1.0% AND Net Liquidity declining
        spread = state.fed_model_spread
        net_liq_roc = state.net_liquidity_4w_roc
        
        if spread < 1.0 and net_liq_roc < -2.0:
            # Perfect pivot: valuation compression + liquidity drain
            logger.debug(
                f"Wealth Flip Reward: +20.0 for RISK_ON → {RegimeAction(action).name} "
                f"(Spread={spread:.2f}%, NetLiqROC={net_liq_roc:.2f}%)"
            )
            return 20.0
        
        return 0.0
    
    def _compute_front_running_reward(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Task 3 - Front-Running Reward for Crisis Prediction.
        
        When VXV/VIX ratio < 1 (inversion), this is a high-conviction signal for defensive
        allocation. The agent should switch to CRISIS or RISK_OFF before a 5% drawdown occurs.
        
        Reward structure:
        - VXV/VIX < 1.0 AND action in {CRISIS, RISK_OFF}: +10.0 bonus
        - Skew > 150 AND action in {CRISIS, RISK_OFF}: +5.0 bonus
        - If future drawdown > 5% AND agent predicted CRISIS/RISK_OFF: +15.0 bonus
        """
        reward = 0.0
        
        # Check VXV/VIX inversion signal
        if state.vxv_vix_ratio < 1.0:
            # Volatility term structure inverted (fear in near-term > long-term)
            if action in {RegimeAction.CRISIS, RegimeAction.RISK_OFF}:
                reward += 10.0  # Front-running bonus
        
        # Check Skew Index (tail risk signal)
        if state.skew_index > 150.0:
            # High skew = elevated tail risk
            if action in {RegimeAction.CRISIS, RegimeAction.RISK_OFF}:
                reward += 5.0  # Tail risk protection bonus
        
        # Check if agent predicted crisis before drawdown (validated in future)
        # This will be enhanced in _compute_reward() with future data
        return reward
    
    def _compute_negligence_penalty(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Tail-Risk Hardening - Negligence Penalty for Ignoring Exit Signals.
        
        With fewer action choices (6 regimes after GOLDILOCKS consolidation), the agent
        has no excuse for missing critical exit signals. This penalty enforces discipline
        when volatility surface indicates crisis.
        
        Penalty structure:
        - VXV/VIX < 1.0 (inversion) AND action == RISK_ON: -40.0 penalty
        - Skew > 150 AND action == RISK_ON: -20.0 penalty
        - Both conditions: -40.0 (VXV/VIX takes precedence as primary exit signal)
        
        This teaches the agent that RISK_ON must be abandoned when volatility surface
        indicates crisis, regardless of solvency or growth metrics.
        """
        penalty = 0.0
        
        # Primary exit signal: VXV/VIX inversion
        if state.vxv_vix_ratio < 1.0:
            # Volatility term structure inverted - crisis signal
            if action == RegimeAction.RISK_ON:
                logger.debug(
                    f"Negligence Penalty: -40.0 for RISK_ON during VXV/VIX inversion "
                    f"(VXV/VIX={state.vxv_vix_ratio:.3f})"
                )
                penalty = -40.0
                return penalty  # VXV/VIX inversion is the primary signal, return immediately
        
        # Secondary exit signal: High Skew (tail risk)
        if state.skew_index > 150.0:
            # Elevated tail risk
            if action == RegimeAction.RISK_ON:
                logger.debug(
                    f"Negligence Penalty: -20.0 for RISK_ON during high Skew "
                    f"(Skew={state.skew_index:.1f})"
                )
                penalty = -20.0
        
        return penalty
    
    def _compute_drawdown_avoidance(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Task 4 - Drawdown Avoidance Component of Strategic Utility.
        
        The agent should value 'not losing' as much as 'winning'. Apply a non-linear
        penalty for drawdowns exceeding 3%.
        
        Penalty structure:
        - Drawdown > 10%: Severe penalty (-30.0)
        - Drawdown > 5%: Strong penalty (-15.0)
        - Drawdown > 3%: Moderate penalty (-5.0)
        - Drawdown <= 3%: No penalty
        """
        # Calculate current drawdown from portfolio peak
        if self._portfolio_peak > 0:
            current_dd = (self._portfolio_peak - self.portfolio_value) / self._portfolio_peak
        else:
            current_dd = 0.0
        
        self._current_drawdown = current_dd
        
        # Non-linear penalty for drawdowns
        if current_dd > 0.10:  # > 10% drawdown
            return -30.0
        elif current_dd > 0.05:  # > 5% drawdown
            return -15.0
        elif current_dd > 0.03:  # > 3% drawdown
            return -5.0
        
        return 0.0
    
    def _compute_regime_consistency(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Task 4 - Regime Consistency Component of Strategic Utility.
        
        Reward the agent for identifying the correct regime (e.g., Bonds getting a bid
        during Crisis) even if the absolute return is small compared to a risky equity trade.
        
        Consistency checks:
        - CRISIS/RISK_OFF: Bonds should outperform (TLT return > SPY return)
        - INFLATION_SHOCK: Bonds should underperform (TLT return < 0)
        - EASING: Both should perform well
        - RISK_ON: Stocks should outperform (SPY return > TLT return)
        """
        # Get future returns to validate consistency
        if self.current_idx + self.lookahead_days >= len(self.market_data):
            return 0.0
        
        future_data = self.market_data.iloc[self.current_idx:self.current_idx + self.lookahead_days]
        
        if 'spy_return' in future_data.columns and 'tlt_return' in future_data.columns:
            spy_returns = future_data['spy_return'].dropna()
            tlt_returns = future_data['tlt_return'].dropna()
            
            if len(spy_returns) > 0 and len(tlt_returns) > 0:
                spy_compound = (1 + spy_returns).prod() - 1
                tlt_compound = (1 + tlt_returns).prod() - 1
                
                # Check consistency based on regime
                if action == RegimeAction.CRISIS or action == RegimeAction.RISK_OFF:
                    # Bonds should outperform in crisis
                    if tlt_compound > spy_compound:
                        return 5.0  # Correct defensive positioning
                    else:
                        return -2.0  # Wrong positioning
                
                elif action == RegimeAction.INFLATION_SHOCK:
                    # Bonds should underperform in inflation shock
                    if tlt_compound < 0:
                        return 5.0  # Correct inflation positioning
                    else:
                        return -2.0
                
                elif action == RegimeAction.EASING:
                    # Both should perform well in easing
                    if spy_compound > 0 and tlt_compound > 0:
                        return 5.0  # Correct easing positioning
                    else:
                        return -2.0
                
                elif action == RegimeAction.RISK_ON:
                    # Stocks should outperform in risk-on
                    if spy_compound > tlt_compound:
                        return 5.0  # Correct risk-on positioning
                    else:
                        return -2.0
        
        return 0.0
    
    def _compute_rare_regime_multiplier(self, action: int) -> float:
        """
        MACRO LOGIC: Technical Guardrail 1 - Rare Regime Multipliers.
        
        Make rare regimes (CRISIS, INFLATION_SHOCK) mathematically more attractive
        than the 'boring' TIGHTENING regime. This breaks the 100% bias.
        
        Multipliers:
        - CRISIS: 5.0x
        - INFLATION_SHOCK: 5.0x
        - RISK_OFF: 2.5x
        - Others: 1.0x (no multiplier)
        """
        multipliers = {
            RegimeAction.CRISIS: 5.0,
            RegimeAction.INFLATION_SHOCK: 5.0,
            RegimeAction.RISK_OFF: 2.5,
        }
        return multipliers.get(action, 1.0)
    
    def _compute_stagnation_penalty(self, action: int) -> float:
        """
        MACRO LOGIC: Technical Guardrail 2 - Regime Stagnation Penalty.
        
        If the agent selects the same regime for more than 10 consecutive days,
        apply a daily -1.0 penalty that scales linearly. This forces the agent to
        use the new 'Liquidity' and 'VXV/VIX' signals to justify staying in a position.
        
        Penalty: -1.0 per day after 10 consecutive days
        """
        if self.last_action == action:
            self._consecutive_same_regime += 1
        else:
            self._consecutive_same_regime = 1  # Reset on regime change
        
        if self._consecutive_same_regime > self._stagnation_penalty_threshold:
            # Linear scaling: -1.0 per day after threshold, capped at -2.0 per day (SCALED DOWN)
            excess_days = self._consecutive_same_regime - self._stagnation_penalty_threshold
            penalty = self._stagnation_penalty_per_day * excess_days
            return max(penalty, -2.0)  # Cap at -2.0 per day (SCALED DOWN from -10.0)
        
        return 0.0
    
    def _compute_stagflation_trigger(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Stagflation Trigger - Copper falling + Gold rising = stagflation risk.
        
        Stagflation (rising inflation + falling growth) is the worst macro environment.
        This trigger detects early signs by watching:
        - Copper falling (industrial demand declining)
        - Gold rising (inflation hedge demand)
        
        When detected, increases probability of INFLATION_SHOCK regime and penalizes RISK_ON.
        
        Reward structure:
        - Stagflation detected AND action == INFLATION_SHOCK: +10.0 bonus
        - Stagflation detected AND action == RISK_ON: -10.0 penalty
        """
        # Check for stagflation signals (copper down, gold up)
        copper_falling = state.copper_zscore_50d < -1.0
        gold_rising = state.gold_zscore_50d > 1.0
        
        if copper_falling and gold_rising:
            # Stagflation trigger detected
            if action == RegimeAction.INFLATION_SHOCK:
                return 10.0  # Reward for correct regime call
            elif action == RegimeAction.RISK_ON:
                return -10.0  # Penalty for ignoring stagflation signals
        
        return 0.0
    
    def _compute_breadth_check_penalty(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Breadth-Check Penalty - RSP vs SPY divergence warning.
        
        When equal-weight S&P 500 (RSP) diverges from cap-weight (SPY), it indicates
        narrow leadership which is often a late-cycle warning signal.
        
        If RSP is falling while SPY is rising, the rally lacks broad participation.
        This is a warning for RISK_ON positions.
        
        Penalty structure:
        - RSP momentum < 0 AND action == RISK_ON: Penalty scaled by divergence
        """
        # Calculate RSP-SPY divergence (breadth indicator)
        # Negative means RSP underperforming (narrow leadership)
        rsp_momentum = state.rsp_velocity_zscore
        
        # If RSP is significantly underperforming (negative velocity Z-score)
        # and agent is in RISK_ON, apply penalty
        if rsp_momentum < -1.0 and action == RegimeAction.RISK_ON:
            # Scale penalty by magnitude of underperformance
            penalty = max(-5.0, rsp_momentum * 2.0)  # Cap at -5.0
            return penalty
        
        return 0.0
    
    def _compute_defensive_pivot_multiplier(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Defensive Pivot Multiplier - XLU surge indicates rotation.
        
        When Utilities (XLU) outperform sharply, it signals defensive rotation.
        This is a leading indicator of risk-off sentiment before it shows in VIX.
        
        If XLU is surging, boost rewards for defensive regimes (CRISIS, RISK_OFF).
        
        Multiplier structure:
        - XLU velocity Z-score > 2.0 AND defensive action: 1.5x multiplier
        - XLU velocity Z-score > 1.0 AND defensive action: 1.25x multiplier
        - Otherwise: 1.0x (neutral)
        """
        xlu_surge = state.xlu_velocity_zscore
        defensive_actions = {RegimeAction.CRISIS, RegimeAction.RISK_OFF}
        
        if action in defensive_actions:
            if xlu_surge > 2.0:
                return 1.5  # Strong defensive signal - 50% boost
            elif xlu_surge > 1.0:
                return 1.25  # Moderate defensive signal - 25% boost
        
        return 1.0  # Neutral multiplier
    
    def _compute_reward_portfolio(self, action: int, state: MarketState) -> float:
        """
        MACRO LOGIC: Reward based on Sharpe Ratio (Return / Volatility) instead of raw returns.
        
        This prevents the agent from 'gambling' during volatility spikes. In real markets,
        high returns during high volatility periods are often followed by sharp reversals.
        Sharpe Ratio rewards risk-adjusted returns, making the agent more resilient to tail-risk.
        
        Strategy mapping:
        - CRISIS: Long bonds, hedge stocks (risk-off)
        - INFLATION_SHOCK: Short bonds, neutral stocks
        - TIGHTENING: Short bonds, defensive stocks
        - EASING: Long bonds, long stocks
        - RISK_OFF: Long bonds, hedge stocks
        - RISK_ON: Long stocks, neutral bonds (captures "good times" including theoretical Goldilocks)
        
        NO LOOKAHEAD BIAS: Uses future returns ONLY for reward calculation, not in observation.
        """
        # Get future returns (lookahead) - ONLY for reward, NOT in observation
        if self.current_idx + self.lookahead_days >= len(self.market_data):
            return 0.0
        
        future_data = self.market_data.iloc[self.current_idx:self.current_idx + self.lookahead_days]
        
        # Use COMPOUND returns (more accurate for multi-day periods)
        # Formula: (1+r1)*(1+r2)*...*(1+rn) - 1
        if 'spy_return' in future_data.columns:
            spy_returns = future_data['spy_return'].dropna()
            if len(spy_returns) > 0:
                # Compound return: product of (1 + return) minus 1
                future_spy_return = (1 + spy_returns).prod() - 1
                # Clip extreme values (likely data errors)
                future_spy_return = np.clip(future_spy_return, -0.50, 0.50)  # Cap at ±50% for 5 days
                # Calculate volatility (std of returns)
                spy_volatility = spy_returns.std() * np.sqrt(252)  # Annualized volatility
                spy_volatility = max(spy_volatility, 0.01)  # Avoid division by zero
            else:
                future_spy_return = 0.0
                spy_volatility = 0.01
        else:
            future_spy_return = 0.0
            spy_volatility = 0.01
        
        if 'tlt_return' in future_data.columns:
            tlt_returns = future_data['tlt_return'].dropna()
            if len(tlt_returns) > 0:
                # Compound return: product of (1 + return) minus 1
                future_tlt_return = (1 + tlt_returns).prod() - 1
                # Clip extreme values (likely data errors)
                future_tlt_return = np.clip(future_tlt_return, -0.30, 0.30)  # Cap at ±30% for 5 days (bonds less volatile)
                # Calculate volatility (std of returns)
                tlt_volatility = tlt_returns.std() * np.sqrt(252)  # Annualized volatility
                tlt_volatility = max(tlt_volatility, 0.01)  # Avoid division by zero
            else:
                future_tlt_return = 0.0
                tlt_volatility = 0.01
        else:
            future_tlt_return = 0.0
            tlt_volatility = 0.01
        
        # Strategy returns based on predicted regime
        strategy_returns = {
            RegimeAction.CRISIS: future_tlt_return * 0.7 - future_spy_return * 0.3,  # Long bonds, hedge stocks
            RegimeAction.INFLATION_SHOCK: -future_tlt_return * 0.6 + future_spy_return * 0.4,  # Short bonds
            RegimeAction.TIGHTENING: -future_tlt_return * 0.5 + future_spy_return * 0.2,  # Short bonds, defensive
            RegimeAction.EASING: future_tlt_return * 0.5 + future_spy_return * 0.5,  # Long both
            RegimeAction.RISK_OFF: future_tlt_return * 0.7 - future_spy_return * 0.3,  # Long bonds, hedge stocks
            RegimeAction.RISK_ON: future_spy_return * 0.8 + future_tlt_return * 0.2,  # Long stocks (captures "good times")
        }
        
        raw_return = strategy_returns.get(action, 0.0)
        
        # MACRO LOGIC: Use CORRECT Sharpe Ratio calculation
        # Portfolio volatility should be based on FIXED portfolio weights, not strategy return magnitude
        # Each regime has fixed weights (e.g., CRISIS: 70% bonds, 30% stocks)
        
        # Get portfolio weights for this regime
        # Note: For volatility calculation, we use absolute values (volatility is always positive)
        # The sign is already handled in strategy_returns calculation
        portfolio_weights = {
            RegimeAction.CRISIS: (0.7, 0.3),  # 70% bonds, 30% stocks (hedged)
            RegimeAction.INFLATION_SHOCK: (0.6, 0.4),  # 60% short bonds (abs), 40% stocks
            RegimeAction.TIGHTENING: (0.5, 0.2),  # 50% short bonds (abs), 20% stocks
            RegimeAction.EASING: (0.5, 0.5),  # 50% bonds, 50% stocks
            RegimeAction.RISK_OFF: (0.7, 0.3),  # 70% bonds, 30% stocks (hedged)
            RegimeAction.RISK_ON: (0.2, 0.8),  # 20% bonds, 80% stocks (captures "good times")
        }
        
        bond_weight, stock_weight = portfolio_weights.get(action, (0.5, 0.5))
        # Use absolute values for volatility (volatility is always positive, regardless of long/short)
        bond_weight_abs = abs(bond_weight)
        stock_weight_abs = abs(stock_weight)
        
        # CORRECT portfolio volatility calculation:
        # For a portfolio with weights w1, w2 and volatilities σ1, σ2:
        # σ_portfolio = sqrt(w1^2 * σ1^2 + w2^2 * σ2^2 + 2*w1*w2*ρ*σ1*σ2)
        # Simplified (assuming correlation ≈ 0 for regime-based strategies):
        # σ_portfolio = sqrt(w1^2 * σ1^2 + w2^2 * σ2^2)
        
        # Get correlation if available (for more accurate calculation)
        correlation = state.spy_tlt_corr if hasattr(state, 'spy_tlt_corr') else 0.0
        correlation = np.clip(correlation, -1.0, 1.0)
        
        # Calculate portfolio volatility using correct formula
        # Use absolute weights for volatility (volatility is always positive)
        portfolio_variance = (
            (bond_weight_abs ** 2) * (tlt_volatility ** 2) +
            (stock_weight_abs ** 2) * (spy_volatility ** 2) +
            2 * bond_weight_abs * stock_weight_abs * correlation * tlt_volatility * spy_volatility
        )
        portfolio_volatility = np.sqrt(max(portfolio_variance, 0.0001))  # Avoid division by zero
        
        # Sharpe Ratio: Return / Volatility (risk-adjusted return)
        # For 5-day period, annualize by sqrt(252/5)
        if portfolio_volatility > 0.001:
            sharpe_ratio = (raw_return / portfolio_volatility) * np.sqrt(252.0 / self.lookahead_days)
        else:
            sharpe_ratio = 0.0
        
        # Scale Sharpe Ratio to reward units
        # Typical Sharpe: -2 to +2, scale to -50 to +50 reward range
        sharpe_reward = sharpe_ratio * 25.0  # Scale: Sharpe 1.0 = 25.0 reward
        
        # STRATEGIC ENHANCEMENT: Task 4 - Strategic Utility Score
        # Utility = (0.4 * Sharpe) + (0.4 * Drawdown_Avoidance) + (0.2 * Regime_Consistency)
        drawdown_reward = self._compute_drawdown_avoidance(action, state)
        consistency_reward = self._compute_regime_consistency(action, state)
        
        # Normalize components to similar scales
        # Sharpe: -50 to +50, Drawdown: -30 to 0, Consistency: -2 to +5
        # Scale to 0-100 range for utility calculation
        sharpe_normalized = (sharpe_reward + 50.0) / 100.0  # 0-1 range
        drawdown_normalized = (drawdown_reward + 30.0) / 30.0  # 0-1 range (inverted)
        consistency_normalized = (consistency_reward + 2.0) / 7.0  # 0-1 range
        
        # Strategic Utility Score (weighted combination)
        utility_score = (
            0.4 * sharpe_normalized +
            0.4 * drawdown_normalized +
            0.2 * consistency_normalized
        )
        
        # Scale utility back to reward range (-50 to +50)
        reward = (utility_score - 0.5) * 100.0  # Center at 0, scale to ±50
        
        # Clip final reward to prevent extreme values from breaking training
        reward = np.clip(reward, -50.0, 50.0)  # Cap rewards at ±50
        
        return reward
    
    def _compute_reward_accuracy(self, action: int, state: MarketState) -> float:
        """
        Reward based on prediction accuracy over lookahead period.
        
        Checks if predicted regime matches actual market behavior:
        - High volatility + negative returns = CRISIS
        - High inflation indicators = INFLATION_SHOCK
        - Rising rates = TIGHTENING
        - Falling rates = EASING
        - Negative correlation + stress = RISK_OFF
        - Positive correlation + low vol = RISK_ON (captures "good times" including theoretical Goldilocks)
        """
        if self.current_idx + self.lookahead_days >= len(self.market_data):
            return 0.0
        
        future_data = self.market_data.iloc[self.current_idx:self.current_idx + self.lookahead_days]
        
        # Compute actual market behavior
        avg_vix = future_data['vix'].mean() if 'vix' in future_data.columns else state.vix
        avg_move = future_data['move_index'].mean() if 'move_index' in future_data.columns else state.move_index
        spy_return = future_data['spy_return'].sum() if 'spy_return' in future_data.columns else 0.0
        tlt_return = future_data['tlt_return'].sum() if 'tlt_return' in future_data.columns else 0.0
        correlation = future_data['spy_tlt_corr'].mean() if 'spy_tlt_corr' in future_data.columns else state.spy_tlt_corr
        
        # Determine actual regime from market behavior
        actual_regime = self._infer_regime_from_market(
            avg_vix, avg_move, spy_return, tlt_return, correlation, state
        )
        
        # Reward: +1 if correct, -0.5 if wrong
        if action == actual_regime:
            return 1.0
        else:
            return -0.5
    
    def _infer_regime_from_market(
        self,
        vix: float,
        move: float,
        spy_return: float,
        tlt_return: float,
        correlation: float,
        state: MarketState,
    ) -> int:
        """Infer regime from actual market behavior (no labels needed)."""
        # High volatility + negative returns = CRISIS
        if (vix > 25 or move > 100) and spy_return < -0.05:
            return RegimeAction.CRISIS
        
        # High inflation + rising rates = INFLATION_SHOCK
        if state.cpi_yoy > 5.0 and state.fed_funds > 3.0:
            return RegimeAction.INFLATION_SHOCK
        
        # Rising rates = TIGHTENING
        if state.fed_funds > 2.0 and state.curve_10y2y < 0.5:
            return RegimeAction.TIGHTENING
        
        # Falling rates = EASING
        if state.fed_funds < 1.0 and state.curve_10y2y > 0.5:
            return RegimeAction.EASING
        
        # Negative correlation + stress = RISK_OFF
        if correlation < -0.3 and (vix > 20 or move > 80):
            return RegimeAction.RISK_OFF
        
        # Low vol + good conditions = RISK_ON (captures theoretical Goldilocks)
        # MACRO LOGIC: GOLDILOCKS removed - the moment markets recognize "Goldilocks",
        # conditions shift. RISK_ON effectively captures the "good times" state.
        if vix < 15 and move < 60 and state.cpi_yoy < 3.0:
            return RegimeAction.RISK_ON
        
        # Default: RISK_ON
        return RegimeAction.RISK_ON
    
    def _compute_reward_transition(self, action: int, state: MarketState) -> float:
        """
        Reward for correctly predicting regime transitions.
        
        Checks if action predicts a transition and if transition actually occurs.
        """
        if self.current_idx + self.lookahead_days >= len(self.market_data):
            return 0.0
        
        # Check if regime changed in lookahead period
        current_state = self._get_state()
        future_data = self.market_data.iloc[self.current_idx:self.current_idx + self.lookahead_days]
        
        # Infer future regime
        future_vix = future_data['vix'].mean() if 'vix' in future_data.columns else state.vix
        future_move = future_data['move_index'].mean() if 'move_index' in future_data.columns else state.move_index
        future_spy_return = future_data['spy_return'].sum() if 'spy_return' in future_data.columns else 0.0
        future_tlt_return = future_data['tlt_return'].sum() if 'tlt_return' in future_data.columns else 0.0
        future_correlation = future_data['spy_tlt_corr'].mean() if 'spy_tlt_corr' in future_data.columns else state.spy_tlt_corr
        
        future_state = MarketState(
            date=state.date,
            move_percentile=state.move_percentile,
            vix_percentile=state.vix_percentile,
            move_vix_ratio=state.move_vix_ratio,
            fed_funds=state.fed_funds,
            curve_10y2y=state.curve_10y2y,
            real_rate=state.real_rate,
            cpi_yoy=state.cpi_yoy,
            cpi_momentum=state.cpi_momentum,
            spy_tlt_corr=future_correlation,
            fed_hawkish_score=state.fed_hawkish_score,
            fed_rate_direction=state.fed_rate_direction,
            fed_inflation_concern=state.fed_inflation_concern,
            vix_acceleration=state.vix_acceleration,
            curve_slope_change=state.curve_slope_change,
            hy_spread_change=state.hy_spread_change,
            vix=future_vix,
            move_index=future_move,
        )
        
        future_regime = self._infer_regime_from_market(
            future_vix, future_move, future_spy_return, future_tlt_return, future_correlation, future_state
        )
        
        # Reward for predicting transition correctly
        if self.last_action is not None:
            if action != self.last_action:  # Predicted transition
                if future_regime != self.last_action:  # Transition actually occurred
                    return 1.0  # Correct transition prediction
                else:
                    return -0.3  # False transition prediction
            else:  # Predicted no transition
                if future_regime == self.last_action:  # No transition occurred
                    return 0.5  # Correct stability prediction
                else:
                    return -0.5  # Missed transition
        
        return 0.0
    
    def _compute_reward_diversity(self, action: int) -> float:
        """
        Compute diversity reward component.
        Uses entropy of action distribution to encourage regime diversity.
        """
        # Update action history
        self._action_history.append(action)
        if len(self._action_history) > self._adaptive_window_size:
            self._action_history = self._action_history[-self._adaptive_window_size:]
        
        # Update exponential moving average of action frequencies
        # Initialize if needed
        if len(self._action_history) == 1:
            self._action_frequency_ema = {i: 1.0/7.0 for i in range(7)}
        
        # Calculate current frequency
        action_counts = {}
        for a in self._action_history:
            action_counts[a] = action_counts.get(a, 0) + 1
        total_actions = len(self._action_history)
        
        if total_actions > 0:
            current_frequency = action_counts.get(action, 0) / total_actions
            # Update EMA: new_ema = alpha * current + (1 - alpha) * old_ema
            self._action_frequency_ema[action] = (
                self._ema_alpha * current_frequency + 
                (1 - self._ema_alpha) * self._action_frequency_ema[action]
            )
        
        # Calculate entropy of action distribution (diversity metric)
        # Higher entropy = more diverse = better
        entropy = 0.0
        for freq in self._action_frequency_ema.values():
            if freq > 0:
                entropy -= freq * math.log(freq + 1e-10)
        
        # Normalize entropy (max entropy = log(7) for uniform distribution)
        max_entropy = math.log(7)
        normalized_entropy = entropy / max_entropy if max_entropy > 0 else 0.0
        
        # Diversity reward: scale to 0-10 range
        diversity_reward = normalized_entropy * 10.0
        
        return diversity_reward
    
    def _compute_adaptive_shaping(self, action: int) -> float:
        """
        IMPROVEMENT 1: STRENGTHENED adaptive reward shaping based on recent action distribution.
        
        FIXED: Increased penalties and bonuses, faster EMA, hard threshold at 50%.
        
        - If regime > 50% of recent actions: HARD penalty (-15.0)
        - If regime > 30% of recent actions: apply penalty (-10.0)
        - If regime < 5% of recent actions: apply bonus (+10.0)
        - Uses exponential moving average (alpha=0.3) for faster adaptation
        """
        if len(self._action_history) < 10:  # Need some history
            return 0.0
        
        # Get current EMA frequency for this action (6 regimes after GOLDILOCKS consolidation)
        action_frequency = self._action_frequency_ema.get(action, 1.0/6.0)
        
        # STRENGTHENED adaptive shaping (6-regime world)
        # RISK_ON threshold increased to 50% since it now captures previous Goldilocks states
        if action == RegimeAction.RISK_ON:
            # RISK_ON can be up to 50% without penalty (captures "good times" including Goldilocks)
            if action_frequency > 0.50:  # SEVERE over-represented (>50%) - HARD penalty
                penalty = -15.0 * (action_frequency - 0.50) / 0.50  # Scale penalty: max -15.0 at 100%
                return penalty
            elif action_frequency > 0.40:  # Over-represented (>40%, but <50% is OK for RISK_ON)
                penalty = -5.0 * (action_frequency - 0.40) / 0.10  # Light penalty: max -5.0 at 50%
                return penalty
        else:
            # Other regimes: standard thresholds
            if action_frequency > 0.50:  # SEVERE over-represented (>50%) - HARD penalty
                penalty = -15.0 * (action_frequency - 0.50) / 0.50  # Scale penalty: max -15.0 at 100%
                return penalty
            elif action_frequency > 0.30:  # Over-represented (>30%)
                penalty = -10.0 * (action_frequency - 0.30) / 0.20  # Scale penalty: max -10.0 at 50%
                return penalty
        
        # Under-represented bonus (applies to all regimes)
        if action_frequency < 0.05:  # Under-represented (<5%)
            bonus = 10.0 * (0.05 - action_frequency) / 0.05  # Scale bonus: max +10.0 at 0%
            return bonus
        
        return 0.0  # Balanced
    
    def _compute_regime_flip_penalty(self, action: int, current_step: int) -> float:
        """
        MACRO LOGIC: Real-world trading friction - 5 basis points slippage cost.
        
        FIXED: Only penalize RAPID flips (< 3 days) to allow exploration.
        This prevents 'flickering' while still allowing regime changes when needed.
        
        In real markets, changing regime predictions frequently incurs:
        - Bid-ask spreads
        - Market impact
        - Transaction costs
        
        But we need to allow exploration, so only penalize rapid flips.
        """
        if self._last_regime_action is None:
            # First action, no flip penalty
            self._last_regime_action = action
            self._last_regime_change_step = current_step
            return 0.0
        
        if action != self._last_regime_action:
            # Regime flip occurred
            steps_since_last_flip = current_step - self._last_regime_change_step
            
            # Only penalize RAPID flips (< 3 days = 3 steps)
            if steps_since_last_flip < 3:
                # Rapid flip - apply slippage penalty
                # 5 bps = 0.05% = 0.0005
                # Scale to reward units: 0.0005 * 100 = 0.05
                flip_penalty = -(self._regime_flip_penalty_bps / 100.0) * 100.0
                self._last_regime_action = action
                self._last_regime_change_step = current_step
                return flip_penalty
            else:
                # Normal regime change (>= 3 days) - no penalty (allows exploration)
                self._last_regime_action = action
                self._last_regime_change_step = current_step
                return 0.0
        else:
            # No regime flip, no penalty
            return 0.0
    
    def _compute_reward(self, action: int) -> float:
        """
        STRATEGIC ENHANCEMENT: Multi-objective reward with strategic capital allocation.
        
        Primary Components:
        - Strategic Utility Score (40%): Sharpe + Drawdown Avoidance + Regime Consistency
        - Diversity Reward (30%): Entropy-based regime diversity
        - Transition Reward (10%): Regime transition prediction accuracy
        
        Strategic Penalties/Bonuses:
        - Valuation Penalty: Mean reversion penalty for extreme valuations (Task 1)
        - Liquidity Penalty: Penalize RISK_ON when liquidity declining (Task 2)
        - Front-Running Reward: Bonus for crisis prediction (Task 3)
        - Rare Regime Multiplier: 5x for CRISIS/INFLATION_SHOCK (Technical 1)
        - Stagnation Penalty: Penalty for >10 days same regime (Technical 2)
        - Adaptive Shaping: Dynamic penalties/bonuses for action distribution
        - Regime Flip Penalty: Trading friction (5 bps for rapid flips)
        """
        state = self._get_state()
        
        # Primary: Strategic Utility Score (Task 4)
        if self.reward_type == "portfolio":
            portfolio_reward = self._compute_reward_portfolio(action, state)
        elif self.reward_type == "accuracy":
            portfolio_reward = self._compute_reward_accuracy(action, state)
        elif self.reward_type == "transition":
            portfolio_reward = self._compute_reward_transition(action, state)
        else:
            portfolio_reward = 0.0
        
        # Secondary: Diversity reward (entropy-based)
        diversity_reward = self._compute_reward_diversity(action)
        
        # Tertiary: Transition reward
        transition_reward = self._compute_reward_transition(action, state)
        
        # STRATEGIC ENHANCEMENTS: Task 1-3
        valuation_penalty = self._compute_valuation_penalty(action, state)
        liquidity_penalty = self._compute_liquidity_penalty(action, state)
        front_running_reward = self._compute_front_running_reward(action, state)
        wealth_flip_reward = self._compute_wealth_flip_reward(action, state)  # VALUATION TRAP FIX
        
        # MONSTER GROWTH ENHANCEMENT: Monster Risk-On Reward (consolidated from Goldilocks + Monster Growth)
        monster_growth_bonus = self._compute_monster_growth_bonus(action, state)
        
        # COMMODITIES/CRYPTO: Stagflation Trigger (increases INFLATION_SHOCK probability)
        stagflation_adjustment = self._compute_stagflation_trigger(action, state)
        
        # SECTOR ROTATION: Breadth-Check and Defensive-Pivot
        breadth_check_penalty = self._compute_breadth_check_penalty(action, state)
        defensive_pivot_multiplier = self._compute_defensive_pivot_multiplier(action, state)
        
        # TAIL-RISK HARDENING: Negligence penalty for ignoring exit signals
        negligence_penalty = self._compute_negligence_penalty(action, state)
        
        # TECHNICAL GUARDRAILS
        rare_regime_multiplier = self._compute_rare_regime_multiplier(action)
        stagnation_penalty = self._compute_stagnation_penalty(action)
        
        # Adaptive shaping (applied to portfolio reward, adjusted for 6-regime world)
        adaptive_shaping = self._compute_adaptive_shaping(action)
        
        # Regime flip penalty (real-world trading friction)
        flip_penalty = self._compute_regime_flip_penalty(action, self.current_idx)
        
        # STRATEGIC REWARD COMPOSITION:
        # Base: 0.4*Utility + 0.3*Diversity + 0.1*Transition
        base_reward = (
            0.4 * portfolio_reward +
            0.3 * diversity_reward +
            0.1 * transition_reward
        )
        
        # Apply rare regime multiplier (Technical Guardrail 1)
        base_reward *= rare_regime_multiplier
        
        # Apply defensive pivot multiplier to portfolio reward (before composition)
        if defensive_pivot_multiplier != 1.0:
            portfolio_reward = portfolio_reward * defensive_pivot_multiplier
            # Recalculate base reward with adjusted portfolio reward
            base_reward = (
                0.4 * portfolio_reward +
                0.3 * diversity_reward +
                0.1 * transition_reward
            ) * rare_regime_multiplier
        
        # Add strategic penalties/bonuses
        strategic_adjustments = (
            valuation_penalty +
            liquidity_penalty +
            front_running_reward +
            wealth_flip_reward +  # VALUATION TRAP FIX: Regime pivot bonus
            monster_growth_bonus +  # MONSTER GROWTH: Monster Risk-On Reward (consolidated)
            stagflation_adjustment +  # COMMODITIES/CRYPTO: Stagflation Trigger
            breadth_check_penalty +  # SECTOR ROTATION: Breadth-Check divergence warning
            negligence_penalty +  # TAIL-RISK HARDENING: Penalty for ignoring exit signals
            stagnation_penalty +
            adaptive_shaping +
            flip_penalty
        )
        
        total_reward = base_reward + strategic_adjustments
        
        # Update portfolio tracking for drawdown calculation
        if self.reward_type == "portfolio":
            # Simulate portfolio value change (simplified)
            portfolio_change = portfolio_reward / 100.0  # Convert reward to return
            self.portfolio_value *= (1.0 + portfolio_change)
            if self.portfolio_value > self._portfolio_peak:
                self._portfolio_peak = self.portfolio_value
        
        return total_reward
    
    def reset(
        self,
        seed: Optional[int] = None,
        options: Optional[Dict] = None,
    ) -> Tuple[np.ndarray, Dict]:
        """Reset environment to start of episode."""
        super().reset(seed=seed)
        
        # Start at beginning or random point
        if options and "start_idx" in options:
            self.current_idx = options["start_idx"]
        else:
            # Random start (but not too close to end)
            max_start = len(self.market_data) - self.lookahead_days - 1
            self.current_idx = np.random.randint(0, max(1, max_start))
        
        self.last_action = None
        self.episode_rewards = []
        self.episode_actions = []
        self.episode_dates = []
        self.portfolio_value = 1.0
        self.position = "neutral"
        
        # Reset adaptive reward shaping state (6 regimes after GOLDILOCKS consolidation)
        self._action_history = []
        self._action_frequency_ema = {i: 1.0/6.0 for i in range(6)}
        
        # Reset regime flip tracking
        self._last_regime_action = None
        self._last_regime_change_step = 0
        
        # STRATEGIC ENHANCEMENT: Reset stagnation tracking
        self._consecutive_same_regime = 0
        
        # STRATEGIC ENHANCEMENT: Reset drawdown tracking
        self._portfolio_peak = 1.0
        self._current_drawdown = 0.0
        self._recent_drawdowns = []
        
        # VALUATION TRAP FIX: Reset tracking
        self._previous_action = None
        self._net_liquidity_history = []  # Reset Z-score history
        
        return self._get_observation(), {}
    
    def step(self, action: int) -> Tuple[np.ndarray, float, bool, bool, Dict]:
        """
        Take a step in the environment.
        
        Args:
            action: Regime classification (0-5) - can be int or numpy array
                   0=CRISIS, 1=INFLATION_SHOCK, 2=TIGHTENING, 3=EASING, 4=RISK_OFF, 5=RISK_ON
            
        Returns:
            observation, reward, terminated, truncated, info
        """
        # Convert action to int if it's a numpy array
        if isinstance(action, (np.ndarray, np.integer)):
            action = int(action.item() if hasattr(action, 'item') else action)
        elif isinstance(action, (list, tuple)):
            action = int(action[0])
        else:
            action = int(action)
        
        # Ensure action is in valid range (6 regimes: 0-5)
        action = max(0, min(5, action))
        
        # Compute reward based on actual market outcomes
        reward = self._compute_reward(action)
        self.episode_rewards.append(reward)
        self.episode_actions.append(action)
        
        state = self._get_state()
        self.episode_dates.append(state.date)
        
        # Store last action (for next step's observation)
        self.last_action = action
        
        # VALUATION TRAP FIX: Track previous action for wealth flip detection
        # (Update AFTER reward computation so wealth_flip_reward can use it)
        if self._previous_action is None:
            self._previous_action = action
        else:
            # Update after computing reward (so wealth flip can detect pivot)
            pass  # Will update at end of step
        
        # Move to next state
        self.current_idx += 1
        
        # Check if done
        terminated = self.current_idx >= len(self.market_data) - self.lookahead_days
        truncated = False
        
        # Get next observation
        if not terminated:
            obs = self._get_observation()
        else:
            obs = np.zeros(self.observation_space.shape, dtype=np.float32)
        
        # VALUATION TRAP FIX: Update previous action AFTER reward computation
        self._previous_action = action
        
        # Info
        info = {
            "date": state.date,
            "action": action,
            "action_name": RegimeAction(action).name,
            "reward": reward,
            "episode_reward": sum(self.episode_rewards),
        }
        
        # Log transition matrix at episode end (6 regimes)
        if terminated or truncated:
            transition_matrix = self._compute_transition_matrix()
            info["transition_matrix"] = transition_matrix
            info["num_regimes"] = 6  # After GOLDILOCKS consolidation
        
        return obs, reward, terminated, truncated, info
    
    def _compute_transition_matrix(self) -> Dict[str, Any]:
        """
        Compute regime transition matrix for the episode (6 regimes).
        
        Returns a dictionary with transition counts and percentages for logging.
        """
        if len(self.episode_actions) < 2:
            return {}
        
        # Initialize 6x6 transition matrix
        transitions = {i: {j: 0 for j in range(6)} for i in range(6)}
        
        # Count transitions
        for i in range(len(self.episode_actions) - 1):
            from_action = self.episode_actions[i]
            to_action = self.episode_actions[i + 1]
            transitions[from_action][to_action] += 1
        
        # Convert to readable format
        matrix = {}
        for from_action in range(6):
            from_name = RegimeAction(from_action).name
            total_from = sum(transitions[from_action].values())
            
            if total_from > 0:
                matrix[from_name] = {}
                for to_action in range(6):
                    to_name = RegimeAction(to_action).name
                    count = transitions[from_action][to_action]
                    pct = (count / total_from * 100) if total_from > 0 else 0.0
                    matrix[from_name][to_name] = {
                        "count": count,
                        "percentage": round(pct, 1)
                    }
        
        return matrix
    
    def render(self):
        """Render current state."""
        if self.render_mode != "human":
            return
        
        if self.current_idx > 0:
            state = self._get_state()
            action = self.episode_actions[-1] if self.episode_actions else None
            
            print(f"Date: {state.date}")
            print(f"  VIX: {state.vix:.2f}, MOVE: {state.move_index:.2f}")
            print(f"  Fed Hawkish: {state.fed_hawkish_score:.2f}")
            if action is not None:
                print(f"  Predicted: {RegimeAction(action).name}")
            if self.episode_rewards:
                print(f"  Reward: {self.episode_rewards[-1]:.3f}")
                print(f"  Episode Total: {sum(self.episode_rewards):.3f}")


def create_rl_environment_from_data(
    market_data: pd.DataFrame,
    reward_type: str = "portfolio",
    lookahead_days: int = 5,
) -> TrueRLMarketEnvironment:
    """
    Create RL environment from market data.
    
    Args:
        market_data: DataFrame with market features and returns
        reward_type: "portfolio", "accuracy", or "transition"
        lookahead_days: Days to look ahead for delayed rewards
    """
    return TrueRLMarketEnvironment(
        market_data=market_data,
        reward_type=reward_type,
        lookahead_days=lookahead_days,
    )

