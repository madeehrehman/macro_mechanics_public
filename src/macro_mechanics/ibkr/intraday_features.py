"""
Intraday Feature Engineering for SOTA RL Agent

PHILOSOPHY: Not all market minutes are equal weight.
- Opening 15-30 mins: Gap analysis, opening range, futures distance
- Mid-day: Cross-asset rotation detection, trend continuation
- Last hour: Institutional positioning, reversal signals
- Closing 15-30 mins: MOC imbalances, final positioning

KEY INSIGHT: Cross-asset reversals at near time points = leading indicators.
When XLK diverges from XLU at 10:30am, that's a regime signal.

TIME WEIGHTS (relative importance):
- 09:30-10:00 (Open):     3.0x  - Opening dynamics critical
- 10:00-11:00:            1.5x  - Early trend establishment
- 11:00-14:00 (Mid-day):  1.0x  - Noise, lunch lull
- 14:00-15:00:            1.5x  - Afternoon reversal zone
- 15:00-15:30:            2.0x  - Last hour positioning
- 15:30-16:00 (Close):    3.0x  - MOC, final positioning

MACRO DATA: Stays daily (Fed data is weekly/monthly anyway)
MARKET DATA: Intraday 5-min bars for rotation signals
"""

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


# Time weights for different market periods
TIME_WEIGHTS = {
    # (start_time, end_time): weight
    (time(9, 30), time(10, 0)):  3.0,   # Opening dynamics
    (time(10, 0), time(11, 0)):  1.5,   # Early trend
    (time(11, 0), time(14, 0)):  1.0,   # Mid-day (baseline)
    (time(14, 0), time(15, 0)):  1.5,   # Afternoon reversal zone
    (time(15, 0), time(15, 30)): 2.0,   # Last hour start
    (time(15, 30), time(16, 0)): 3.0,   # Closing dynamics
}

# SECOND-BAR CRITICAL PERIODS
# These periods get second-level resolution for micro-structure signals
SECOND_BAR_PERIODS = {
    # Opening micro-structure (first 5 minutes = 300 seconds)
    'open_micro': {
        'start': time(9, 30),
        'end': time(9, 35),
        'reason': 'Opening auction, gap fill dynamics, first 5-min range',
    },
    # First reversal zone (30 mins in)
    'first_reversal': {
        'start': time(10, 0),
        'end': time(10, 5),
        'reason': 'Common reversal point, European market overlap',
    },
    # FOMC/news windows (dynamic, based on events)
    'event_window': {
        'start': None,  # Set dynamically
        'end': None,
        'reason': 'Fed announcements, economic data releases',
    },
    # Power hour start
    'power_hour': {
        'start': time(15, 0),
        'end': time(15, 5),
        'reason': 'Last hour positioning begins',
    },
    # Closing micro-structure (last 5 minutes)
    'close_micro': {
        'start': time(15, 55),
        'end': time(16, 0),
        'reason': 'MOC imbalances, final prints, institutional positioning',
    },
}


# Key instruments for intraday tracking
INTRADAY_INSTRUMENTS = {
    # Core indices
    'SPY': {'weight': 1.0, 'role': 'benchmark'},
    'QQQ': {'weight': 1.0, 'role': 'growth'},
    'IWM': {'weight': 0.8, 'role': 'small_cap'},
    
    # Sector rotation signals
    'XLK': {'weight': 1.0, 'role': 'tech'},          # Growth/Risk-on
    'XLY': {'weight': 1.0, 'role': 'discretionary'}, # Consumer risk
    'XLP': {'weight': 1.0, 'role': 'staples'},       # Defensive
    'XLU': {'weight': 1.0, 'role': 'utilities'},     # Defensive/Yield
    'XLF': {'weight': 0.8, 'role': 'financials'},    # Rate sensitivity
    'XLE': {'weight': 0.8, 'role': 'energy'},        # Inflation
    
    # Bonds (critical for rotation)
    'TLT': {'weight': 1.0, 'role': 'long_bonds'},    # Risk-off signal
    'IEF': {'weight': 0.8, 'role': 'mid_bonds'},     # Intermediate
    'HYG': {'weight': 1.0, 'role': 'credit'},        # Credit risk
    
    # Commodities
    'GLD': {'weight': 1.0, 'role': 'gold'},          # Safe haven
    'USO': {'weight': 0.8, 'role': 'oil'},           # Inflation/Growth
    
    # Volatility
    'VIX': {'weight': 1.0, 'role': 'volatility'},    # Fear gauge
}


@dataclass
class IntradayBar:
    """Single intraday bar for an instrument."""
    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    vwap: float = 0.0
    
    @property
    def time_weight(self) -> float:
        """Get time weight for this bar."""
        bar_time = self.timestamp.time()
        for (start, end), weight in TIME_WEIGHTS.items():
            if start <= bar_time < end:
                return weight
        return 1.0  # Default weight
    
    @property
    def return_pct(self) -> float:
        """Intrabar return percentage."""
        if self.open == 0:
            return 0.0
        return (self.close - self.open) / self.open * 100


@dataclass
class IntradayState:
    """
    Intraday state for RL environment.
    
    Captures time-weighted features at critical market periods.
    """
    timestamp: datetime
    
    # Opening dynamics (9:30-10:00)
    spy_gap_pct: float = 0.0              # Gap from previous close
    spy_vs_futures_high: float = 0.0      # Distance from pre-market high
    opening_range_pct: float = 0.0        # 30-min opening range as % of price
    opening_direction: int = 0            # +1 bullish, -1 bearish, 0 neutral
    
    # Sector rotation signals (time-weighted)
    xlk_xlu_divergence: float = 0.0       # Tech vs Utilities (risk-on/off)
    xly_xlp_divergence: float = 0.0       # Discretionary vs Staples
    spy_tlt_correlation: float = 0.0      # Equity/Bond correlation (regime)
    hyg_tlt_spread_change: float = 0.0    # Credit risk change
    
    # Cross-asset rotation velocity
    rotation_velocity: float = 0.0         # How fast are assets diverging?
    rotation_leader: str = ""              # Which asset is leading?
    rotation_direction: int = 0            # +1 risk-on, -1 risk-off
    
    # Volatility dynamics
    vix_intraday_change: float = 0.0      # VIX change from open
    vix_acceleration: float = 0.0          # VIX rate of change
    vix_term_structure: float = 0.0        # VIX vs VIX3M (contango/backwardation)
    
    # Market internals (if available)
    advance_decline_ratio: float = 0.0    # Breadth
    up_down_volume_ratio: float = 0.0     # Volume breadth
    
    # Time context
    minutes_since_open: int = 0
    minutes_to_close: int = 0
    time_period: str = ""                  # 'open', 'morning', 'midday', 'afternoon', 'close'
    time_weight: float = 1.0               # Importance weight for current period
    
    # Closing dynamics (populated in last 30 mins)
    moc_imbalance: float = 0.0            # Market-on-close imbalance
    closing_velocity: float = 0.0          # Price momentum into close
    institutional_flow: int = 0            # +1 buying, -1 selling, 0 neutral
    
    def to_array(self) -> np.ndarray:
        """Convert to numpy array for RL environment."""
        return np.array([
            # Opening (4 features)
            self.spy_gap_pct / 5.0,                    # Normalize to [-2, 2] typically
            self.spy_vs_futures_high / 2.0,           # Normalize
            self.opening_range_pct / 3.0,             # Normalize
            float(self.opening_direction),            # Already -1, 0, 1
            
            # Sector rotation (4 features)
            np.clip(self.xlk_xlu_divergence / 2.0, -3, 3),
            np.clip(self.xly_xlp_divergence / 2.0, -3, 3),
            np.clip(self.spy_tlt_correlation, -1, 1),
            np.clip(self.hyg_tlt_spread_change / 0.5, -3, 3),
            
            # Cross-asset rotation (3 features)
            np.clip(self.rotation_velocity / 2.0, -3, 3),
            float(self.rotation_direction),
            self.time_weight / 3.0,                   # Normalize time weight
            
            # Volatility (3 features)
            np.clip(self.vix_intraday_change / 5.0, -3, 3),
            np.clip(self.vix_acceleration / 3.0, -3, 3),
            np.clip(self.vix_term_structure / 0.2, -3, 3),
            
            # Time context (3 features)
            self.minutes_since_open / 390.0,          # Normalize to [0, 1]
            self.minutes_to_close / 390.0,            # Normalize to [0, 1]
            self.time_weight / 3.0,                   # Normalize
            
            # Closing dynamics (3 features)
            np.clip(self.moc_imbalance / 1e9, -3, 3), # Normalize large values
            np.clip(self.closing_velocity / 0.5, -3, 3),
            float(self.institutional_flow),
        ], dtype=np.float32)
    
    @property
    def feature_dim(self) -> int:
        """Number of intraday features."""
        return 20


class IntradayFeatureExtractor:
    """
    Extract time-weighted intraday features for RL.
    
    Processes 5-min bars and extracts features at critical time points,
    with emphasis on opening dynamics, cross-asset rotation, and closing.
    """
    
    def __init__(self, bar_size_minutes: int = 5):
        self.bar_size = bar_size_minutes
        self.bars: Dict[str, List[IntradayBar]] = {}  # symbol -> list of bars
        self.previous_close: Dict[str, float] = {}    # symbol -> previous day close
        self.premarket_high: Dict[str, float] = {}    # symbol -> pre-market high
        
    def add_bar(self, bar: IntradayBar):
        """Add a new bar to the history."""
        if bar.symbol not in self.bars:
            self.bars[bar.symbol] = []
        self.bars[bar.symbol].append(bar)
        
        # Keep only today's bars
        today = bar.timestamp.date()
        self.bars[bar.symbol] = [
            b for b in self.bars[bar.symbol] 
            if b.timestamp.date() == today
        ]
    
    def set_previous_close(self, symbol: str, price: float):
        """Set previous day's close for gap calculation."""
        self.previous_close[symbol] = price
    
    def set_premarket_high(self, symbol: str, price: float):
        """Set pre-market high for opening analysis."""
        self.premarket_high[symbol] = price
    
    def compute_state(self, current_time: datetime) -> IntradayState:
        """
        Compute intraday state at the current time.
        
        Returns:
            IntradayState with all features computed
        """
        state = IntradayState(timestamp=current_time)
        
        # Time context
        market_open = current_time.replace(hour=9, minute=30, second=0)
        market_close = current_time.replace(hour=16, minute=0, second=0)
        
        state.minutes_since_open = int((current_time - market_open).total_seconds() / 60)
        state.minutes_to_close = int((market_close - current_time).total_seconds() / 60)
        state.time_period = self._get_time_period(current_time.time())
        state.time_weight = self._get_time_weight(current_time.time())
        
        # Opening dynamics
        if 'SPY' in self.bars and len(self.bars['SPY']) > 0:
            spy_bars = self.bars['SPY']
            
            # Gap from previous close
            if 'SPY' in self.previous_close:
                first_bar = spy_bars[0]
                state.spy_gap_pct = (first_bar.open - self.previous_close['SPY']) / self.previous_close['SPY'] * 100
            
            # Distance from pre-market high
            if 'SPY' in self.premarket_high:
                current_price = spy_bars[-1].close
                state.spy_vs_futures_high = (current_price - self.premarket_high['SPY']) / self.premarket_high['SPY'] * 100
            
            # Opening range (first 30 minutes)
            if state.minutes_since_open >= 30:
                opening_bars = [b for b in spy_bars if (b.timestamp - market_open).total_seconds() <= 1800]
                if opening_bars:
                    high = max(b.high for b in opening_bars)
                    low = min(b.low for b in opening_bars)
                    state.opening_range_pct = (high - low) / spy_bars[-1].close * 100
                    state.opening_direction = 1 if spy_bars[-1].close > high else (-1 if spy_bars[-1].close < low else 0)
        
        # Sector rotation signals
        state.xlk_xlu_divergence = self._compute_divergence('XLK', 'XLU')
        state.xly_xlp_divergence = self._compute_divergence('XLY', 'XLP')
        state.hyg_tlt_spread_change = self._compute_spread_change('HYG', 'TLT')
        state.spy_tlt_correlation = self._compute_rolling_correlation('SPY', 'TLT', window=12)  # 1 hour
        
        # Cross-asset rotation velocity
        rotation = self._compute_rotation_signals()
        state.rotation_velocity = rotation['velocity']
        state.rotation_leader = rotation['leader']
        state.rotation_direction = rotation['direction']
        
        # Volatility dynamics
        if 'VIX' in self.bars and len(self.bars['VIX']) > 0:
            vix_bars = self.bars['VIX']
            first_vix = vix_bars[0].open
            current_vix = vix_bars[-1].close
            state.vix_intraday_change = current_vix - first_vix
            
            # VIX acceleration (rate of change over last 30 mins)
            if len(vix_bars) >= 6:  # 30 mins of 5-min bars
                recent_vix = [b.close for b in vix_bars[-6:]]
                state.vix_acceleration = recent_vix[-1] - recent_vix[0]
        
        # Closing dynamics (last 30 minutes)
        if state.minutes_to_close <= 30:
            state = self._compute_closing_dynamics(state)
        
        return state
    
    def _get_time_period(self, t: time) -> str:
        """Get named time period."""
        if t < time(10, 0):
            return 'open'
        elif t < time(11, 0):
            return 'morning'
        elif t < time(14, 0):
            return 'midday'
        elif t < time(15, 30):
            return 'afternoon'
        else:
            return 'close'
    
    def _get_time_weight(self, t: time) -> float:
        """Get time weight for importance."""
        for (start, end), weight in TIME_WEIGHTS.items():
            if start <= t < end:
                return weight
        return 1.0
    
    def _compute_divergence(self, symbol1: str, symbol2: str) -> float:
        """
        Compute divergence between two symbols.
        
        Positive = symbol1 outperforming
        Negative = symbol2 outperforming
        """
        if symbol1 not in self.bars or symbol2 not in self.bars:
            return 0.0
        
        bars1 = self.bars[symbol1]
        bars2 = self.bars[symbol2]
        
        if len(bars1) < 2 or len(bars2) < 2:
            return 0.0
        
        # Return since open
        ret1 = (bars1[-1].close - bars1[0].open) / bars1[0].open * 100
        ret2 = (bars2[-1].close - bars2[0].open) / bars2[0].open * 100
        
        return ret1 - ret2
    
    def _compute_spread_change(self, symbol1: str, symbol2: str) -> float:
        """Compute change in price spread (for credit spreads etc)."""
        if symbol1 not in self.bars or symbol2 not in self.bars:
            return 0.0
        
        bars1 = self.bars[symbol1]
        bars2 = self.bars[symbol2]
        
        if len(bars1) < 2 or len(bars2) < 2:
            return 0.0
        
        # Spread change from open
        open_spread = bars1[0].open - bars2[0].open
        current_spread = bars1[-1].close - bars2[-1].close
        
        return current_spread - open_spread
    
    def _compute_rolling_correlation(self, symbol1: str, symbol2: str, window: int = 12) -> float:
        """Compute rolling correlation between two symbols."""
        if symbol1 not in self.bars or symbol2 not in self.bars:
            return 0.0
        
        bars1 = self.bars[symbol1][-window:]
        bars2 = self.bars[symbol2][-window:]
        
        if len(bars1) < window or len(bars2) < window:
            return 0.0
        
        returns1 = [b.return_pct for b in bars1]
        returns2 = [b.return_pct for b in bars2]
        
        # Simple correlation
        if np.std(returns1) == 0 or np.std(returns2) == 0:
            return 0.0
        
        return np.corrcoef(returns1, returns2)[0, 1]
    
    def _compute_rotation_signals(self) -> Dict:
        """
        Compute cross-asset rotation signals.
        
        Returns:
            Dict with velocity, leader, and direction
        """
        result = {'velocity': 0.0, 'leader': '', 'direction': 0}
        
        # Compare risk-on vs risk-off assets
        risk_on = ['XLK', 'XLY', 'HYG']
        risk_off = ['XLU', 'XLP', 'TLT', 'GLD']
        
        risk_on_returns = []
        risk_off_returns = []
        
        for symbol in risk_on:
            if symbol in self.bars and len(self.bars[symbol]) >= 2:
                bars = self.bars[symbol]
                ret = (bars[-1].close - bars[0].open) / bars[0].open * 100
                risk_on_returns.append((symbol, ret))
        
        for symbol in risk_off:
            if symbol in self.bars and len(self.bars[symbol]) >= 2:
                bars = self.bars[symbol]
                ret = (bars[-1].close - bars[0].open) / bars[0].open * 100
                risk_off_returns.append((symbol, ret))
        
        if not risk_on_returns or not risk_off_returns:
            return result
        
        avg_risk_on = np.mean([r[1] for r in risk_on_returns])
        avg_risk_off = np.mean([r[1] for r in risk_off_returns])
        
        result['velocity'] = abs(avg_risk_on - avg_risk_off)
        result['direction'] = 1 if avg_risk_on > avg_risk_off else -1
        
        # Find the leader (biggest mover)
        all_returns = risk_on_returns + risk_off_returns
        if all_returns:
            leader = max(all_returns, key=lambda x: abs(x[1]))
            result['leader'] = leader[0]
        
        return result
    
    def _compute_closing_dynamics(self, state: IntradayState) -> IntradayState:
        """Compute closing-specific features in last 30 minutes."""
        if 'SPY' not in self.bars:
            return state
        
        spy_bars = self.bars['SPY']
        if len(spy_bars) < 6:  # Need at least 30 mins of 5-min bars
            return state
        
        # Closing velocity (momentum into close)
        recent_bars = spy_bars[-6:]
        price_change = recent_bars[-1].close - recent_bars[0].open
        state.closing_velocity = price_change / recent_bars[0].open * 100
        
        # Institutional flow (volume-weighted direction)
        up_volume = sum(b.volume for b in recent_bars if b.close > b.open)
        down_volume = sum(b.volume for b in recent_bars if b.close < b.open)
        
        if up_volume + down_volume > 0:
            ratio = (up_volume - down_volume) / (up_volume + down_volume)
            state.institutional_flow = 1 if ratio > 0.2 else (-1 if ratio < -0.2 else 0)
        
        return state


def create_intraday_augmented_state(
    daily_state: np.ndarray,
    intraday_state: IntradayState,
) -> np.ndarray:
    """
    Combine daily macro state with intraday features.
    
    Args:
        daily_state: Daily state from MoneyRotationState.to_array()
        intraday_state: Intraday features
    
    Returns:
        Combined state vector
    """
    intraday_features = intraday_state.to_array()
    
    # Combine with time-weighting
    # Scale intraday features by their time importance
    weighted_intraday = intraday_features * intraday_state.time_weight
    
    return np.concatenate([daily_state, weighted_intraday])


# Feature names for debugging/analysis
INTRADAY_FEATURE_NAMES = [
    # Opening (4)
    'spy_gap_pct', 'spy_vs_futures_high', 'opening_range_pct', 'opening_direction',
    # Sector rotation (4)
    'xlk_xlu_divergence', 'xly_xlp_divergence', 'spy_tlt_correlation', 'hyg_tlt_spread_change',
    # Cross-asset rotation (3)
    'rotation_velocity', 'rotation_direction', 'time_weight_rotation',
    # Volatility (3)
    'vix_intraday_change', 'vix_acceleration', 'vix_term_structure',
    # Time context (3)
    'minutes_since_open_norm', 'minutes_to_close_norm', 'time_weight',
    # Closing (3)
    'moc_imbalance', 'closing_velocity', 'institutional_flow',
]

