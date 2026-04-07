"""Data models for the Economic Plumbing Command Center.

Defines structures for the four command modules:
- Solvency (The Cushion)
- Liquidity (The Pipes)
- Asset Integrity (The Foundation)
- Productivity (The Engine)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


# =============================================================================
# SOLVENCY MODULE (The Cushion)
# =============================================================================

@dataclass
class SolvencyMetrics:
    """Solvency metrics - the shock absorbers of the economy.
    
    Measures the "cushion" that lets the economy survive black swan events
    like the 2025 tariff announcements.
    """
    
    timestamp: datetime
    
    # Household Balance Sheet
    household_net_worth: float  # Trillions USD (Z.1 BOGZ1FL192090005Q)
    household_debt: float  # Trillions USD (Z.1 BOGZ1FL194104005Q)
    
    # Corporate Reserves
    corporate_cash: Optional[float] = None  # Trillions USD (QFRTCASHINFUSNO aggregate)
    
    # Policy context
    fed_funds: Optional[float] = None  # Federal Funds Rate % (for chart/second axis)
    
    @property
    def household_equity_ratio(self) -> float:
        """Net Worth / Debt ratio.
        
        - > 9x: Strong cushion (current ~9.2x as of 2025)
        - 7-9x: Healthy
        - 5-7x: Caution
        - < 5x: Danger zone (2008 was ~5x)
        """
        if self.household_debt <= 0:
            return 0.0
        return self.household_net_worth / self.household_debt
    
    @property
    def solvency_status(self) -> str:
        """Assess solvency health based on equity ratio."""
        ratio = self.household_equity_ratio
        if ratio >= 9.0:
            return "fortress"  # Exceptional - can absorb major shocks
        elif ratio >= 7.0:
            return "healthy"
        elif ratio >= 5.0:
            return "caution"
        return "danger"  # 2008 crisis level
    
    @property
    def distance_from_danger(self) -> float:
        """How far above the 2008 danger zone (5x) we are."""
        return self.household_equity_ratio - 5.0


@dataclass
class ShockResistanceScore:
    """Composite Shock Resistance Score.
    
    Combines household solvency with corporate cash reserves to create
    a single metric for economic shock absorption capacity.
    
    As of late 2025, this score is at an all-time high, explaining why
    the economy "passed every stressor like a blip."
    """
    
    timestamp: datetime
    
    # Component scores (0-10 scale)
    household_score: float  # Based on equity ratio
    corporate_score: float  # Based on cash reserves
    
    # Composite
    overall_score: float  # Weighted combination
    
    # Historical context
    percentile_vs_history: float  # 0-100 percentile rank
    
    @property
    def rating(self) -> str:
        """Human-readable rating."""
        if self.overall_score >= 9.0:
            return "Exceptional"
        elif self.overall_score >= 7.5:
            return "Strong"
        elif self.overall_score >= 6.0:
            return "Adequate"
        elif self.overall_score >= 4.0:
            return "Vulnerable"
        return "Critical"


# =============================================================================
# LIQUIDITY MODULE (The Pipes)
# =============================================================================

@dataclass
class LiquidityMetrics:
    """Liquidity metrics - the pipes that carry money through the system.
    
    Net Liquidity = Fed Balance Sheet - TGA - Reverse Repo
    This is what hedge funds actually watch.
    """
    
    timestamp: datetime
    
    # Net Liquidity Components (trillions)
    net_liquidity: Optional[float] = None  # Fed BS - TGA - RRP
    fed_balance_sheet: Optional[float] = None  # Fed total assets
    tga_balance: Optional[float] = None  # Treasury General Account
    reverse_repo: Optional[float] = None  # ON RRP usage
    
    # Money Supply
    m2: Optional[float] = None  # M2 money stock (trillions)
    m2_yoy_pct: Optional[float] = None  # M2 year-over-year % change
    m2_velocity: Optional[float] = None  # Velocity of M2
    
    # Treasury Market Health (live from IBKR)
    treasury_bid_ask_spread: Optional[float] = None  # Basis points (10Y notes)
    treasury_depth_index: Optional[float] = None  # Relative depth measure
    
    # Fed Facilities (deprecated - now using net_liquidity)
    fed_srf_usage: Optional[float] = None  # Standing Repo Facility usage (billions)
    fed_rrp_usage: Optional[float] = None  # Reverse Repo usage (billions)
    
    # Banking Liquidity
    bank_reserves: Optional[float] = None  # Total bank reserves (billions)
    
    @property
    def liquidity_status(self) -> str:
        """Assess overall liquidity health based on net liquidity trends."""
        # If net liquidity is shrinking fast, that's a problem
        if self.net_liquidity and self.net_liquidity < 3.0:  # Below $3T threshold
            return "stressed"
        # If M2 is contracting
        if self.m2_yoy_pct and self.m2_yoy_pct < -2.0:
            return "tight"
        # If treasury spreads widen significantly
        if self.treasury_bid_ask_spread and self.treasury_bid_ask_spread > 5:  # 5 bps
            return "tight"
        return "flowing"
    
    @property
    def pipes_status(self) -> str:
        """Simplified status for dashboard."""
        status = self.liquidity_status
        if status == "flowing":
            return "✓ Clear"
        elif status == "tight":
            return "⚠ Tight"
        return "🚨 Clogged"
    
    @property
    def liquidity_regime(self) -> str:
        """Determine the current liquidity regime."""
        if self.m2_yoy_pct is None:
            return "unknown"
        
        m2_growth = self.m2_yoy_pct
        velocity = self.m2_velocity or 1.0
        
        if m2_growth > 10 and velocity < 1.2:
            return "QE Flood"  # Massive liquidity injection
        elif m2_growth > 5:
            return "Expanding"  # Normal expansion
        elif m2_growth > 0:
            return "Steady"  # Stable growth
        elif m2_growth > -5:
            return "Tightening"  # QT or organic contraction
        else:
            return "Draining"  # Severe contraction


# =============================================================================
# ASSET INTEGRITY MODULE (The Foundation)
# =============================================================================

@dataclass
class AssetIntegrityMetrics:
    """Asset integrity metrics - separating paper wealth from physical value.
    
    Measures the "foundation" - how much of our wealth is real vs speculative.
    """
    
    timestamp: datetime
    
    # Tobin's Q: Market Value / Replacement Cost
    market_value_equities: float  # Trillions (Wilshire 5000 or similar)
    replacement_cost: float  # Trillions (Net worth at replacement cost)
    
    # Infrastructure (static/semi-static data)
    asce_infrastructure_grade: str = "C"  # ASCE grade (A-F)
    infrastructure_gap: float = 3.7  # Investment gap in trillions
    
    @property
    def tobins_q(self) -> float:
        """
        Tobin's Q ratio: Market Value / Replacement Cost.
        
        Definition: Tobin, J. (1969). "A General Equilibrium Approach To Monetary Theory"
        - Q = 1.0: Fair value (market value = replacement cost)
        - Q < 1.0: Undervalued (market below replacement cost)
        - Q > 1.0: Overvalued (market above replacement cost)
        
        Historical context (Federal Reserve Z.1 Flow of Funds data):
        - Long-term average (1952-2024): ~0.85 (calculated from actual data)
        - Dot-com peak (2000): ~1.8
        - 2008 trough: ~0.5
        - Current (Dec 2025): ~1.9
        
        Interpretation thresholds:
        - Q > 1.5: Bubble territory (Smithers & Wright, 2000)
        - Q > 2.0: Extreme valuation (rare historical peaks)
        """
        if self.replacement_cost <= 0:
            return 0.0
        return self.market_value_equities / self.replacement_cost
    
    @property
    def speculation_premium_pct(self) -> float:
        """How much above the "physical" cost we are."""
        q = self.tobins_q
        if q <= 1.0:
            return 0.0
        return (q - 1.0) * 100
    
    @property
    def paper_wealth_premium(self) -> float:
        """Dollar amount of 'paper' wealth above physical value (trillions).
        
        This is the speculative premium in absolute terms - how much
        of market cap is "air" rather than backed by real assets.
        """
        return max(0, self.market_value_equities - self.replacement_cost)
    
    def vs_historical_avg_pct(self, historical_avg: float = 0.85) -> float:
        """How far above/below the long-term historical average Q.
        
        Historical average Tobin's Q is calculated from actual FRED data (1952-2024).
        Default value of 0.85 is based on empirical calculation from historical data.
        
        Historical context:
        - Dot-com peak: ~1.8 (+112% vs avg)
        - 2008 trough: ~0.5 (-41% vs avg)
        - Current: ~1.9 (+124% vs avg)
        
        Args:
            historical_avg: Historical average Tobin's Q (default 0.85, calculated from data)
        """
        return ((self.tobins_q / historical_avg) - 1.0) * 100
    
    @property
    def fair_value_gap_pct(self) -> float:
        """How far above 'fair value' (Q=1.0) the market is.
        
        Q=1.0 means market value = replacement cost (fair value).
        Returns % above fair value (negative if undervalued).
        """
        return (self.tobins_q - 1.0) * 100
    
    @property
    def bubble_status(self) -> str:
        """
        Assess speculation level based on Tobin's Q ratio.
        
        Thresholds are based on:
        - Academic consensus: Q = 1.0 represents fair value (market = replacement cost)
          (Tobin, J. (1969). "A General Equilibrium Approach To Monetary Theory")
        - Historical context: Dot-com peak (2000) reached Q ≈ 1.8, indicating Q > 1.5
          as bubble territory (Federal Reserve Z.1 Flow of Funds data)
        - Empirical evidence: Q > 2.0 represents extreme valuations rarely seen in history
          (Smithers & Wright, "Valuing Wall Street", 2000)
        
        Interpretation:
        - Q < 1.0: Market values assets below replacement cost (undervalued)
        - Q = 1.0: Fair value (market = replacement cost)
        - Q > 1.0: Market values assets above replacement cost (growth premium)
        - Q > 1.5: Significant speculative premium (bubble territory)
        - Q > 2.0: Extreme valuation (rare historical peaks)
        """
        q = self.tobins_q
        if q > 2.0:
            return "extreme"  # Significantly detached from reality
        elif q > 1.5:
            return "elevated"  # Bubble territory (dot-com peak was ~1.8)
        elif q > 1.2:
            return "warm"  # Elevated but not extreme
        elif q > 1.0:
            return "fair"  # Above fair value but reasonable
        return "undervalued"  # Rare buying opportunity


# =============================================================================
# PRODUCTIVITY MODULE (The Engine)
# =============================================================================

@dataclass
class ProductivityMetrics:
    """Productivity metrics - the fuel running through the system.
    
    The "engine" that drives economic throughput.
    """
    
    timestamp: datetime
    
    # Labor Force
    prime_age_participation: float  # Prime-age (25-54) labor participation rate
    overall_participation: float  # Overall labor force participation rate
    unemployment_rate: float  # U3 unemployment rate
    
    # Output
    real_gdp: float  # Real GDP (trillions, annualized)
    potential_gdp: float  # Potential GDP (trillions)
    
    @property
    def output_gap_pct(self) -> float:
        """Output Gap = (Real - Potential) / Potential × 100.
        
        - Positive: Economy running "hot" (above potential)
        - Negative: Economy running "cold" (below potential, slack)
        - Current (Q3 2025): Running hot at ~4.3% growth
        """
        if self.potential_gdp <= 0:
            return 0.0
        return ((self.real_gdp - self.potential_gdp) / self.potential_gdp) * 100
    
    @property
    def engine_status(self) -> str:
        """Assess engine health based on labor participation and output."""
        # Prime-age participation is key "torque" indicator
        if self.prime_age_participation >= 83.5:
            return "high_torque"  # Highest since early 2000s
        elif self.prime_age_participation >= 82.0:
            return "strong"
        elif self.prime_age_participation >= 80.0:
            return "normal"
        return "weak"
    
    @property
    def temperature_status(self) -> str:
        """Is the economy running hot or cold?"""
        gap = self.output_gap_pct
        if gap > 2.0:
            return "🔥 Running Hot"
        elif gap > 0.5:
            return "Warm"
        elif gap > -0.5:
            return "Goldilocks"
        elif gap > -2.0:
            return "Cool"
        return "❄️ Running Cold"


# =============================================================================
# INFLATION & EXPECTATIONS (Tier 1 Modern Phillips Curve)
# =============================================================================

@dataclass
class InflationMetrics:
    """Inflation and inflation expectations - Modern Phillips Curve inputs."""

    timestamp: datetime

    # Inflation (realized)
    cpi_headline_yoy_pct: Optional[float] = None  # CPI YoY %
    cpi_core_yoy_pct: Optional[float] = None  # Core CPI YoY %

    # Inflation expectations
    inflation_expectations_10y: Optional[float] = None  # 10Y Breakeven %
    inflation_expectations_mich: Optional[float] = None  # Michigan 1Y %
    inflation_expectations_5y: Optional[float] = None  # Cleveland Fed 5Y %


@dataclass
class LaborTightnessMetrics:
    """Labor market tightness - V/U ratio plus Tier 2: unemployment rate, prime-age LFPR."""

    timestamp: datetime
    job_openings: float  # Thousands
    unemployed: float  # Thousands
    vacancy_unemployment_ratio: float  # V/U ratio
    unemployment_rate: Optional[float] = None  # U3 %
    prime_age_lfpr: Optional[float] = None  # Prime-age (25-54) LFPR %


# =============================================================================
# COMBINED ANALYSIS
# =============================================================================

@dataclass
class EconomicPlumbingAnalysis:
    """Complete Economic Plumbing analysis combining all four modules."""
    
    as_of: datetime
    
    # Module data
    solvency: Optional[SolvencyMetrics] = None
    liquidity: Optional[LiquidityMetrics] = None
    asset_integrity: Optional[AssetIntegrityMetrics] = None
    productivity: Optional[ProductivityMetrics] = None
    inflation: Optional[InflationMetrics] = None
    labor_tightness: Optional[LaborTightnessMetrics] = None

    # Composite score
    shock_resistance: Optional[ShockResistanceScore] = None

    # Historical data for charts
    solvency_history: List[SolvencyMetrics] = field(default_factory=list)
    productivity_history: List[ProductivityMetrics] = field(default_factory=list)
    asset_integrity_history: List[AssetIntegrityMetrics] = field(default_factory=list)
    liquidity_history: List["LiquidityChartPoint"] = field(default_factory=list)
    inflation_history: List["InflationChartPoint"] = field(default_factory=list)
    labor_tightness_history: List["LaborTightnessChartPoint"] = field(default_factory=list)
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def overall_health(self) -> str:
        """Overall economic plumbing health assessment."""
        issues = []
        
        if self.solvency and self.solvency.solvency_status == "danger":
            issues.append("solvency")
        if self.liquidity and self.liquidity.liquidity_status == "stressed":
            issues.append("liquidity")
        if self.asset_integrity and self.asset_integrity.bubble_status == "extreme":
            issues.append("bubble")
        if self.productivity and self.productivity.engine_status == "weak":
            issues.append("productivity")
        
        if not issues:
            return "robust"
        elif len(issues) == 1:
            return "watch"
        elif len(issues) == 2:
            return "caution"
        return "critical"


# =============================================================================
# CHART DATA MODELS
# =============================================================================

@dataclass
class SolvencyChartPoint:
    """Data point for solvency time series chart."""
    date: str
    household_equity_ratio: float
    household_net_worth: float  # Trillions
    household_debt: float  # Trillions
    corporate_cash: Optional[float] = None  # Trillions
    fed_funds: Optional[float] = None  # Federal Funds Rate %
    solvency_status: str = "healthy"


@dataclass
class ProductivityChartPoint:
    """Data point for productivity time series chart."""
    date: str
    prime_age_participation: float
    output_gap_pct: float
    real_gdp: float
    potential_gdp: float
    engine_status: str = "normal"


@dataclass
class AssetIntegrityChartPoint:
    """Data point for Tobin's Q time series chart."""
    date: str
    tobins_q: float
    market_value: float  # Trillions
    replacement_cost: float  # Trillions
    bubble_status: str = "fair"


@dataclass
class InflationChartPoint:
    """Data point for inflation & expectations time series chart."""
    date: str
    cpi_headline_yoy_pct: Optional[float] = None
    cpi_core_yoy_pct: Optional[float] = None
    inflation_expectations_10y: Optional[float] = None
    inflation_expectations_mich: Optional[float] = None
    inflation_expectations_5y: Optional[float] = None


@dataclass
class LaborTightnessChartPoint:
    """Data point for labor market chart - V/U ratio, job openings, unemployed, unemployment rate, LFPR."""
    date: str
    job_openings: float
    unemployed: float
    vacancy_unemployment_ratio: float
    unemployment_rate: Optional[float] = None  # U3 %
    prime_age_lfpr: Optional[float] = None  # Prime-age LFPR %


@dataclass
class LiquidityChartPoint:
    """Data point for liquidity time series chart."""
    date: str
    net_liquidity: float  # Trillions (Fed BS - TGA - RRP)
    fed_balance_sheet: float  # Trillions
    tga: float  # Trillions
    reverse_repo: float  # Trillions
    m2: Optional[float] = None  # Trillions
    m2_yoy_pct: Optional[float] = None  # Year-over-year %
    m2_velocity: Optional[float] = None

