"""
Regime Detection Logic for Money Rotation Environment

Research-validated regime detection based on:
- Estrella & Mishkin (1996): Yield curve inversion → recession
- Whaley (2000): VIX mean-reversion and asymmetry
- Gilchrist & Zakrajšek (2012): Credit spreads predict 6-12mo
- Fama & Schwert (1977): Unexpected inflation hurts equities
- Bernanke & Kuttner (2005): Don't fight the Fed
"""

from typing import Dict, TYPE_CHECKING

if TYPE_CHECKING:
    from macro_mechanics.market_agent.environments.state import MoneyRotationState


# Research-validated thresholds
class RegimeThresholds:
    """Research-validated threshold constants."""
    
    # VIX Thresholds (Whaley 2000)
    VIX_COMPLACENCY = 15      # <15 = Risk Appetite
    VIX_NORMAL_LOW = 15
    VIX_NORMAL_HIGH = 20
    VIX_ELEVATED = 30
    VIX_CRISIS = 35
    
    # MOVE Thresholds (empirical)
    MOVE_CALM = 80
    MOVE_NORMAL = 100
    MOVE_ELEVATED = 120
    MOVE_HIGH_STRESS = 150
    
    # Yield Curve Thresholds (Estrella & Mishkin)
    CURVE_INVERTED = 0
    CURVE_FLAT = 0.5
    CURVE_NORMAL = 1.0
    
    # Real Yield Thresholds
    REAL_YIELD_FREE_MONEY = -2.0
    REAL_YIELD_SUPPORTIVE = 0.0
    REAL_YIELD_NEUTRAL = 1.5
    REAL_YIELD_RESTRICTIVE = 2.5
    
    # CPI Thresholds
    CPI_LOW = 2.0
    CPI_TARGET = 3.0
    CPI_ABOVE_TARGET = 4.0
    CPI_CRISIS = 6.0
    
    # HY Spread Thresholds (Gilchrist & Zakrajšek)
    HY_TIGHT = 3.5
    HY_NORMAL = 5.0
    HY_WIDENING = 7.0
    HY_CRISIS = 10.0
    
    # Sector return thresholds
    STRONG = 0.015    # 1.5% outperformance
    MODERATE = 0.008  # 0.8% outperformance


def detect_rotation_regime(
    future_returns: Dict[str, float], 
    state: 'MoneyRotationState'
) -> str:
    """
    Detect the ACTUAL regime using RESEARCH-VALIDATED THRESHOLDS.
    
    Indicator Hierarchy (Priority Order):
    1. MOVE Index - Bond stress FIRST (often leads VIX)
    2. VIX Level - Equity fear
    3. Real Yields - Cash vs equity competition  
    4. Yield Curve - Recession signal
    5. CPI/Inflation - Inflation regime
    6. Sector Rotation - Money flow confirmation
    
    Returns one of the 8 regimes.
    """
    T = RegimeThresholds
    
    # =========================================================================
    # EXTRACT ALL INDICATORS FROM STATE
    # =========================================================================
    vix = getattr(state, 'vix', 15.0)
    move = getattr(state, 'move', 80.0)
    vix_accel = getattr(state, 'vix_acceleration', 0.0)
    
    cpi_yoy = getattr(state, 'cpi_yoy', 2.0)
    curve_10y2y = getattr(state, 'curve_10y2y', 0.5)
    curve_10y3m = getattr(state, 'curve_10y3m', curve_10y2y)
    fed_funds = getattr(state, 'fed_funds', 2.0)
    real_yield = getattr(state, 'real_yield_10y', 0.0)
    hy_spread = getattr(state, 'hy_spread', 4.0)
    net_liquidity_roc = getattr(state, 'net_liquidity_roc', 0.0)
    
    # Sector returns
    xlk = future_returns.get('xlk_return', 0)
    xlu = future_returns.get('xlu_return', 0)
    xly = future_returns.get('xly_return', 0)
    xlp = future_returns.get('xlp_return', 0)
    xli = future_returns.get('xli_return', 0)
    xme = future_returns.get('xme_return', 0)
    xlf = future_returns.get('xlf_return', 0)
    spy = future_returns.get('spy_return', 0)
    tlt = future_returns.get('tlt_return', 0)
    gold = future_returns.get('gold_return', 0)
    oil = future_returns.get('oil_return', 0)
    copper = future_returns.get('copper_return', 0)
    
    # Fallback to state momentum when forward returns unavailable
    if abs(spy) < 0.0001 and abs(xlk) < 0.0001:
        xlk = getattr(state, 'xlk_momentum', 0) / 100.0
        xlu = getattr(state, 'xlu_momentum', 0) / 100.0
        xly = getattr(state, 'xly_momentum', 0) / 100.0
        xlp = getattr(state, 'xlp_momentum', 0) / 100.0
        xli = getattr(state, 'xli_momentum', 0) / 100.0
        xme = getattr(state, 'xme_momentum', 0) / 100.0
        xlf = getattr(state, 'xlf_momentum', 0) / 100.0
        spy = (xlk + xly + xlp + xlu + xli + xlf) / 6.0
    
    # =========================================================================
    # REGIME 1: CRISIS_HEDGE (Highest Priority)
    # =========================================================================
    
    # Bond market crisis (MOVE leads)
    if move > T.MOVE_HIGH_STRESS:
        if tlt > 0 or gold > 0:
            return "CRISIS_HEDGE"
        if spy < -T.MODERATE:
            return "CRISIS_HEDGE"
    
    # Classic equity crisis
    if vix > T.VIX_CRISIS:
        return "CRISIS_HEDGE"
    
    # Double stress
    if vix > T.VIX_ELEVATED and move > T.MOVE_ELEVATED:
        return "CRISIS_HEDGE"
    
    # VIX spike with acceleration
    if vix > 25 and vix_accel > 30:
        if spy < -T.MODERATE or gold > T.MODERATE:
            return "CRISIS_HEDGE"
    
    # Credit stress
    if hy_spread > T.HY_WIDENING and vix > 25:
        return "CRISIS_HEDGE"
    
    # =========================================================================
    # REGIME 2: INFLATION_TRADE
    # =========================================================================
    
    if cpi_yoy > T.CPI_ABOVE_TARGET:
        commodities_positive = (oil > 0 or copper > 0 or gold > 0)
        bonds_negative = tlt < 0
        if commodities_positive and bonds_negative:
            return "INFLATION_TRADE"
    
    if (oil > T.STRONG and copper > T.STRONG) and real_yield < 0 and cpi_yoy > 2.5:
        return "INFLATION_TRADE"
    
    # Stagflation setup
    if gold > T.STRONG and copper < 0 and cpi_yoy > T.CPI_ABOVE_TARGET:
        return "INFLATION_TRADE"
    
    # =========================================================================
    # REGIME 3: DEFENSIVE_ROTATION
    # =========================================================================
    
    curve_inverted = curve_10y3m < 0 or curve_10y2y < -0.2
    real_yield_restrictive = real_yield > T.REAL_YIELD_NEUTRAL
    defensive_leading = (xlu > xlk + T.MODERATE) or (xlp > xly + T.MODERATE)
    
    if curve_inverted and defensive_leading:
        return "DEFENSIVE_ROTATION"
    
    if real_yield_restrictive and defensive_leading and vix > 18:
        return "DEFENSIVE_ROTATION"
    
    if fed_funds > 4.0 and curve_10y2y < 0.3 and spy < 0:
        return "DEFENSIVE_ROTATION"
    
    if hy_spread > 5.5 and defensive_leading:
        return "DEFENSIVE_ROTATION"
    
    # =========================================================================
    # REGIME 4: QUALITY_FLIGHT
    # =========================================================================
    
    if spy > T.MODERATE and tlt > T.MODERATE:
        return "QUALITY_FLIGHT"
    
    if fed_funds > 4.0 and tlt > T.STRONG:
        if spy > 0 or xlu > T.MODERATE:
            return "QUALITY_FLIGHT"
    
    if real_yield > 1.0 and tlt > T.STRONG and vix < 25:
        return "QUALITY_FLIGHT"
    
    # =========================================================================
    # REGIME 5: RISK_APPETITE
    # =========================================================================
    
    # VIX complacency = risk appetite
    if vix < T.VIX_COMPLACENCY and move < 140:
        if hy_spread < 6.0:
            return "RISK_APPETITE"
    
    # Melt-up scenario
    if vix < T.VIX_COMPLACENCY and spy > T.MODERATE:
        if xlk > xlu or xly > xlp or xlf > 0:
            return "RISK_APPETITE"
    
    # Classic risk appetite
    if vix < T.VIX_COMPLACENCY and move < T.MOVE_CALM and curve_10y2y > 0.5:
        if xly > xlp + T.MODERATE:
            return "RISK_APPETITE"
    
    # Low VIX with MOVE not in crisis
    if vix < T.VIX_COMPLACENCY and move < 140 and spy > 0:
        if xlk > 0 or xly > 0:
            return "RISK_APPETITE"
    
    # Free money era
    if real_yield < T.REAL_YIELD_FREE_MONEY + 0.5 and vix < 18:
        if spy > T.MODERATE and xlf > 0:
            return "RISK_APPETITE"
    
    # Financials leading
    if xlf > spy + T.STRONG and curve_10y2y > 0.8 and vix < 18:
        return "RISK_APPETITE"
    
    # Liquidity surge
    if net_liquidity_roc > 5 and vix < 18 and spy > T.MODERATE:
        return "RISK_APPETITE"
    
    # =========================================================================
    # REGIME 6: GROWTH_RISK_ON
    # =========================================================================
    
    tech_leading = xlk > spy + T.STRONG and xlk > xlu + T.STRONG
    
    if tech_leading and curve_10y2y > -0.3 and vix < 22:
        return "GROWTH_RISK_ON"
    
    if xly > xlp + T.STRONG and xlk > xlu + T.MODERATE and vix < 20:
        return "GROWTH_RISK_ON"
    
    if -2 < real_yield < 1 and tech_leading:
        return "GROWTH_RISK_ON"
    
    # =========================================================================
    # REGIME 7: CYCLICAL_EXPANSION
    # =========================================================================
    
    cyclicals_leading = xli > spy + T.MODERATE or xme > spy + T.MODERATE
    copper_over_gold = copper > gold + T.MODERATE
    
    if cyclicals_leading and copper_over_gold:
        return "CYCLICAL_EXPANSION"
    
    if cyclicals_leading and curve_10y2y > 0.5 and cpi_yoy < 4:
        return "CYCLICAL_EXPANSION"
    
    if oil > T.MODERATE and copper > T.MODERATE and cpi_yoy < 3.5 and xli > 0:
        return "CYCLICAL_EXPANSION"
    
    # =========================================================================
    # REGIME 8: REDUCE_EXPOSURE (Default)
    # =========================================================================
    
    max_sector_move = max(abs(xlk), abs(xlu), abs(xly), abs(xlp), abs(xli), abs(xlf))
    if max_sector_move < T.MODERATE:
        return "REDUCE_EXPOSURE"
    
    if abs(xlu - xlk) < T.MODERATE and xlu > T.MODERATE and xlk > T.MODERATE:
        return "REDUCE_EXPOSURE"
    
    if -0.2 < curve_10y2y < 0.2 and 18 < vix < 25:
        return "REDUCE_EXPOSURE"
    
    if move > 110 and vix < 18:
        return "REDUCE_EXPOSURE"
    
    if 1 < real_yield < 2 and abs(spy) < T.MODERATE:
        return "REDUCE_EXPOSURE"
    
    return "REDUCE_EXPOSURE"

