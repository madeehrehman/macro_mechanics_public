"""Data models for the Wealth Effect Intelligence Module."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from .regime_confidence import calculate_regime_confidence
from .percentile_calculator import HistoricalPercentileCalculator


def calculate_market_regime(
    move_index: float,
    fed_funds: Optional[float],
    yield_2y: Optional[float],
    correlation_20d: Optional[float],
    cpi_headline_yoy: Optional[float],
    cpi_core_yoy: Optional[float],
    spread_2y_10y: Optional[float],
    spread_3m_10y: Optional[float],
    vix: Optional[float] = None,
    spy_return: Optional[float] = None,
    include_confidence: bool = True,
    percentile_calculator: Optional[HistoricalPercentileCalculator] = None,
    timestamp: Optional[datetime] = None,
    use_percentiles: bool = True,
) -> Tuple[str, str, float]:
    """
    Calculate market regime based on level-based indicators with VIX integration.
    
    This is grounded in how fixed income practitioners classify markets:
    - Fed Funds: Actual policy stance
    - 2Y Yield: Market's expectation for near-term policy
    - CPI: The driver of Fed behavior
    - Spreads: Curve shape = economic outlook
    - MOVE: Bond market uncertainty
    - VIX: Equity market uncertainty (fear gauge)
    - Correlation: Cross-asset dynamics
    - SPY Return: Risk-on/risk-off validation
    
    Enhanced with VIX to distinguish:
    - Systemic crises: Both MOVE and VIX elevated
    - Bond-specific stress: High MOVE, low VIX (e.g., 2022)
    - Equity-specific stress: High VIX, moderate MOVE
    
    Enhanced with percentile-based thresholds (Phase 3):
    - Adaptive thresholds that adjust to market conditions
    - MOVE at 100 might be "high" in 2017 but "normal" in 2022
    - Uses percentile when available, falls back to absolute thresholds
    
    Args:
        move_index: MOVE Index value
        fed_funds: Fed Funds Rate (optional)
        yield_2y: 2Y Treasury Yield (optional)
        correlation_20d: TLT/SPY 20-day correlation (optional)
        cpi_headline_yoy: CPI Headline YoY% (optional)
        cpi_core_yoy: CPI Core YoY% (optional)
        spread_2y_10y: 2Y-10Y spread (optional)
        spread_3m_10y: 3M-10Y spread (optional)
        vix: VIX Index (optional)
        spy_return: SPY daily return (optional)
        include_confidence: Whether to calculate confidence score (default: True)
        percentile_calculator: HistoricalPercentileCalculator instance (optional)
        timestamp: Current timestamp for percentile calculation (default: now)
        use_percentiles: Whether to use percentile thresholds when available (default: True)
    
    Returns:
        Tuple of (regime_name, regime_description, confidence_score)
        If include_confidence=False, confidence_score will be 0.0
    """
    # Track missing critical data - if too much is missing, return TRANSITIONAL
    # to avoid misclassification based on arbitrary defaults
    missing_count = sum([
        fed_funds is None,
        yield_2y is None,
        cpi_headline_yoy is None and cpi_core_yoy is None,
    ])
    
    # If we're missing 2 or more critical data points, we can't classify confidently
    # MOVE and correlation alone aren't enough for level-based regime classification
    if missing_count >= 2:
        confidence = 0.0 if include_confidence else 0.0
        return ("TRANSITIONAL", "Insufficient data for regime classification", confidence)
    
    # Get timestamp for percentile calculations
    if timestamp is None:
        timestamp = datetime.now(timezone.utc)
    
    # Import percentile helpers
    from .regime_percentiles import (
        check_percentile_threshold,
        check_percentile_threshold_less_than,
        get_indicator_percentile,
    )
    
    # Use actual values with reasonable fallbacks only when data is partially available
    ff = fed_funds if fed_funds is not None else yield_2y  # Fed Funds tracks 2Y closely
    y2 = yield_2y if yield_2y is not None else fed_funds   # 2Y tracks Fed Funds closely
    
    # If both are None, we already returned TRANSITIONAL above
    ff = ff or 0.0
    y2 = y2 or 0.0
    
    corr = correlation_20d if correlation_20d is not None else 0.0
    
    # CPI: Use average of headline and core, or either if one is missing
    # If both are None, we already returned TRANSITIONAL above
    if cpi_headline_yoy is not None and cpi_core_yoy is not None:
        cpi = (cpi_headline_yoy + cpi_core_yoy) / 2
    elif cpi_headline_yoy is not None:
        cpi = cpi_headline_yoy
    elif cpi_core_yoy is not None:
        cpi = cpi_core_yoy
    else:
        cpi = 2.0  # Below-target default (conservative, avoids false INFLATION_STRESS)
    
    s_2y10y = spread_2y_10y if spread_2y_10y is not None else 0.0
    s_3m10y = spread_3m_10y if spread_3m_10y is not None else 0.0
    
    # VIX defaults: if missing, we can't use VIX-based logic but can still classify
    vix_val = vix if vix is not None else None
    spy_ret = spy_return if spy_return is not None else None
    
    # Calculate MOVE/VIX ratio for volatility divergence analysis
    move_vix_ratio = None
    if vix_val is not None and vix_val > 0:
        move_vix_ratio = move_index / vix_val
    
    # Track which indicators were used and which are missing
    indicators_used = {
        "move_index": move_index,
        "cpi": cpi,
    }
    missing_indicators = []
    
    if fed_funds is not None:
        indicators_used["fed_funds"] = fed_funds
    else:
        missing_indicators.append("fed_funds")
    
    if yield_2y is not None:
        indicators_used["yield_2y"] = yield_2y
    else:
        missing_indicators.append("yield_2y")
    
    if vix_val is not None:
        indicators_used["vix"] = vix_val
    else:
        missing_indicators.append("vix")
    
    if correlation_20d is not None:
        indicators_used["correlation_20d"] = correlation_20d
    else:
        missing_indicators.append("correlation_20d")
    
    if spread_2y_10y is not None:
        indicators_used["spread_2y_10y"] = spread_2y_10y
    
    if spread_3m_10y is not None:
        indicators_used["spread_3m_10y"] = spread_3m_10y
    
    if spy_ret is not None:
        indicators_used["spy_return"] = spy_ret
    
    # PRIORITY 1: SYSTEMIC LIQUIDITY CRISIS (Enhanced with VIX + Percentiles)
    # Both MOVE and VIX elevated = true systemic crisis
    # OR extremely high MOVE with at least moderate VIX = systemic crisis (not just bond-specific stress)
    # Use percentile thresholds: MOVE > 90th percentile OR absolute >= 160
    move_crisis_percentile = check_percentile_threshold(
        percentile_calculator, "move_index", move_index, 90.0, 140.0, timestamp, use_percentiles
    )
    move_crisis_absolute = move_index >= 160  # Extreme threshold
    
    vix_elevated = False
    if vix_val is not None:
        vix_elevated = check_percentile_threshold(
            percentile_calculator, "vix", vix_val, 75.0, 30.0, timestamp, use_percentiles
        )
    
    # For MOVE >= 160, require VIX > 25 to ensure systemic stress (distinguish from bond-specific stress)
    # This prevents bond bear markets from being misclassified as systemic liquidity crises
    vix_moderate_for_crisis = vix_val is None or vix_val > 25.0
    
    if (move_crisis_percentile and vix_elevated) or (move_crisis_absolute and vix_moderate_for_crisis):
        regime_name = "LIQUIDITY_CRISIS"
        description = "Extreme volatility in both bonds and equities - systemic stress"
        confidence = calculate_regime_confidence(
            regime_name, move_index, vix_val, ff, y2, cpi,
            correlation_20d, spread_2y_10y, spread_3m_10y, spy_ret
        ) if include_confidence else 0.0
        return (regime_name, description, confidence)
    
    # Helper function to return regime with confidence
    def _return_regime(name: str, desc: str) -> Tuple[str, str, float]:
        conf = calculate_regime_confidence(
            name, move_index, vix_val, ff, y2, cpi,
            correlation_20d, spread_2y_10y, spread_3m_10y, spy_ret
        ) if include_confidence else 0.0
        return (name, desc, conf)
    
    # PRIORITY 2: EQUITY-DRIVEN CRISIS (Enhanced with Percentiles)
    # Equity-specific stress not yet systemic
    # VIX > 90th percentile, MOVE < 50th percentile (or absolute < 100)
    if vix_val is not None:
        vix_crisis = check_percentile_threshold(
            percentile_calculator, "vix", vix_val, 90.0, 40.0, timestamp, use_percentiles
        )
        move_moderate = check_percentile_threshold_less_than(
            percentile_calculator, "move_index", move_index, 50.0, 100.0, timestamp, use_percentiles
        )
        if vix_crisis and move_moderate and move_vix_ratio is not None and move_vix_ratio < 3:
            return _return_regime("EQUITY_CRISIS", "Equity market stress - equity-specific volatility, bonds relatively calm")
    
    # PRIORITY 3: STAGFLATION (Enhanced with Percentiles)
    # High rates + positive correlation + elevated vol in both markets + inflation
    move_elevated = check_percentile_threshold(
        percentile_calculator, "move_index", move_index, 75.0, 100.0, timestamp, use_percentiles
    )
    # Fed Funds: Use absolute (4.0% is well-defined restrictive level)
    # CPI: Use absolute (3.0% is well-defined elevated level)
    # VIX: Use percentile if available
    vix_elevated_stag = True
    if vix_val is not None:
        vix_elevated_stag = check_percentile_threshold(
            percentile_calculator, "vix", vix_val, 50.0, 20.0, timestamp, use_percentiles
        )
    
    if move_elevated and ff > 4.0 and corr > 0.15 and cpi > 3.0 and (vix_val is None or vix_elevated_stag):
        return _return_regime("STAGFLATION", "High rates + positive correlation + elevated vol in both markets + inflation")
    
    # PRIORITY 4: BOND BEAR MARKET (Enhanced with Percentiles)
    # Bond-specific stress without equity participation (e.g., 2022)
    # MOVE > 80th percentile, VIX < 50th percentile
    move_high = check_percentile_threshold(
        percentile_calculator, "move_index", move_index, 80.0, 120.0, timestamp, use_percentiles
    )
    vix_low = True
    if vix_val is not None:
        # Use 25.1 as absolute threshold to effectively allow VIX <= 25.0 (since function uses strict <)
        vix_low = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 50.0, 25.1, timestamp, use_percentiles
        )
    
    # Fed Funds > 3.0% (lowered from 3.5% to capture 2022 bond bear market, e.g., October 2022 FF=3.25%)
    if move_high and (vix_val is None or vix_low) and (move_vix_ratio is None or move_vix_ratio > 6) and ff > 3.0:
        return _return_regime("BOND_BEAR_MARKET", "Bond volatility elevated, equities calm - bond-specific stress")
    
    # PRIORITY 5: INFLATION STRESS (Enhanced with Percentiles)
    # High rates + positive correlation + inflation, but equity vol moderate
    # VIX < 70th percentile (moderate, not extreme)
    vix_moderate_inf = True
    if vix_val is not None:
        vix_moderate_inf = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 70.0, 30.0, timestamp, use_percentiles
        )
    # Fed Funds, CPI: Use absolute (well-defined levels)
    if ff > 4.0 and corr > 0.15 and cpi > 3.0 and (vix_val is None or vix_moderate_inf):
        return _return_regime("INFLATION_STRESS", "Inflation elevated, bonds don't hedge, equity vol moderate")
    
    # PRIORITY 6: HAWKISH REGIME (Enhanced with Percentiles)
    # Fed fighting inflation but markets not yet stressed
    # MOVE < 60th percentile, VIX < 60th percentile
    move_calm = check_percentile_threshold_less_than(
        percentile_calculator, "move_index", move_index, 60.0, 100.0, timestamp, use_percentiles
    )
    vix_calm = True
    if vix_val is not None:
        vix_calm = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 60.0, 25.0, timestamp, use_percentiles
        )
    # Fed Funds, CPI: Use absolute
    if ff > 3.5 and cpi > 3.0 and (vix_val is None or vix_calm) and move_calm:
        return _return_regime("HAWKISH", "Fed tightening cycle - inflation fight, markets not yet stressed")
    
    # PRIORITY 7: RATE NORMALIZATION (Enhanced with Percentiles)
    # Fed cutting from restrictive, inflation moderating, low volatility
    # MOVE < 40th percentile, VIX < 40th percentile
    move_low_norm = check_percentile_threshold_less_than(
        percentile_calculator, "move_index", move_index, 40.0, 90.0, timestamp, use_percentiles
    )
    vix_low_norm = True
    if vix_val is not None:
        vix_low_norm = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 40.0, 20.0, timestamp, use_percentiles
        )
    # Fed Funds, CPI: Use absolute
    # Fed Funds >= 2.5 (inclusive) to avoid gap with DOVISH_PIVOT (FF < 2.5)
    if ff >= 2.5 and ff < 4.5 and cpi < 3.5 and s_2y10y < 0 and (vix_val is None or vix_low_norm) and move_low_norm:
        return _return_regime("RATE_NORMALIZATION", "Fed easing from restrictive - soft landing path, low vol")
    
    # PRIORITY 8: DOVISH PIVOT (Enhanced with Percentiles)
    # Fed at accommodative levels with low volatility
    # MOVE < 30th percentile, VIX < 40th percentile
    move_low_dov = check_percentile_threshold_less_than(
        percentile_calculator, "move_index", move_index, 30.0, 80.0, timestamp, use_percentiles
    )
    vix_low_dov = True
    if vix_val is not None:
        vix_low_dov = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 40.0, 20.0, timestamp, use_percentiles
        )
    # Fed Funds, CPI: Use absolute
    if ff < 2.5 and cpi < 3.0 and (vix_val is None or vix_low_dov) and move_low_dov:
        return _return_regime("DOVISH_PIVOT", "Accommodative policy - growth support, low volatility")
    
    # PRIORITY 9: FLIGHT TO QUALITY (Enhanced with Percentiles)
    # Strong negative correlation during stress with SPY validation
    # MOVE or VIX elevated (percentile-based)
    move_stress = check_percentile_threshold(
        percentile_calculator, "move_index", move_index, 60.0, 80.0, timestamp, use_percentiles
    )
    vix_stress = False
    if vix_val is not None:
        vix_stress = check_percentile_threshold(
            percentile_calculator, "vix", vix_val, 50.0, 20.0, timestamp, use_percentiles
        )
    
    if corr < -0.2 and (move_stress or vix_stress):
        # Validate with SPY return if available: SPY down or TLT up = flight to quality
        if spy_ret is None or spy_ret < 0:
            return _return_regime("FLIGHT_TO_QUALITY", "Bonds hedging equities during stress - risk-off dynamics")
    
    # PRIORITY 10: TIGHTENING PLATEAU (Enhanced with Percentiles)
    # Rates restrictive, inflation moderating, volatility normalizing
    # MOVE < 70th percentile, VIX < 60th percentile
    move_moderate = check_percentile_threshold_less_than(
        percentile_calculator, "move_index", move_index, 70.0, 110.0, timestamp, use_percentiles
    )
    vix_moderate = True
    if vix_val is not None:
        vix_moderate = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 60.0, 25.0, timestamp, use_percentiles
        )
    # Fed Funds and CPI: Use absolute (well-defined levels)
    if ff > 4.0 and cpi < 3.5 and cpi > 2.0 and (vix_val is None or vix_moderate) and move_moderate:
        return _return_regime("TIGHTENING_PLATEAU", "Rates restrictive, inflation moderating, volatility normalizing")
    
    # PRIORITY 11: GOLDILOCKS (Enhanced with Percentiles)
    # Perfect conditions: low vol in both markets, inflation on target, negative correlation
    # MOVE < 30th percentile, VIX < 25th percentile
    move_low = check_percentile_threshold_less_than(
        percentile_calculator, "move_index", move_index, 30.0, 80.0, timestamp, use_percentiles
    )
    vix_low_gold = True
    if vix_val is not None:
        vix_low_gold = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 25.0, 15.0, timestamp, use_percentiles
        )
    # CPI and Fed Funds: Use absolute (well-defined target levels)
    if move_low and (vix_val is None or vix_low_gold) and cpi < 2.5 and cpi > 1.0 and ff < 3.0 and corr < 0:
        return _return_regime("GOLDILOCKS", "Low vol, 2% inflation target, supportive policy, bonds hedge equities")
    
    # PRIORITY 12: RISK-ON (Enhanced with Percentiles)
    # Normal conditions with risk appetite in both markets
    # MOVE < 50th percentile, VIX < 50th percentile
    move_normal = check_percentile_threshold_less_than(
        percentile_calculator, "move_index", move_index, 50.0, 90.0, timestamp, use_percentiles
    )
    vix_normal = True
    if vix_val is not None:
        vix_normal = check_percentile_threshold_less_than(
            percentile_calculator, "vix", vix_val, 50.0, 20.0, timestamp, use_percentiles
        )
    # CPI: Use absolute (3.0% is well-defined threshold)
    if move_normal and (vix_val is None or vix_normal) and cpi < 3.0 and (corr > 0 or spy_ret is None or spy_ret > 0):
        return _return_regime("RISK_ON", "Normal risk appetite conditions - equities and bonds both risk-on")
    
    # DEFAULT: TRANSITIONAL
    return _return_regime("TRANSITIONAL", "Mixed signals - regime in transition")


@dataclass
class HouseholdBalanceSheet:
    """Complete Z.1 B.103 household balance sheet snapshot.
    
    All values in trillions USD.
    """
    
    timestamp: datetime
    
    # Assets
    total_assets: float  # B.103 Line 1
    equities: float  # Corporate equities (B.103 Line 16)
    real_estate: float  # Owner-occupied real estate (B.103 Line 2)
    pensions: float  # Pension entitlements (B.103 Line 18)
    deposits: float  # Checkable, time, savings deposits (B.103 Lines 12-14)
    
    # Liabilities
    total_liabilities: float  # B.103 Line 41
    mortgages: float  # Home mortgage debt (B.103 Line 42)
    consumer_credit: float  # Credit cards, auto, student loans (B.103 Line 43)
    
    # Net Worth
    net_worth: float  # Assets - Liabilities (B.103 Line 50)
    
    # Derived allocation metrics (as percentages)
    @property
    def equity_allocation_pct(self) -> float:
        """Equities as % of total assets."""
        return (self.equities / self.total_assets * 100) if self.total_assets > 0 else 0.0
    
    @property
    def real_estate_allocation_pct(self) -> float:
        """Real estate as % of total assets."""
        return (self.real_estate / self.total_assets * 100) if self.total_assets > 0 else 0.0
    
    @property
    def pension_allocation_pct(self) -> float:
        """Pensions as % of total assets."""
        return (self.pensions / self.total_assets * 100) if self.total_assets > 0 else 0.0
    
    @property
    def deposit_allocation_pct(self) -> float:
        """Deposits as % of total assets."""
        return (self.deposits / self.total_assets * 100) if self.total_assets > 0 else 0.0
    
    # Derived risk metrics
    @property
    def leverage_ratio(self) -> float:
        """Total liabilities / Net worth. Higher = more levered."""
        return (self.total_liabilities / self.net_worth) if self.net_worth > 0 else 0.0
    
    @property
    def mortgage_ltv(self) -> float:
        """Mortgages / Real estate (sector-wide LTV proxy)."""
        return (self.mortgages / self.real_estate) if self.real_estate > 0 else 0.0
    
    @property
    def credit_to_deposits(self) -> float:
        """Consumer credit / Deposits (financial stress indicator)."""
        return (self.consumer_credit / self.deposits) if self.deposits > 0 else 0.0
    
    @property
    def liquid_ratio(self) -> float:
        """Deposits / Total assets (liquidity buffer)."""
        return (self.deposits / self.total_assets) if self.total_assets > 0 else 0.0
    
    # Risk assessment
    @property
    def leverage_status(self) -> str:
        """Assess household leverage health."""
        ratio = self.leverage_ratio
        if ratio >= 0.25:
            return "high"
        elif ratio >= 0.20:
            return "elevated"
        elif ratio >= 0.15:
            return "moderate"
        return "healthy"
    
    @property
    def liquidity_status(self) -> str:
        """Assess household liquidity health."""
        ratio = self.liquid_ratio
        if ratio >= 0.12:
            return "strong"
        elif ratio >= 0.08:
            return "adequate"
        elif ratio >= 0.05:
            return "tight"
        return "stressed"


@dataclass
class WealthCompositionData:
    """Household wealth composition metrics."""
    
    timestamp: datetime
    equity_value: float  # Household Corporate Equities (trillions)
    real_estate_value: float  # Household Real Estate (trillions)
    net_worth: float  # Total Household Net Worth (trillions)
    
    @property
    def wealth_ratio(self) -> float:
        """Equity/Real Estate ratio. >1.0 indicates equity overweight."""
        if self.real_estate_value <= 0:
            return 0.0
        return self.equity_value / self.real_estate_value
    
    @property
    def equity_pct_of_assets(self) -> float:
        """Equities as percentage of net worth."""
        if self.net_worth <= 0:
            return 0.0
        return (self.equity_value / self.net_worth) * 100
    
    @property
    def real_estate_pct_of_assets(self) -> float:
        """Real estate as percentage of net worth."""
        if self.net_worth <= 0:
            return 0.0
        return (self.real_estate_value / self.net_worth) * 100
    
    @property
    def warning_level(self) -> str:
        """Determine warning level based on wealth ratio."""
        ratio = self.wealth_ratio
        if ratio >= 1.2:
            return "extreme"
        elif ratio >= 1.0:
            return "elevated"
        elif ratio >= 0.8:
            return "moderate"
        return "normal"


@dataclass
class EquityRiskPremiumData:
    """Equity Risk Premium calculation data.
    
    Supports both calculated values (from PE) and override values (from actual data).
    When override values are set (from Shiller data), they take precedence.
    
    Includes yield-regime-adjusted ERP for better cross-era comparisons.
    """
    
    timestamp: datetime
    forward_pe: float  # S&P 500 Forward P/E ratio (or actual trailing PE from Shiller)
    ten_year_yield: float  # 10Y Treasury yield (percentage)
    two_year_yield: Optional[float] = None  # 2Y Treasury yield (percentage)
    three_month_yield: Optional[float] = None  # 3M Treasury yield (percentage)
    six_month_yield: Optional[float] = None  # 6M Treasury yield (percentage)
    thirty_year_yield: Optional[float] = None  # 30Y Treasury yield (percentage)
    
    # Override fields for actual data (from Shiller dataset)
    # These take precedence over calculated values when set
    _erp_override: Optional[float] = field(default=None, repr=False)
    _earnings_yield_override: Optional[float] = field(default=None, repr=False)
    
    # Historical context for yield-regime adjustment
    # Long-term average yield (1871-2023) is ~4.5%
    HISTORICAL_YIELD_AVG: float = field(default=4.5, repr=False)
    
    @property
    def earnings_yield(self) -> float:
        """Earnings yield = 1 / Forward P/E (as percentage).
        
        Uses actual data if available, otherwise calculates from PE.
        """
        if self._earnings_yield_override is not None:
            return self._earnings_yield_override
        if self.forward_pe <= 0:
            return 0.0
        return (1.0 / self.forward_pe) * 100
    
    @property
    def erp(self) -> float:
        """Equity Risk Premium = Earnings Yield - 10Y Yield (percentage points).
        
        Uses actual data if available, otherwise calculates.
        """
        if self._erp_override is not None:
            return self._erp_override
        return self.earnings_yield - self.ten_year_yield
    
    @property
    def yield_regime(self) -> str:
        """Categorize current yield regime for context."""
        y = self.ten_year_yield
        if y < 2.0:
            return "ultra_low"  # ZIRP era (2010-2021)
        elif y < 3.5:
            return "low"  # Below historical average
        elif y < 5.5:
            return "normal"  # Near historical average (3.5-5.5%)
        elif y < 7.5:
            return "high"  # 1990s-style
        return "very_high"  # 1980s-style
    
    @property
    def adjusted_erp(self) -> float:
        """Yield-regime-adjusted ERP.
        
        Normalizes ERP for the yield environment:
        - In high-yield eras (1980s-90s), even "fair" stocks had negative raw ERP
        - In low-yield eras (2010s), positive ERP was easier to achieve
        
        Formula: Raw ERP + (Yield - Historical Avg) × 0.5
        
        This adds ~1.5% to ERP in the 1990s (when yields were 6.5%+)
        and subtracts ~1% in ZIRP era (when yields were 2%)
        """
        yield_adjustment = (self.ten_year_yield - self.HISTORICAL_YIELD_AVG) * 0.5
        return self.erp + yield_adjustment
    
    @property
    def cape_zone(self) -> str:
        """CAPE-based valuation zone.
        
        Uses Shiller CAPE (P/E10) for historically accurate valuation:
        - CAPE > 35: Extreme (only 2000, 2021 peaks)
        - CAPE 25-35: Expensive
        - CAPE 18-25: Fair
        - CAPE 12-18: Attractive
        - CAPE < 12: Generational (very rare)
        
        This is the PRIMARY valuation signal - more reliable than ERP.
        """
        cape = self.forward_pe  # This is CAPE from Shiller data
        if cape > 35:
            return "extreme"
        elif cape > 25:
            return "expensive"
        elif cape > 18:
            return "fair"
        elif cape > 12:
            return "attractive"
        return "generational"
    
    @property
    def erp_status(self) -> str:
        """Determine status based on CAPE (primary signal).
        
        CAPE-based zones are historically accurate:
        - Correctly identifies 2000, 2021 as extreme
        - Shows 2009 as attractive (not just "fair")
        - Shows COVID 2020 as fair (not penalized for low yields)
        - Shows 2022 low as attractive
        """
        return self.cape_zone
    
    @property
    def raw_erp_status(self) -> str:
        """ERP-based status for comparison (secondary signal)."""
        erp = self.erp
        if erp < 0:
            return "extreme_bubble"
        elif erp < 1.5:
            return "bubble"
        elif erp < 3.0:
            return "expensive"
        elif erp < 5.0:
            return "fair_value"
        elif erp < 7.0:
            return "attractive"
        return "generational"


@dataclass
class MoveTltDivergenceData:
    """MOVE Index / TLT divergence metrics with regime classification data."""
    
    timestamp: datetime
    move_index: float  # ICE BofAML MOVE Index (bond volatility)
    tlt_price: float  # TLT ETF price
    tlt_daily_return: float  # TLT daily return (percentage)
    correlation_20d: float  # 20-day rolling correlation
    tlt_52w_low: float  # TLT 52-week low
    tlt_52w_high: float  # TLT 52-week high
    ten_year_yield: float  # 10Y Treasury yield
    spy_return: Optional[float] = None  # SPY daily return for risk-on/risk-off validation
    spy_close: Optional[float] = None  # SPY close price for index chart
    vix: Optional[float] = None  # VIX Index (equity volatility)
    
    # Regime classification inputs (from FRED)
    fed_funds: Optional[float] = None  # Federal Funds Effective Rate
    yield_2y: Optional[float] = None  # 2-Year Treasury Yield
    yield_6m: Optional[float] = None  # 6-Month Treasury Yield
    yield_3m: Optional[float] = None  # 3-Month Treasury Yield
    cpi_headline_yoy: Optional[float] = None  # CPI YoY% (headline)
    cpi_core_yoy: Optional[float] = None  # Core CPI YoY%
    spread_2y_6m: Optional[float] = None  # 2Y - 6M spread
    spread_2y_10y: Optional[float] = None  # 2Y - 10Y spread (curve)
    spread_3m_10y: Optional[float] = None  # 3M - 10Y spread (classic recession indicator)
    
    @property
    def is_tlt_near_low(self) -> bool:
        """Check if TLT is within 5% of 52-week low."""
        if self.tlt_52w_low <= 0:
            return False
        pct_from_low = ((self.tlt_price - self.tlt_52w_low) / self.tlt_52w_low) * 100
        return pct_from_low <= 5.0
    
    @property
    def divergence_signal(self) -> Optional[str]:
        """
        Detect 'Orderly Liquidity Decay' condition:
        - Negative MOVE/TLT correlation
        - MOVE below 70 (low volatility)
        - TLT near/at new lows
        """
        if (self.correlation_20d < 0 and 
            self.move_index < 70 and 
            self.is_tlt_near_low):
            return "orderly_liquidity_decay"
        elif self.correlation_20d < -0.3:
            return "divergence_building"
        elif self.move_index > 120:
            return "volatility_spike"
        return None
    
    @property
    def yield_band(self) -> str:
        """Categorize 10Y yield for scatter plot coloring."""
        y = self.ten_year_yield
        if y < 3.5:
            return "low"
        elif y < 4.0:
            return "moderate"
        elif y < 4.2:
            return "target_range"  # 4.10% - 4.20% highlight
        elif y < 4.5:
            return "elevated"
        return "high"


@dataclass
class ChartDataPoint:
    """Generic chart data point for time series."""
    
    date: str  # ISO format date string
    timestamp: datetime
    values: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RegimeClassification:
    """Complete regime classification result with confidence.
    
    Enhanced with confidence scores and metadata for SOTA regime classification.
    """
    
    regime_name: str
    description: str
    confidence: float  # 0.0-1.0, confidence in classification
    timestamp: datetime
    indicators_used: Dict[str, Any] = field(default_factory=dict)
    missing_indicators: List[str] = field(default_factory=list)
    
    def to_tuple(self) -> Tuple[str, str, float]:
        """Convert to tuple format for backward compatibility."""
        return (self.regime_name, self.description, self.confidence)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses."""
        return {
            "regime_name": self.regime_name,
            "description": self.description,
            "confidence": round(self.confidence, 3),
            "timestamp": self.timestamp.isoformat(),
            "indicators_used": self.indicators_used,
            "missing_indicators": self.missing_indicators,
        }


@dataclass
class ScatterDataPoint:
    """Data point for MOVE vs TLT scatter plot.
    
    Enhanced with full regime classification data.
    """
    
    date: str
    move_index: float  # MOVE Index (bond volatility)
    tlt_return: float  # TLT daily return (%)
    ten_year_yield: float  # 10Y Treasury yield
    yield_band: str  # Category for coloring
    spy_return: Optional[float] = None  # SPY return for quadrant classification
    spy_close: Optional[float] = None  # SPY close price for index chart
    correlation_20d: Optional[float] = None  # Rolling correlation for regime context
    tlt_price: Optional[float] = None  # TLT ETF price
    vix: Optional[float] = None  # VIX Index (equity volatility)
    
    # Regime classification data
    regime: Optional[str] = None  # Computed regime name
    regime_confidence: Optional[float] = None  # Confidence score (0.0-1.0)
    fed_funds: Optional[float] = None  # Federal Funds Rate
    yield_2y: Optional[float] = None  # 2-Year Treasury
    cpi_yoy: Optional[float] = None  # CPI YoY% (blended headline + core)
    spread_2y_10y: Optional[float] = None  # Yield curve (2Y-10Y)
    spread_3m_10y: Optional[float] = None  # Recession indicator (3M-10Y)


@dataclass
class WealthEffectAnalysis:
    """Complete wealth effect analysis result."""
    
    as_of: datetime
    
    # Current metrics
    current_wealth: Optional[WealthCompositionData] = None
    current_erp: Optional[EquityRiskPremiumData] = None
    current_divergence: Optional[MoveTltDivergenceData] = None
    current_balance_sheet: Optional[HouseholdBalanceSheet] = None  # NEW: Full B.103 data
    
    # Historical series for charts
    wealth_history: List[WealthCompositionData] = field(default_factory=list)
    erp_history: List[EquityRiskPremiumData] = field(default_factory=list)
    divergence_history: List[MoveTltDivergenceData] = field(default_factory=list)
    balance_sheet_history: List[HouseholdBalanceSheet] = field(default_factory=list)  # NEW
    
    # Chart-ready data
    chart_a_data: List[ChartDataPoint] = field(default_factory=list)  # Stacked area
    chart_b_data: List[ChartDataPoint] = field(default_factory=list)  # Yield vs ERP overlay
    chart_c_data: List[ScatterDataPoint] = field(default_factory=list)  # MOVE vs TLT scatter
    chart_d_data: List[ChartDataPoint] = field(default_factory=list)  # NEW: Balance sheet allocation
    
    # Reference levels
    dotcom_erp_level: float = -1.5  # ERP at Dot-Com peak (negative!)
    historical_erp_avg: float = 3.0  # Long-term average ERP
    
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class WealthEffectSummary:
    """Market intelligence summary for alerting."""
    
    timestamp: datetime
    
    # Primary signals
    wealth_flip_status: str  # "Active" or "Inactive"
    liquidity_regime: str  # "Fragile" or "Stable"
    mean_reversion_proximity: str  # "High", "Medium", or "Low"
    target_tlt_support: Optional[float]  # Primary volume-weighted support level
    
    # Detail metrics
    wealth_ratio: float
    erp_pct: float
    move_tlt_correlation: float
    tlt_52w_low: Optional[float]
    current_tlt: Optional[float]
    
    # Volume-weighted support details
    secondary_support: Optional[float] = None
    volume_poc: Optional[float] = None  # Point of Control (highest volume price)
    support_strength: Optional[float] = None  # 0-1 confidence score
    
    # Warning flags
    warnings: List[str] = field(default_factory=list)
    
    def to_json(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        return {
            "wealth_flip_status": self.wealth_flip_status,
            "liquidity_regime": self.liquidity_regime,
            "mean_reversion_proximity": self.mean_reversion_proximity,
            "target_tlt_support": self.target_tlt_support,
            "timestamp": self.timestamp.isoformat(),
            "details": {
                "wealth_ratio": round(self.wealth_ratio, 3),
                "erp_pct": round(self.erp_pct, 2),
                "move_tlt_correlation": round(self.move_tlt_correlation, 3),
                "tlt_52w_low": self.tlt_52w_low,
                "current_tlt": self.current_tlt,
            },
            "tlt_support": {
                "primary": self.target_tlt_support,
                "secondary": self.secondary_support,
                "volume_poc": self.volume_poc,
                "strength": self.support_strength,
            },
            "warnings": self.warnings,
        }

