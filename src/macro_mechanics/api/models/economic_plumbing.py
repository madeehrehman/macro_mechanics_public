"""Pydantic models for Economic Plumbing API responses."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# =============================================================================
# SOLVENCY MODULE MODELS
# =============================================================================

class SolvencyMetricsModel(BaseModel):
    """Current solvency metrics."""
    
    timestamp: str
    household_net_worth: float = Field(alias="householdNetWorth", description="Net worth in trillions USD")
    household_debt: float = Field(alias="householdDebt", description="Debt in trillions USD")
    household_equity_ratio: float = Field(alias="householdEquityRatio", description="Net Worth / Debt ratio")
    corporate_cash: Optional[float] = Field(alias="corporateCash", default=None, description="Corporate cash in trillions")
    fed_funds: Optional[float] = Field(alias="fedFunds", default=None, description="Federal Funds Rate %")
    solvency_status: str = Field(alias="solvencyStatus", description="fortress/healthy/caution/danger")
    distance_from_danger: float = Field(alias="distanceFromDanger", description="Distance from 5x danger zone")

    class Config:
        populate_by_name = True


class SolvencyChartPointModel(BaseModel):
    """Solvency chart data point."""
    
    date: str
    household_equity_ratio: float = Field(alias="householdEquityRatio")
    household_net_worth: float = Field(alias="householdNetWorth")
    household_debt: float = Field(alias="householdDebt")
    corporate_cash: Optional[float] = Field(alias="corporateCash", default=None)
    fed_funds: Optional[float] = Field(alias="fedFunds", default=None)
    solvency_status: str = Field(alias="solvencyStatus")

    class Config:
        populate_by_name = True


# =============================================================================
# PRODUCTIVITY MODULE MODELS
# =============================================================================

class ProductivityMetricsModel(BaseModel):
    """Current productivity metrics."""
    
    timestamp: str
    prime_age_participation: float = Field(alias="primeAgeParticipation", description="Prime-age (25-54) LFPR %")
    overall_participation: float = Field(alias="overallParticipation", description="Overall LFPR %")
    unemployment_rate: float = Field(alias="unemploymentRate", description="U3 unemployment %")
    real_gdp: float = Field(alias="realGdp", description="Real GDP in trillions")
    potential_gdp: float = Field(alias="potentialGdp", description="Potential GDP in trillions")
    output_gap_pct: float = Field(alias="outputGapPct", description="Output gap as %")
    engine_status: str = Field(alias="engineStatus", description="high_torque/strong/normal/weak")
    temperature_status: str = Field(alias="temperatureStatus", description="Running hot/cold status")

    class Config:
        populate_by_name = True


class ProductivityChartPointModel(BaseModel):
    """Productivity chart data point."""
    
    date: str
    prime_age_participation: float = Field(alias="primeAgeParticipation")
    output_gap_pct: float = Field(alias="outputGapPct")
    real_gdp: float = Field(alias="realGdp")
    potential_gdp: float = Field(alias="potentialGdp")
    engine_status: str = Field(alias="engineStatus")

    class Config:
        populate_by_name = True


# =============================================================================
# ASSET INTEGRITY MODULE MODELS
# =============================================================================

class AssetIntegrityMetricsModel(BaseModel):
    """Current asset integrity metrics (Tobin's Q)."""
    
    timestamp: str
    market_value_equities: float = Field(alias="marketValueEquities", description="Market value in trillions")
    replacement_cost: float = Field(alias="replacementCost", description="Replacement cost in trillions")
    tobins_q: float = Field(alias="tobinsQ", description="Market Value / Replacement Cost")
    speculation_premium_pct: float = Field(alias="speculationPremiumPct", description="% above physical cost")
    paper_wealth_premium: float = Field(alias="paperWealthPremium", description="Dollar amount of speculation in trillions")
    vs_historical_avg_pct: float = Field(alias="vsHistoricalAvgPct", description="% above/below historical avg Q (0.85)")
    fair_value_gap_pct: float = Field(alias="fairValueGapPct", description="% above fair value (Q=1.0)")
    bubble_status: str = Field(alias="bubbleStatus", description="extreme/elevated/warm/fair/undervalued")
    asce_infrastructure_grade: str = Field(alias="asceInfrastructureGrade", default="C")
    infrastructure_gap: float = Field(alias="infrastructureGap", default=3.7, description="Gap in trillions")

    class Config:
        populate_by_name = True


class AssetIntegrityChartPointModel(BaseModel):
    """Asset integrity chart data point."""
    
    date: str
    tobins_q: float = Field(alias="tobinsQ")
    market_value: float = Field(alias="marketValue")
    replacement_cost: float = Field(alias="replacementCost")
    bubble_status: str = Field(alias="bubbleStatus")

    class Config:
        populate_by_name = True


# =============================================================================
# LIQUIDITY MODULE MODELS
# =============================================================================

class LiquidityMetricsModel(BaseModel):
    """Current liquidity metrics."""
    
    timestamp: str
    
    # Net Liquidity components (trillions)
    net_liquidity: Optional[float] = Field(alias="netLiquidity", default=None, description="Fed BS - TGA - RRP (trillions)")
    fed_balance_sheet: Optional[float] = Field(alias="fedBalanceSheet", default=None, description="Fed total assets (trillions)")
    tga_balance: Optional[float] = Field(alias="tgaBalance", default=None, description="Treasury General Account (trillions)")
    reverse_repo: Optional[float] = Field(alias="reverseRepo", default=None, description="ON RRP (trillions)")
    
    # Money Supply
    m2: Optional[float] = Field(default=None, description="M2 money stock (trillions)")
    m2_yoy_pct: Optional[float] = Field(alias="m2YoyPct", default=None, description="M2 year-over-year %")
    m2_velocity: Optional[float] = Field(alias="m2Velocity", default=None, description="Velocity of M2")
    
    # Live market data
    treasury_bid_ask_spread: Optional[float] = Field(alias="treasuryBidAskSpread", default=None)
    treasury_depth_index: Optional[float] = Field(alias="treasuryDepthIndex", default=None)
    
    # Status
    liquidity_status: str = Field(alias="liquidityStatus", description="flowing/tight/stressed")
    pipes_status: str = Field(alias="pipesStatus", description="Human-readable status")
    liquidity_regime: Optional[str] = Field(alias="liquidityRegime", default=None, description="QE Flood/Expanding/Steady/Tightening/Draining")

    class Config:
        populate_by_name = True


class LiquidityChartPointModel(BaseModel):
    """Liquidity chart data point."""
    
    date: str
    net_liquidity: float = Field(alias="netLiquidity")
    fed_balance_sheet: float = Field(alias="fedBalanceSheet")
    tga: float
    reverse_repo: float = Field(alias="reverseRepo")
    m2: Optional[float] = None
    m2_yoy_pct: Optional[float] = Field(alias="m2YoyPct", default=None)
    m2_velocity: Optional[float] = Field(alias="m2Velocity", default=None)

    class Config:
        populate_by_name = True


# =============================================================================
# INFLATION & LABOR TIGHTNESS (Tier 1 Modern Phillips Curve)
# =============================================================================

class InflationMetricsModel(BaseModel):
    """Current inflation and expectations metrics."""
    
    timestamp: str
    cpi_headline_yoy_pct: Optional[float] = Field(alias="cpiHeadlineYoyPct", default=None)
    cpi_core_yoy_pct: Optional[float] = Field(alias="cpiCoreYoyPct", default=None)
    inflation_expectations_10y: Optional[float] = Field(alias="inflationExpectations10y", default=None)
    inflation_expectations_mich: Optional[float] = Field(alias="inflationExpectationsMich", default=None)
    inflation_expectations_5y: Optional[float] = Field(alias="inflationExpectations5y", default=None)

    class Config:
        populate_by_name = True


class InflationChartPointModel(BaseModel):
    """Inflation chart data point."""
    
    date: str
    cpi_headline_yoy_pct: Optional[float] = Field(alias="cpiHeadlineYoyPct", default=None)
    cpi_core_yoy_pct: Optional[float] = Field(alias="cpiCoreYoyPct", default=None)
    inflation_expectations_10y: Optional[float] = Field(alias="inflationExpectations10y", default=None)
    inflation_expectations_mich: Optional[float] = Field(alias="inflationExpectationsMich", default=None)
    inflation_expectations_5y: Optional[float] = Field(alias="inflationExpectations5y", default=None)

    class Config:
        populate_by_name = True


class LaborTightnessMetricsModel(BaseModel):
    """Current labor market tightness metrics (V/U ratio) plus Tier 2: unemployment rate, LFPR."""
    
    timestamp: str
    job_openings: float = Field(alias="jobOpenings")
    unemployed: float
    vacancy_unemployment_ratio: float = Field(alias="vacancyUnemploymentRatio")
    unemployment_rate: Optional[float] = Field(alias="unemploymentRate", default=None)
    prime_age_lfpr: Optional[float] = Field(alias="primeAgeLfpr", default=None)

    class Config:
        populate_by_name = True


class LaborTightnessChartPointModel(BaseModel):
    """Labor tightness chart data point."""
    
    date: str
    job_openings: float = Field(alias="jobOpenings")
    unemployed: float
    vacancy_unemployment_ratio: float = Field(alias="vacancyUnemploymentRatio")
    unemployment_rate: Optional[float] = Field(alias="unemploymentRate", default=None)
    prime_age_lfpr: Optional[float] = Field(alias="primeAgeLfpr", default=None)

    class Config:
        populate_by_name = True


# =============================================================================
# SHOCK RESISTANCE SCORE
# =============================================================================

class ShockResistanceScoreModel(BaseModel):
    """Composite Shock Resistance Score."""
    
    timestamp: str
    household_score: float = Field(alias="householdScore", description="Household component (0-10)")
    corporate_score: float = Field(alias="corporateScore", description="Corporate component (0-10)")
    overall_score: float = Field(alias="overallScore", description="Composite score (0-10)")
    percentile_vs_history: float = Field(alias="percentileVsHistory", description="Historical percentile (0-100)")
    rating: str = Field(description="Exceptional/Strong/Adequate/Vulnerable/Critical")

    class Config:
        populate_by_name = True


# =============================================================================
# COMBINED ANALYSIS RESPONSE
# =============================================================================

class EconomicPlumbingAnalysisResponse(BaseModel):
    """Full economic plumbing analysis response."""
    
    as_of: str = Field(alias="asOf")
    
    # Current metrics for each module
    solvency: Optional[SolvencyMetricsModel] = None
    liquidity: Optional[LiquidityMetricsModel] = None
    asset_integrity: Optional[AssetIntegrityMetricsModel] = Field(alias="assetIntegrity", default=None)
    productivity: Optional[ProductivityMetricsModel] = None
    inflation: Optional[InflationMetricsModel] = None
    labor_tightness: Optional[LaborTightnessMetricsModel] = Field(alias="laborTightness", default=None)

    # Composite score
    shock_resistance: Optional[ShockResistanceScoreModel] = Field(alias="shockResistance", default=None)

    # Chart data
    solvency_history: List[SolvencyChartPointModel] = Field(alias="solvencyHistory", default_factory=list)
    productivity_history: List[ProductivityChartPointModel] = Field(alias="productivityHistory", default_factory=list)
    asset_integrity_history: List[AssetIntegrityChartPointModel] = Field(alias="assetIntegrityHistory", default_factory=list)
    liquidity_history: List[LiquidityChartPointModel] = Field(alias="liquidityHistory", default_factory=list)
    inflation_history: List[InflationChartPointModel] = Field(alias="inflationHistory", default_factory=list)
    labor_tightness_history: List[LaborTightnessChartPointModel] = Field(alias="laborTightnessHistory", default_factory=list)
    
    # Overall health
    overall_health: str = Field(alias="overallHealth", default="robust")
    
    # Metadata
    data_points: Dict[str, int] = Field(alias="dataPoints", default_factory=dict)

    class Config:
        populate_by_name = True


class EconomicPlumbingRefreshResponse(BaseModel):
    """Response for data refresh endpoint."""
    
    fred_rows: int = Field(alias="fredRows")
    started_at: str = Field(alias="startedAt")
    completed_at: str = Field(alias="completedAt")
    series_refreshed: List[str] = Field(alias="seriesRefreshed")
    liquidity_snapshot_persisted: bool = Field(default=False, alias="liquiditySnapshotPersisted")
    liquidity_status: Optional[str] = Field(default=None, alias="liquidityStatus")

    class Config:
        populate_by_name = True

