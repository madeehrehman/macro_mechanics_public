"""Confidence scoring for regime classifications.

Calculates confidence scores (0.0-1.0) for regime classifications based on:
1. Indicator strength (distance from thresholds)
2. Data completeness (missing data reduces confidence)
3. Regime clarity (crisis regimes = higher confidence)
4. Consistency (multiple indicators agree)
"""

from __future__ import annotations

from typing import Dict, Optional


def calculate_regime_confidence(
    regime_name: str,
    move_index: float,
    vix: Optional[float],
    fed_funds: Optional[float],
    yield_2y: Optional[float],
    cpi: float,
    correlation_20d: Optional[float],
    spread_2y_10y: Optional[float],
    spread_3m_10y: Optional[float],
    spy_return: Optional[float] = None,
) -> float:
    """
    Calculate confidence score (0.0-1.0) for regime classification.
    
    Confidence factors:
    1. Indicator strength: How far from thresholds (further = more confident)
    2. Data completeness: Missing data reduces confidence
    3. Regime clarity: Some regimes are clearer than others (crisis = high confidence)
    4. Consistency: Multiple indicators agree
    
    Args:
        regime_name: Classified regime name
        move_index: MOVE Index value
        vix: VIX Index value (optional)
        fed_funds: Fed Funds Rate (optional)
        yield_2y: 2Y Treasury Yield (optional)
        cpi: CPI YoY% (blended headline + core)
        correlation_20d: TLT/SPY correlation (optional)
        spread_2y_10y: 2Y-10Y spread (optional)
        spread_3m_10y: 3M-10Y spread (optional)
        spy_return: SPY return (optional)
    
    Returns:
        Confidence score (0.0-1.0)
    """
    # Base confidence from regime clarity
    base_confidence = _get_regime_base_confidence(regime_name)
    
    # Adjust for data completeness
    completeness_score = _calculate_data_completeness(
        vix, fed_funds, yield_2y, correlation_20d, spread_2y_10y, spread_3m_10y, spy_return
    )
    
    # Adjust for indicator strength (how far from thresholds)
    strength_score = _calculate_indicator_strength(
        regime_name, move_index, vix, fed_funds, yield_2y, cpi, correlation_20d
    )
    
    # Adjust for consistency (multiple indicators agree)
    consistency_score = _calculate_consistency(
        regime_name, move_index, vix, fed_funds, cpi, correlation_20d
    )
    
    # Combine scores
    # Base confidence weighted 40%, completeness 20%, strength 25%, consistency 15%
    confidence = (
        base_confidence * 0.40
        + completeness_score * 0.20
        + strength_score * 0.25
        + consistency_score * 0.15
    )
    
    # Clamp to 0.0-1.0
    confidence = max(0.0, min(1.0, confidence))
    
    return confidence


def _get_regime_base_confidence(regime_name: str) -> float:
    """
    Get base confidence based on regime clarity.
    
    Some regimes are inherently clearer than others:
    - Crisis regimes: Very clear (high confidence)
    - Policy regimes: Moderately clear
    - Normal regimes: Less clear (lower confidence)
    - Transitional: Very unclear (low confidence)
    """
    crisis_regimes = {
        "LIQUIDITY_CRISIS": 0.95,
        "EQUITY_CRISIS": 0.90,
        "STAGFLATION": 0.85,
        "BOND_BEAR_MARKET": 0.85,
    }
    
    policy_regimes = {
        "INFLATION_STRESS": 0.75,
        "HAWKISH": 0.70,
        "RATE_NORMALIZATION": 0.70,
        "DOVISH_PIVOT": 0.70,
        "TIGHTENING_PLATEAU": 0.70,
    }
    
    normal_regimes = {
        "FLIGHT_TO_QUALITY": 0.65,
        "GOLDILOCKS": 0.60,
        "RISK_ON": 0.60,
    }
    
    if regime_name in crisis_regimes:
        return crisis_regimes[regime_name]
    elif regime_name in policy_regimes:
        return policy_regimes[regime_name]
    elif regime_name in normal_regimes:
        return normal_regimes[regime_name]
    else:  # TRANSITIONAL
        return 0.40


def _calculate_data_completeness(
    vix: Optional[float],
    fed_funds: Optional[float],
    yield_2y: Optional[float],
    correlation_20d: Optional[float],
    spread_2y_10y: Optional[float],
    spread_3m_10y: Optional[float],
    spy_return: Optional[float],
) -> float:
    """
    Calculate data completeness score.
    
    More complete data = higher confidence.
    """
    # Count available indicators
    available = sum([
        vix is not None,
        fed_funds is not None,
        yield_2y is not None,
        correlation_20d is not None,
        spread_2y_10y is not None,
        spread_3m_10y is not None,
        spy_return is not None,
    ])
    
    total = 7  # Total optional indicators
    
    # Completeness score: 0.5 (if missing all) to 1.0 (if all present)
    completeness = 0.5 + (available / total) * 0.5
    
    return completeness


def _calculate_indicator_strength(
    regime_name: str,
    move_index: float,
    vix: Optional[float],
    fed_funds: Optional[float],
    yield_2y: Optional[float],
    cpi: float,
    correlation_20d: Optional[float],
) -> float:
    """
    Calculate indicator strength score.
    
    How far from thresholds (further = more confident).
    """
    strength_scores = []
    
    # MOVE Index strength
    if regime_name in ["LIQUIDITY_CRISIS", "BOND_BEAR_MARKET", "STAGFLATION"]:
        # High MOVE expected
        if move_index >= 160:
            strength_scores.append(1.0)  # Extremely high
        elif move_index >= 140:
            strength_scores.append(0.9)  # Very high
        elif move_index >= 120:
            strength_scores.append(0.8)  # High
        elif move_index >= 100:
            strength_scores.append(0.7)  # Elevated
        else:
            strength_scores.append(0.5)  # Not high enough
    elif regime_name in ["GOLDILOCKS", "DOVISH_PIVOT", "RISK_ON"]:
        # Low MOVE expected
        if move_index < 70:
            strength_scores.append(1.0)  # Very low
        elif move_index < 80:
            strength_scores.append(0.9)  # Low
        elif move_index < 90:
            strength_scores.append(0.8)  # Moderate
        else:
            strength_scores.append(0.6)  # Not low enough
    
    # VIX strength
    if vix is not None:
        if regime_name in ["LIQUIDITY_CRISIS", "EQUITY_CRISIS"]:
            # High VIX expected
            if vix >= 40:
                strength_scores.append(1.0)
            elif vix >= 30:
                strength_scores.append(0.9)
            elif vix >= 25:
                strength_scores.append(0.8)
            else:
                strength_scores.append(0.6)
        elif regime_name in ["GOLDILOCKS", "DOVISH_PIVOT"]:
            # Low VIX expected
            if vix < 12:
                strength_scores.append(1.0)
            elif vix < 15:
                strength_scores.append(0.9)
            elif vix < 20:
                strength_scores.append(0.8)
            else:
                strength_scores.append(0.6)
    
    # Fed Funds strength
    if fed_funds is not None:
        if regime_name in ["HAWKISH", "INFLATION_STRESS", "STAGFLATION"]:
            # High rates expected
            if fed_funds >= 5.0:
                strength_scores.append(1.0)
            elif fed_funds >= 4.5:
                strength_scores.append(0.9)
            elif fed_funds >= 4.0:
                strength_scores.append(0.8)
            else:
                strength_scores.append(0.6)
        elif regime_name in ["DOVISH_PIVOT", "GOLDILOCKS"]:
            # Low rates expected
            if fed_funds < 1.0:
                strength_scores.append(1.0)
            elif fed_funds < 2.0:
                strength_scores.append(0.9)
            elif fed_funds < 2.5:
                strength_scores.append(0.8)
            else:
                strength_scores.append(0.6)
    
    # CPI strength
    if regime_name in ["STAGFLATION", "INFLATION_STRESS", "HAWKISH"]:
        # High CPI expected
        if cpi >= 7.0:
            strength_scores.append(1.0)
        elif cpi >= 5.0:
            strength_scores.append(0.9)
        elif cpi >= 3.0:
            strength_scores.append(0.8)
        else:
            strength_scores.append(0.6)
    elif regime_name in ["GOLDILOCKS", "DOVISH_PIVOT"]:
        # Low CPI expected
        if 1.5 <= cpi <= 2.5:
            strength_scores.append(1.0)
        elif 1.0 <= cpi <= 3.0:
            strength_scores.append(0.9)
        else:
            strength_scores.append(0.7)
    
    # Correlation strength
    if correlation_20d is not None:
        if regime_name in ["STAGFLATION", "INFLATION_STRESS"]:
            # Positive correlation expected
            if correlation_20d >= 0.3:
                strength_scores.append(1.0)
            elif correlation_20d >= 0.15:
                strength_scores.append(0.9)
            else:
                strength_scores.append(0.7)
        elif regime_name in ["FLIGHT_TO_QUALITY", "GOLDILOCKS"]:
            # Negative correlation expected
            if correlation_20d <= -0.3:
                strength_scores.append(1.0)
            elif correlation_20d <= -0.2:
                strength_scores.append(0.9)
            else:
                strength_scores.append(0.7)
    
    # Average strength scores
    if strength_scores:
        return sum(strength_scores) / len(strength_scores)
    else:
        return 0.7  # Default if no strength indicators


def _calculate_consistency(
    regime_name: str,
    move_index: float,
    vix: Optional[float],
    fed_funds: Optional[float],
    cpi: float,
    correlation_20d: Optional[float],
) -> float:
    """
    Calculate consistency score (do multiple indicators agree?).
    
    Higher consistency = multiple indicators point to same regime.
    """
    consistency_checks = []
    
    # Check MOVE/VIX consistency
    if vix is not None and vix > 0:
        move_vix_ratio = move_index / vix
        if regime_name == "LIQUIDITY_CRISIS":
            # Both should be high
            if move_index >= 140 and vix >= 30:
                consistency_checks.append(1.0)
            elif move_index >= 120 and vix >= 25:
                consistency_checks.append(0.8)
            else:
                consistency_checks.append(0.6)
        elif regime_name == "EQUITY_CRISIS":
            # VIX high, MOVE moderate
            if vix >= 40 and move_index < 100:
                consistency_checks.append(1.0)
            else:
                consistency_checks.append(0.7)
        elif regime_name == "BOND_BEAR_MARKET":
            # MOVE high, VIX low
            if move_index >= 120 and vix < 25:
                consistency_checks.append(1.0)
            else:
                consistency_checks.append(0.7)
    
    # Check Fed Funds/CPI consistency
    if fed_funds is not None:
        if regime_name in ["HAWKISH", "INFLATION_STRESS", "STAGFLATION"]:
            # Both should be elevated
            if fed_funds > 4.0 and cpi > 3.0:
                consistency_checks.append(1.0)
            elif fed_funds > 3.5 and cpi > 2.5:
                consistency_checks.append(0.8)
            else:
                consistency_checks.append(0.6)
        elif regime_name in ["DOVISH_PIVOT", "GOLDILOCKS"]:
            # Both should be low
            if fed_funds < 2.5 and cpi < 3.0:
                consistency_checks.append(1.0)
            else:
                consistency_checks.append(0.7)
    
    # Check correlation consistency
    if correlation_20d is not None:
        if regime_name in ["STAGFLATION", "INFLATION_STRESS"]:
            # Positive correlation expected
            if correlation_20d > 0.15:
                consistency_checks.append(1.0)
            else:
                consistency_checks.append(0.7)
        elif regime_name in ["FLIGHT_TO_QUALITY", "GOLDILOCKS"]:
            # Negative correlation expected
            if correlation_20d < -0.2:
                consistency_checks.append(1.0)
            else:
                consistency_checks.append(0.7)
    
    # Average consistency checks
    if consistency_checks:
        return sum(consistency_checks) / len(consistency_checks)
    else:
        return 0.8  # Default if no consistency checks

