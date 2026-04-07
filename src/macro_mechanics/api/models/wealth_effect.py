"""Pydantic models for Wealth Effect API responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class WealthCompositionModel(BaseModel):
    """Current wealth composition metrics."""

    timestamp: str
    equity_value_t: float = Field(alias="equityValueT", description="Household equities in trillions")
    real_estate_value_t: float = Field(alias="realEstateValueT", description="Household real estate in trillions")
    net_worth_t: float = Field(alias="netWorthT", description="Total net worth in trillions")
    wealth_ratio: float = Field(alias="wealthRatio", description="Equity/Real Estate ratio")
    equity_pct: float = Field(alias="equityPct", description="Equities as % of net worth")
    real_estate_pct: float = Field(alias="realEstatePct", description="Real estate as % of net worth")
    warning_level: str = Field(alias="warningLevel", description="normal/moderate/elevated/extreme")

    class Config:
        populate_by_name = True


class EquityRiskPremiumModel(BaseModel):
    """Equity risk premium metrics with CAPE-based valuation."""

    timestamp: str
    forward_pe: float = Field(alias="forwardPE", description="Shiller CAPE (P/E10) ratio")
    ten_year_yield: float = Field(alias="tenYearYield", description="10Y Treasury yield (%)")
    earnings_yield: float = Field(alias="earningsYield", description="Earnings yield (%)")
    erp: float = Field(description="Raw Equity Risk Premium (%)")
    adjusted_erp: float = Field(alias="adjustedErp", description="Yield-regime-adjusted ERP (%)")
    yield_regime: str = Field(alias="yieldRegime", description="Yield regime: ultra_low/low/normal/high/very_high")
    cape_zone: str = Field(alias="capeZone", description="CAPE-based valuation: extreme/expensive/fair/attractive/generational")
    erp_status: str = Field(alias="erpStatus", description="Primary status based on CAPE")
    raw_erp_status: str = Field(alias="rawErpStatus", description="Secondary status based on raw ERP")

    class Config:
        populate_by_name = True


class MoveTltDivergenceModel(BaseModel):
    """MOVE/TLT divergence metrics."""

    timestamp: str
    move_index: float = Field(alias="moveIndex", description="MOVE Index value")
    tlt_price: float = Field(alias="tltPrice", description="TLT ETF price")
    tlt_daily_return: float = Field(alias="tltDailyReturn", description="TLT daily return (%)")
    correlation_20d: float = Field(alias="correlation20d", description="20-day MOVE/TLT correlation")
    tlt_52w_low: float = Field(alias="tlt52wLow", description="TLT 52-week low")
    tlt_52w_high: float = Field(alias="tlt52wHigh", description="TLT 52-week high")
    divergence_signal: Optional[str] = Field(alias="divergenceSignal", default=None)
    yield_band: str = Field(alias="yieldBand", description="10Y yield band for coloring")
    spy_return: Optional[float] = Field(alias="spyReturn", default=None, description="SPY daily return (%) for risk-on/risk-off validation")

    class Config:
        populate_by_name = True


class ChartADataPointModel(BaseModel):
    """Chart A data point: Wealth composition stacked area."""

    date: str
    equity_pct: float = Field(alias="equityPct")
    real_estate_pct: float = Field(alias="realEstatePct")
    wealth_ratio: float = Field(alias="wealthRatio")
    warning_level: str = Field(alias="warningLevel")

    class Config:
        populate_by_name = True


class ChartBDataPointModel(BaseModel):
    """Chart B data point: Yield vs CAPE-based valuation."""

    date: str
    ten_year_yield: float = Field(alias="tenYearYield")
    two_year_yield: Optional[float] = Field(alias="twoYearYield", default=None, description="2-Year Treasury Yield")
    three_month_yield: Optional[float] = Field(alias="threeMonthYield", default=None, description="3-Month Treasury Yield (Most Reliable Recession Indicator)")
    six_month_yield: Optional[float] = Field(alias="sixMonthYield", default=None, description="6-Month Treasury Yield")
    thirty_year_yield: Optional[float] = Field(alias="thirtyYearYield", default=None, description="30-Year Treasury Yield")
    cape: float = Field(description="Shiller CAPE (P/E10)")
    erp: float = Field(description="Raw ERP")
    adjusted_erp: float = Field(alias="adjustedErp", description="Yield-regime-adjusted ERP")
    earnings_yield: float = Field(alias="earningsYield")
    yield_regime: str = Field(alias="yieldRegime", description="Yield regime classification")
    cape_zone: str = Field(alias="capeZone", description="CAPE-based valuation zone")
    erp_status: str = Field(alias="erpStatus", description="Primary status (CAPE-based)")
    raw_erp_status: str = Field(alias="rawErpStatus", description="Secondary status (ERP-based)")

    class Config:
        populate_by_name = True


class ChartCDataPointModel(BaseModel):
    """Chart C data point: MOVE vs TLT scatter with full regime classification."""

    date: str
    move_index: float = Field(alias="moveIndex")
    tlt_return: float = Field(alias="tltReturn")
    ten_year_yield: float = Field(alias="tenYearYield")
    yield_band: str = Field(alias="yieldBand")
    spy_return: Optional[float] = Field(alias="spyReturn", default=None, description="SPY daily return (%)")
    spy_close: Optional[float] = Field(alias="spyClose", default=None, description="SPY close price")
    correlation_20d: Optional[float] = Field(alias="correlation20d", default=None, description="20-day rolling correlation")
    tlt_price: Optional[float] = Field(alias="tltPrice", default=None, description="TLT ETF price")
    vix: Optional[float] = Field(default=None, description="VIX Index (equity volatility)")
    
    # Level-based regime classification
    regime: Optional[str] = Field(default=None, description="Market regime from level-based classification")
    fed_funds: Optional[float] = Field(alias="fedFunds", default=None, description="Federal Funds Rate")
    yield_2y: Optional[float] = Field(alias="yield2y", default=None, description="2-Year Treasury Yield")
    cpi_yoy: Optional[float] = Field(alias="cpiYoy", default=None, description="CPI YoY% (blended)")
    spread_2y_10y: Optional[float] = Field(alias="spread2y10y", default=None, description="2Y-10Y spread (curve)")
    spread_3m_10y: Optional[float] = Field(alias="spread3m10y", default=None, description="3M-10Y spread")

    class Config:
        populate_by_name = True


class HouseholdBalanceSheetModel(BaseModel):
    """Z.1 B.103 Household Balance Sheet snapshot."""

    timestamp: str
    
    # Assets (trillions USD)
    total_assets: float = Field(alias="totalAssets", description="Total assets")
    equities: float = Field(description="Corporate equities")
    real_estate: float = Field(alias="realEstate", description="Owner-occupied real estate")
    pensions: float = Field(description="Pension entitlements")
    deposits: float = Field(description="Bank deposits")
    
    # Liabilities (trillions USD)
    total_liabilities: float = Field(alias="totalLiabilities", description="Total liabilities")
    mortgages: float = Field(description="Mortgage debt")
    consumer_credit: float = Field(alias="consumerCredit", description="Consumer credit")
    
    # Net Worth
    net_worth: float = Field(alias="netWorth", description="Net worth (assets - liabilities)")
    
    # Allocation percentages
    equity_allocation_pct: float = Field(alias="equityAllocationPct", description="Equities % of assets")
    real_estate_allocation_pct: float = Field(alias="realEstateAllocationPct", description="Real estate % of assets")
    pension_allocation_pct: float = Field(alias="pensionAllocationPct", description="Pensions % of assets")
    deposit_allocation_pct: float = Field(alias="depositAllocationPct", description="Deposits % of assets")
    
    # Risk ratios
    leverage_ratio: float = Field(alias="leverageRatio", description="Liabilities / Net Worth (%)")
    mortgage_ltv: float = Field(alias="mortgageLtv", description="Mortgages / Real Estate (%)")
    credit_to_deposits: float = Field(alias="creditToDeposits", description="Consumer Credit / Deposits (%)")
    liquid_ratio: float = Field(alias="liquidRatio", description="Deposits / Total Assets (%)")
    
    # Status indicators
    leverage_status: str = Field(alias="leverageStatus", description="healthy/moderate/elevated/high")
    liquidity_status: str = Field(alias="liquidityStatus", description="stressed/tight/adequate/strong")

    class Config:
        populate_by_name = True


class ChartDDataPointModel(BaseModel):
    """Chart D data point: Balance sheet visualization."""

    date: str
    
    # Asset values (trillions)
    total_assets: float = Field(alias="totalAssets")
    equities: float
    real_estate: float = Field(alias="realEstate")
    pensions: float
    deposits: float
    
    # Liability values (trillions)
    total_liabilities: float = Field(alias="totalLiabilities")
    mortgages: float
    consumer_credit: float = Field(alias="consumerCredit")
    
    # Net worth
    net_worth: float = Field(alias="netWorth")
    
    # Allocation percentages
    equity_allocation_pct: float = Field(alias="equityAllocationPct")
    real_estate_allocation_pct: float = Field(alias="realEstateAllocationPct")
    pension_allocation_pct: float = Field(alias="pensionAllocationPct")
    deposit_allocation_pct: float = Field(alias="depositAllocationPct")
    
    # Risk ratios (as percentages)
    leverage_ratio: float = Field(alias="leverageRatio")
    mortgage_ltv: float = Field(alias="mortgageLtv")
    credit_to_deposits: float = Field(alias="creditToDeposits")
    liquid_ratio: float = Field(alias="liquidRatio")
    
    # Status
    leverage_status: str = Field(alias="leverageStatus")
    liquidity_status: str = Field(alias="liquidityStatus")

    class Config:
        populate_by_name = True


class DataFreshnessModel(BaseModel):
    """Data freshness status for each series."""

    equities: Optional[str] = None
    real_estate: Optional[str] = Field(alias="realEstate", default=None)
    net_worth: Optional[str] = Field(alias="netWorth", default=None)
    ten_year_yield: Optional[str] = Field(alias="tenYearYield", default=None)
    hy_index: Optional[str] = Field(alias="hyIndex", default=None)
    # NEW: Balance sheet series freshness
    total_assets: Optional[str] = Field(alias="totalAssets", default=None)
    total_liabilities: Optional[str] = Field(alias="totalLiabilities", default=None)
    pensions: Optional[str] = None
    deposits: Optional[str] = None
    consumer_credit: Optional[str] = Field(alias="consumerCredit", default=None)
    mortgages: Optional[str] = None

    class Config:
        populate_by_name = True


class WealthEffectAnalysisResponse(BaseModel):
    """Full wealth effect analysis response."""

    as_of: str = Field(alias="asOf")

    # Current metrics
    current_wealth: Optional[WealthCompositionModel] = Field(alias="currentWealth", default=None)
    current_erp: Optional[EquityRiskPremiumModel] = Field(alias="currentErp", default=None)
    current_divergence: Optional[MoveTltDivergenceModel] = Field(alias="currentDivergence", default=None)
    current_balance_sheet: Optional[HouseholdBalanceSheetModel] = Field(alias="currentBalanceSheet", default=None)

    # Chart data arrays
    chart_a_data: List[ChartADataPointModel] = Field(alias="chartAData", default_factory=list)
    chart_b_data: List[ChartBDataPointModel] = Field(alias="chartBData", default_factory=list)
    chart_c_data: List[ChartCDataPointModel] = Field(alias="chartCData", default_factory=list)
    chart_d_data: List[ChartDDataPointModel] = Field(alias="chartDData", default_factory=list)

    # Reference levels
    dotcom_erp_level: float = Field(alias="dotcomErpLevel", default=-1.5)
    historical_erp_avg: float = Field(alias="historicalErpAvg", default=3.0)

    # Metadata
    data_freshness: DataFreshnessModel = Field(alias="dataFreshness")
    data_points: Dict[str, int] = Field(alias="dataPoints", default_factory=dict)

    class Config:
        populate_by_name = True


class TltSupportModel(BaseModel):
    """Volume-weighted TLT support levels."""

    primary: Optional[float] = Field(default=None, description="Primary support level (highest volume)")
    secondary: Optional[float] = Field(default=None, description="Secondary support level")
    volume_poc: Optional[float] = Field(alias="volumePoc", default=None, description="Point of Control (highest volume price)")
    strength: Optional[float] = Field(default=None, description="Support strength (0-1)")

    class Config:
        populate_by_name = True


class WealthEffectSummaryResponse(BaseModel):
    """Market intelligence summary response."""

    timestamp: str
    wealth_flip_status: str = Field(alias="wealthFlipStatus")
    liquidity_regime: str = Field(alias="liquidityRegime")
    mean_reversion_proximity: str = Field(alias="meanReversionProximity")
    target_tlt_support: Optional[float] = Field(alias="targetTltSupport", default=None)

    details: Dict[str, Any]
    tlt_support: Optional[TltSupportModel] = Field(alias="tltSupport", default=None)
    warnings: List[str]

    class Config:
        populate_by_name = True


class WealthEffectRefreshResponse(BaseModel):
    """Response for data refresh endpoint."""

    fred_rows: int = Field(alias="fredRows")
    started_at: str = Field(alias="startedAt")
    completed_at: str = Field(alias="completedAt")
    series_refreshed: List[str] = Field(alias="seriesRefreshed")

    class Config:
        populate_by_name = True

