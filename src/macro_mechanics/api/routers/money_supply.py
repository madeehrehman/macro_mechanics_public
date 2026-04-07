"""Money Supply Intelligence Module API router.

Endpoints:
- GET /api/money-supply/analysis - Full analysis with chart data
- GET /api/money-supply/summary - JSON alert summary
- POST /api/money-supply/refresh - Refresh FRED data
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

import math

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException

from macro_mechanics.api.dependencies import get_config, require_permission
from macro_mechanics.database.models import User
from macro_mechanics.api.models.money_supply import (
    ChartDataPointModel,
    MoneySupplyAnalysisResponse,
    MoneySupplyKPIModel,
    MoneySupplyRefreshResponse,
    MoneySupplySummaryResponse,
)
from macro_mechanics.context.fred_service import FREDIngestionService
from macro_mechanics.money_supply.analytics import MoneySupplyAnalyzer
from macro_mechanics.money_supply.data_provider import FRED_SERIES

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/money-supply", tags=["money-supply"])

# Cache for analysis results (5-minute TTL)
_analysis_cache: dict = {"result": None, "expires": 0.0}
CACHE_TTL_SECONDS = 300  # 5 minutes


def invalidate_cache():
    """Invalidate the analysis cache (call after refresh)."""
    _analysis_cache["result"] = None
    _analysis_cache["expires"] = 0.0


@router.get("/analysis", response_model=MoneySupplyAnalysisResponse)
async def get_money_supply_analysis(
    current_user: User = Depends(require_permission("money_supply:view")),
    config=Depends(get_config),
):
    """
    Get full money supply analysis with historical data and chart data.

    Returns:
        MoneySupplyAnalysisResponse with current metrics and chart data for:
        - M2 Money Stock
        - M2 Velocity
        - Net Liquidity Tracker
        - Money Multiplier
        - Fed Funds Rate
        - S&P 500
    """
    now = time.time()

    # Check cache
    if _analysis_cache["result"] is not None and now < _analysis_cache["expires"]:
        logger.debug("Returning cached money supply analysis")
        return _analysis_cache["result"]

    def _run_analysis():
        analyzer = MoneySupplyAnalyzer(config.database)
        return analyzer.analyze()

    try:
        analysis = await asyncio.to_thread(_run_analysis)
    except Exception as exc:
        logger.error("Money supply analysis failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Analysis failed: {str(exc)}. "
                   "If you see null values, data may need to be refreshed via POST /api/money-supply/refresh"
        ) from exc

    # Convert to response model
    try:
        response = _convert_analysis_to_response(analysis)
    except Exception as exc:
        logger.error("Failed to convert analysis to response: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Response conversion failed: {str(exc)}"
        ) from exc

    # Cache the result
    _analysis_cache["result"] = response
    _analysis_cache["expires"] = now + CACHE_TTL_SECONDS

    return response


@router.get("/summary", response_model=MoneySupplySummaryResponse)
async def get_money_supply_summary(
    current_user: User = Depends(require_permission("money_supply:view")),
    config=Depends(get_config),
):
    """
    Get market intelligence summary for alerting.

    Returns:
        JSON summary with:
        - m2_growth_status: "expansionary", "restrictive", or "neutral"
        - liquidity_regime: "expansionary" or "restrictive"
        - warnings: List of active warning signals
    """
    def _get_summary():
        analyzer = MoneySupplyAnalyzer(config.database)
        return analyzer.get_summary()

    try:
        summary = await asyncio.to_thread(_get_summary)
    except Exception as exc:
        logger.error("Money supply summary failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Summary failed: {str(exc)}") from exc

    try:
        return MoneySupplySummaryResponse(
        timestamp=summary.timestamp.isoformat(),
        m2GrowthStatus=summary.m2_growth_status,
        liquidityRegime=summary.liquidity_regime,
        details={
            "m2YoyPct": round(summary.m2_yoy_pct, 2) if summary.m2_yoy_pct else None,
            "liquidityImpulse": round(summary.liquidity_impulse, 2) if summary.liquidity_impulse else None,
            "netLiquidity": round(summary.net_liquidity, 2) if summary.net_liquidity else None,
            "moneyMultiplier": round(summary.money_multiplier, 2) if summary.money_multiplier else None,
        },
        warnings=summary.warnings,
        )
    except Exception as exc:
        logger.error("Failed to create summary response: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Response creation failed: {str(exc)}") from exc


@router.post("/refresh", response_model=MoneySupplyRefreshResponse)
async def refresh_money_supply_data(
    current_user: User = Depends(require_permission("money_supply:view")),
    config=Depends(get_config),
):
    """
    Refresh FRED data for money supply analysis.

    Fetches latest data for:
    - M2SL (M2 Money Stock)
    - M2V (M2 Velocity)
    - BOGMBASE (Monetary Base)
    - WALCL (Fed Total Assets)
    - WDTGAL (Treasury General Account)
    - RRPONTSYD (Reverse Repo)
    - FEDFUNDS (Fed Funds Rate)
    - CPIAUCSL (CPI)
    - GDPC1 (Real GDP)
    """
    def _run_refresh():
        started_at = datetime.now(timezone.utc)
        
        # Check if FRED API key is configured
        if not config.fred.api_key:
            raise ValueError(
                "FRED API key is not configured. "
                "Please set FRED_API_KEY environment variable or configure it in settings."
            )

        fred_service = FREDIngestionService(config.fred, config.database)
        series_ids = list(FRED_SERIES.values())
        
        logger.info(f"Starting FRED refresh for {len(series_ids)} money supply series: {series_ids}")

        try:
            # Refresh each money supply series
            # Note: These series must be configured in config.fred.series for FREDIngestionService to find them
            # Use refresh=False with explicit start date to ensure we get full history even if database is empty
            start_date = datetime.now(timezone.utc) - timedelta(days=365 * 10)
            total_rows = fred_service.sync(
                series_ids=series_ids,
                start=start_date,
                refresh=False,  # Use explicit start date instead of refresh mode
                backfill_days_override=365 * 10,  # 10 years for full history
            )
            logger.info(f"FRED refresh completed: {total_rows} rows fetched for money supply series")
            
            # Log which series were actually processed
            if total_rows == 0:
                logger.warning(
                    f"No rows fetched. This may mean:\n"
                    f"1. Series IDs not configured in config.fred.series: {series_ids}\n"
                    f"2. Data already up-to-date\n"
                    f"3. FRED API returned no data"
                )
        except Exception as e:
            logger.error(f"FRED refresh failed: {e}", exc_info=True)
            raise
        finally:
            fred_service.close()

        completed_at = datetime.now(timezone.utc)

        return {
            "fred_rows": total_rows,
            "started_at": started_at.isoformat(),
            "completed_at": completed_at.isoformat(),
            "series_refreshed": series_ids,
        }

    try:
        result = await asyncio.to_thread(_run_refresh)
        # Invalidate cache after refresh
        invalidate_cache()
        return MoneySupplyRefreshResponse(
            fredRows=result["fred_rows"],
            startedAt=result["started_at"],
            completedAt=result["completed_at"],
            seriesRefreshed=result["series_refreshed"],
        )
    except Exception as exc:
        logger.error("Money supply data refresh failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Refresh failed") from exc


def _convert_analysis_to_response(analysis) -> MoneySupplyAnalysisResponse:
    """Convert MoneySupplyAnalysis dataclass to Pydantic response model."""
    # Convert KPIs
    kpis = MoneySupplyKPIModel(
        timestamp=analysis.kpis.timestamp.isoformat(),
        m2Current=analysis.kpis.m2_current,
        m2YoyPct=analysis.kpis.m2_yoy_pct,
        m2Velocity=analysis.kpis.m2_velocity,
        liquidityImpulse=analysis.kpis.liquidity_impulse,
        m2GrowthStatus=analysis.kpis.m2_growth_status,
        netLiquidity=analysis.kpis.net_liquidity,
        moneyMultiplier=analysis.kpis.money_multiplier,
        fedFundsRate=analysis.kpis.fed_funds_rate,
    )

    # Convert chart data
    def convert_chart_data(chart_data):
        result = []
        for p in chart_data:
            try:
                # Ensure values dict doesn't contain NaN or infinite values (convert to None)
                clean_values = {}
                for k, v in p.values.items():
                    if v is not None and isinstance(v, float):
                        if pd.isna(v) or not math.isfinite(v):
                            clean_values[k] = None
                        else:
                            clean_values[k] = v
                    else:
                        clean_values[k] = v
                
                result.append(ChartDataPointModel(
                    date=p.date,
                    values=clean_values,
                    metadata=p.metadata or {},
                ))
            except Exception as e:
                logger.warning(f"Failed to convert chart data point {p.date}: {e}")
                continue
        return result

    return MoneySupplyAnalysisResponse(
        asOf=analysis.as_of.isoformat(),
        kpis=kpis,
        m2History=convert_chart_data(analysis.m2_history),
        m2VelocityHistory=convert_chart_data(analysis.m2_velocity_history),
        netLiquidityHistory=convert_chart_data(analysis.net_liquidity_history),
        moneyMultiplierHistory=convert_chart_data(analysis.money_multiplier_history),
        fedFundsHistory=convert_chart_data(analysis.fed_funds_history),
        spyHistory=convert_chart_data(analysis.spy_history),
        metadata=analysis.metadata,
    )
