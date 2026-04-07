"""API router for Yield Curve endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..dependencies import get_marketdata_db_session, require_permission
from macro_mechanics.database.models import User
from ..models.yield_curve import (
    CurveShapeAnalysisModel,
    SpreadDataModel,
    SurfaceDataPointModel,
    YieldCurveAnalysisModel,
    YieldCurveSnapshotModel,
    YieldPointModel,
)
from ...yield_curve import YieldCurveDataProvider

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/yield-curve", tags=["yield-curve"])


def _convert_snapshot(snapshot) -> Optional[YieldCurveSnapshotModel]:
    """Convert domain snapshot to API model."""
    if not snapshot:
        return None
        
    return YieldCurveSnapshotModel(
        date=snapshot.date,
        points=[
            YieldPointModel(
                maturity=p.maturity,
                maturityMonths=p.maturity_months,
                yieldValue=p.yield_value,
            )
            for p in snapshot.points
        ],
        spread10y2y=snapshot.spread_10y_2y,
        spread10y3m=snapshot.spread_10y_3m,
        shape=snapshot.shape.value,
    )


def _convert_shape_analysis(analysis) -> Optional[CurveShapeAnalysisModel]:
    """Convert domain shape analysis to API model."""
    if not analysis:
        return None
        
    return CurveShapeAnalysisModel(
        shape=analysis.shape.value,
        confidence=analysis.confidence,
        spread10y2y=analysis.spread_10y_2y,
        spread10y3m=analysis.spread_10y_3m,
        spread10y5y=analysis.spread_10y_5y,
        spread5y2y=analysis.spread_5y_2y,
        inversionDepth=analysis.inversion_depth,
        inversionDurationDays=analysis.inversion_duration_days,
        percentileVsHistory=analysis.percentile_vs_history,
        signal=analysis.signal,
        description=analysis.description,
    )


@router.get("/analysis", response_model=YieldCurveAnalysisModel)
async def get_yield_curve_analysis(
    current_user: User = Depends(require_permission("yield_curve:view")),
    spread_history_days: int = Query(default=365 * 5, description="Days of spread history"),
    surface_days: int = Query(default=365 * 5, description="Days of surface data"),
    db: Session = Depends(get_marketdata_db_session),
):
    """
    Get complete yield curve analysis including:
    - Current yield curve snapshot with historical overlays (1 month, 1 year ago)
    - Curve shape analysis and recession signals
    - Historical spread data for 10Y-2Y and 10Y-3M
    - Surface data for 3D/heatmap visualization
    """
    provider = YieldCurveDataProvider(db)
    analysis = provider.get_full_analysis(
        spread_history_days=spread_history_days,
        surface_days=surface_days,
    )
    
    return YieldCurveAnalysisModel(
        asOf=analysis.as_of,
        current=_convert_snapshot(analysis.current),
        oneMonthAgo=_convert_snapshot(analysis.one_month_ago),
        oneYearAgo=_convert_snapshot(analysis.one_year_ago),
        shapeAnalysis=_convert_shape_analysis(analysis.shape_analysis),
        spreadHistory=[
            SpreadDataModel(
                date=s.date,
                spread10y2y=s.spread_10y_2y,
                spread10y3m=s.spread_10y_3m,
                isInverted10y2y=s.is_inverted_10y_2y,
                isInverted10y3m=s.is_inverted_10y_3m,
            )
            for s in analysis.spread_history
        ],
        surfaceData=[
            SurfaceDataPointModel(
                date=s.date,
                maturityMonths=s.maturity_months,
                yieldValue=s.yield_value,
            )
            for s in analysis.surface_data
        ],
        recessionProbability=analysis.recession_probability,
        dataPoints=analysis.data_points,
    )


@router.get("/snapshot", response_model=YieldCurveSnapshotModel)
async def get_yield_curve_snapshot(
    current_user: User = Depends(require_permission("yield_curve:view")),
    date: Optional[str] = Query(default=None, description="Date in YYYY-MM-DD format"),
    db: Session = Depends(get_marketdata_db_session),
):
    """Get yield curve snapshot for a specific date or current."""
    from datetime import datetime
    
    provider = YieldCurveDataProvider(db)
    
    target_date = None
    if date:
        target_date = datetime.strptime(date, "%Y-%m-%d")
        
    snapshot = provider.get_yield_curve_snapshot(target_date)
    
    if not snapshot:
        return YieldCurveSnapshotModel(
            date=target_date or datetime.now(),
            points=[],
            shape="NORMAL",
        )
        
    return _convert_snapshot(snapshot)


@router.get("/spreads", response_model=list[SpreadDataModel])
async def get_spread_history(
    current_user: User = Depends(require_permission("yield_curve:view")),
    days: int = Query(default=365 * 5, description="Days of history"),
    db: Session = Depends(get_marketdata_db_session),
):
    """Get historical spread data for recession monitoring charts."""
    provider = YieldCurveDataProvider(db)
    spreads = provider.get_spread_history(days)
    
    return [
        SpreadDataModel(
            date=s.date,
            spread10y2y=s.spread_10y_2y,
            spread10y3m=s.spread_10y_3m,
            isInverted10y2y=s.is_inverted_10y_2y,
            isInverted10y3m=s.is_inverted_10y_3m,
        )
        for s in spreads
    ]


@router.get("/surface", response_model=list[SurfaceDataPointModel])
async def get_surface_data(
    current_user: User = Depends(require_permission("yield_curve:view")),
    days: int = Query(default=365 * 2, description="Days of history"),
    frequency: str = Query(default="daily", description="Sample frequency: daily, weekly, monthly"),
    db: Session = Depends(get_marketdata_db_session),
):
    """Get surface data for 3D/heatmap visualization."""
    provider = YieldCurveDataProvider(db)
    surface = provider.get_surface_data(days, frequency)
    
    return [
        SurfaceDataPointModel(
            date=s.date,
            maturityMonths=s.maturity_months,
            yieldValue=s.yield_value,
        )
        for s in surface
    ]

