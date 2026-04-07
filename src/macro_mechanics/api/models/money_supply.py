"""Pydantic models for Money Supply API responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class MoneySupplyKPIModel(BaseModel):
    """Money Supply KPIs."""

    timestamp: str
    m2_current: float = Field(alias="m2Current", description="Current M2 in trillions")
    m2_yoy_pct: Optional[float] = Field(alias="m2YoyPct", default=None, description="M2 YoY % change")
    m2_velocity: Optional[float] = Field(alias="m2Velocity", default=None, description="M2 Velocity")
    liquidity_impulse: Optional[float] = Field(
        alias="liquidityImpulse", default=None, description="M2 YoY % - CPI YoY %"
    )
    m2_growth_status: str = Field(alias="m2GrowthStatus", description="expansionary/restrictive/neutral")
    net_liquidity: Optional[float] = Field(alias="netLiquidity", default=None, description="Net liquidity in billions")
    money_multiplier: Optional[float] = Field(alias="moneyMultiplier", default=None, description="Money multiplier")
    fed_funds_rate: Optional[float] = Field(alias="fedFundsRate", default=None, description="Fed funds rate %")

    class Config:
        populate_by_name = True


class ChartDataPointModel(BaseModel):
    """Chart data point."""

    date: str
    values: Dict[str, Optional[float]]  # Allow None values for optional fields like real_gdp_trillions, m2_real_trillions
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        populate_by_name = True


class MoneySupplyAnalysisResponse(BaseModel):
    """Full money supply analysis response."""

    as_of: str = Field(alias="asOf")
    kpis: MoneySupplyKPIModel
    m2_history: List[ChartDataPointModel] = Field(alias="m2History", default_factory=list)
    m2_velocity_history: List[ChartDataPointModel] = Field(alias="m2VelocityHistory", default_factory=list)
    net_liquidity_history: List[ChartDataPointModel] = Field(alias="netLiquidityHistory", default_factory=list)
    money_multiplier_history: List[ChartDataPointModel] = Field(alias="moneyMultiplierHistory", default_factory=list)
    fed_funds_history: List[ChartDataPointModel] = Field(alias="fedFundsHistory", default_factory=list)
    spy_history: List[ChartDataPointModel] = Field(alias="spyHistory", default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        populate_by_name = True


class MoneySupplySummaryResponse(BaseModel):
    """Market intelligence summary response."""

    timestamp: str
    m2_growth_status: str = Field(alias="m2GrowthStatus")
    liquidity_regime: str = Field(alias="liquidityRegime")
    details: Dict[str, Any]
    warnings: List[str]

    class Config:
        populate_by_name = True


class MoneySupplyRefreshResponse(BaseModel):
    """Response for data refresh endpoint."""

    fred_rows: int = Field(alias="fredRows")
    started_at: str = Field(alias="startedAt")
    completed_at: str = Field(alias="completedAt")
    series_refreshed: List[str] = Field(alias="seriesRefreshed")

    class Config:
        populate_by_name = True
