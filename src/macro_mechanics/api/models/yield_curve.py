"""Pydantic models for Yield Curve API responses."""

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class YieldPointModel(BaseModel):
    """Single point on the yield curve."""
    maturity: str = Field(description="Maturity code (e.g., '3M', '2Y', '10Y')")
    maturityMonths: int = Field(description="Maturity in months")
    yieldValue: float = Field(description="Yield percentage")
    
    class Config:
        populate_by_name = True


class YieldCurveSnapshotModel(BaseModel):
    """Yield curve snapshot at a point in time."""
    date: datetime
    points: List[YieldPointModel]
    spread10y2y: Optional[float] = Field(default=None, description="10Y-2Y spread")
    spread10y3m: Optional[float] = Field(default=None, description="10Y-3M spread")
    shape: str = Field(description="Curve shape: NORMAL, FLAT, INVERTED, STEEP")
    
    class Config:
        populate_by_name = True


class SpreadDataModel(BaseModel):
    """Historical spread data point."""
    date: datetime
    spread10y2y: Optional[float] = Field(default=None)
    spread10y3m: Optional[float] = Field(default=None)
    isInverted10y2y: bool = Field(default=False)
    isInverted10y3m: bool = Field(default=False)
    
    class Config:
        populate_by_name = True


class CurveShapeAnalysisModel(BaseModel):
    """Analysis of curve shape and implications."""
    shape: str
    confidence: float = Field(description="0-1 confidence in classification")
    spread10y2y: float
    spread10y3m: float
    spread10y5y: Optional[float] = None
    spread5y2y: Optional[float] = None
    inversionDepth: Optional[float] = None
    inversionDurationDays: Optional[int] = None
    percentileVsHistory: Optional[float] = None
    signal: str = Field(description="Signal label")
    description: str = Field(description="Human-readable description")
    
    class Config:
        populate_by_name = True


class SurfaceDataPointModel(BaseModel):
    """Point for 3D surface/heatmap visualization."""
    date: datetime
    maturityMonths: int
    yieldValue: float
    
    class Config:
        populate_by_name = True


class YieldCurveAnalysisModel(BaseModel):
    """Complete yield curve analysis response."""
    asOf: datetime
    current: YieldCurveSnapshotModel
    oneMonthAgo: Optional[YieldCurveSnapshotModel] = None
    oneYearAgo: Optional[YieldCurveSnapshotModel] = None
    shapeAnalysis: Optional[CurveShapeAnalysisModel] = None
    spreadHistory: List[SpreadDataModel] = Field(default_factory=list)
    surfaceData: List[SurfaceDataPointModel] = Field(default_factory=list)
    recessionProbability: Optional[float] = None
    dataPoints: Dict[str, int] = Field(default_factory=dict)
    
    class Config:
        populate_by_name = True

