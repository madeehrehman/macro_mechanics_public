"""Wealth Effect Intelligence Module API router.

Endpoints:
- GET /api/wealth-effect/analysis - Full analysis with chart data
- GET /api/wealth-effect/summary - JSON alert summary
- POST /api/wealth-effect/refresh - Refresh FRED data
"""

from __future__ import annotations

import asyncio
import time

from loguru import logger
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException

from macro_mechanics.api.dependencies import get_config
from macro_mechanics.api.models.wealth_effect import (
    ChartADataPointModel,
    ChartBDataPointModel,
    ChartCDataPointModel,
    ChartDDataPointModel,
    DataFreshnessModel,
    EquityRiskPremiumModel,
    HouseholdBalanceSheetModel,
    MoveTltDivergenceModel,
    TltSupportModel,
    WealthCompositionModel,
    WealthEffectAnalysisResponse,
    WealthEffectRefreshResponse,
    WealthEffectSummaryResponse,
)
from macro_mechanics.context.fred_service import FREDIngestionService
from macro_mechanics.wealth_effect.analytics import WealthEffectAnalyzer
from macro_mechanics.wealth_effect.data_provider import FRED_SERIES, FRED_REGIME_SERIES

router = APIRouter(prefix="/wealth-effect", tags=["wealth-effect"])

# Cache for analysis results (2-hour TTL - data only changes daily)
_analysis_cache: dict = {"result": None, "expires": 0.0}
CACHE_TTL_SECONDS = 7200  # 2 hours (quarterly FRED data changes infrequently)


def invalidate_cache():
    """Invalidate the analysis cache (call after refresh)."""
    _analysis_cache["result"] = None
    _analysis_cache["expires"] = 0.0


@router.get("/analysis", response_model=WealthEffectAnalysisResponse)
async def get_wealth_effect_analysis(config=Depends(get_config)):
    """
    Get full wealth effect analysis with historical data and chart data.

    Returns:
        WealthEffectAnalysisResponse with current metrics and chart data for:
        - Chart A: Wealth composition (stacked area)
        - Chart B: Yield vs ERP overlay
        - Chart C: MOVE vs TLT scatter
    """
    now = time.time()

    # Check cache FIRST - return immediately if cached
    if _analysis_cache["result"] is not None and now < _analysis_cache["expires"]:
        logger.info("✅ Returning CACHED wealth effect analysis (instant)")
        return _analysis_cache["result"]
    
    logger.info("📊 Computing fresh wealth effect analysis (first request or cache expired)...")

    def _run_analysis():
        analyzer = WealthEffectAnalyzer(config.database)
        return analyzer.analyze()

    try:
        analysis = await asyncio.to_thread(_run_analysis)
    except Exception as exc:
        logger.error("Wealth effect analysis failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Analysis failed") from exc

    # Convert to response model
    response = _convert_analysis_to_response(analysis)

    # Cache the result
    _analysis_cache["result"] = response
    _analysis_cache["expires"] = now + CACHE_TTL_SECONDS

    return response


@router.get("/summary", response_model=WealthEffectSummaryResponse)
async def get_wealth_effect_summary(config=Depends(get_config)):
    """
    Get market intelligence summary for alerting.

    Returns:
        JSON summary with:
        - wealth_flip_status: "Active" or "Inactive"
        - liquidity_regime: "Fragile" or "Stable"
        - mean_reversion_proximity: "High", "Medium", or "Low"
        - target_tlt_support: Calculated support level
        - warnings: List of active warning signals
    """
    def _get_summary():
        analyzer = WealthEffectAnalyzer(config.database)
        return analyzer.get_summary()

    try:
        summary = await asyncio.to_thread(_get_summary)
    except Exception as exc:
        logger.error("Wealth effect summary failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Summary failed") from exc

    return WealthEffectSummaryResponse(
        timestamp=summary.timestamp.isoformat(),
        wealthFlipStatus=summary.wealth_flip_status,
        liquidityRegime=summary.liquidity_regime,
        meanReversionProximity=summary.mean_reversion_proximity,
        targetTltSupport=summary.target_tlt_support,
        details={
            "wealthRatio": round(summary.wealth_ratio, 3),
            "erpPct": round(summary.erp_pct, 2),
            "moveTltCorrelation": round(summary.move_tlt_correlation, 3),
            "tlt52wLow": summary.tlt_52w_low,
            "currentTlt": summary.current_tlt,
        },
        tltSupport=TltSupportModel(
            primary=summary.target_tlt_support,
            secondary=summary.secondary_support,
            volumePoc=summary.volume_poc,
            strength=summary.support_strength,
        ),
        warnings=summary.warnings,
    )


@router.post("/refresh", response_model=WealthEffectRefreshResponse)
async def refresh_wealth_effect_data(config=Depends(get_config)):
    """
    Refresh FRED data for wealth effect analysis and regime classification.

    Fetches data for wealth effect:
    - Household Corporate Equities (BOGZ1FL193064005Q)
    - Household Real Estate (BOGZ1FL155035013Q)
    - Household Net Worth (TNWBSHNO)
    - 10Y Treasury Rate (GS10)
    - High Yield Index (BAMLHYH0A0HYM2TRIV)
    
    And for regime classification:
    - Fed Funds Rate (DFF)
    - 2Y/6M/3M/10Y Treasury Yields
    - CPI All Urban Consumers (CPIAUCSL)
    - Core CPI (CPILFESL)
    """
    def _run_refresh():
        started_at = datetime.now(timezone.utc)

        fred_service = FREDIngestionService(config.fred, config.database)
        
        # Combine wealth effect series and regime classification series
        wealth_series_ids = list(FRED_SERIES.values())
        regime_series_ids = list(FRED_REGIME_SERIES.values())
        all_series_ids = wealth_series_ids + regime_series_ids

        try:
            # First, do a full backfill for any missing historical data
            # This ensures we have CPI data back to 2018 for YoY calculations
            backfill_rows = fred_service.sync(
                series_ids=all_series_ids,
                refresh=False,  # Full backfill, not incremental
                backfill_days_override=365 * 7,  # 7 years for regime data
            )
            
            # Then do an incremental refresh to get latest values
            refresh_rows = fred_service.sync(
                series_ids=all_series_ids,
                refresh=True,  # Incremental from last timestamp
            )
            
            total_rows = backfill_rows + refresh_rows
        finally:
            fred_service.close()

        completed_at = datetime.now(timezone.utc)

        return {
            "fred_rows": total_rows,
            "started_at": started_at.isoformat(),
            "completed_at": completed_at.isoformat(),
            "series_refreshed": all_series_ids,
        }

    try:
        result = await asyncio.to_thread(_run_refresh)
        # Invalidate cache after refresh
        invalidate_cache()
        return WealthEffectRefreshResponse(
            fredRows=result["fred_rows"],
            startedAt=result["started_at"],
            completedAt=result["completed_at"],
            seriesRefreshed=result["series_refreshed"],
        )
    except Exception as exc:
        logger.error("Wealth effect data refresh failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Refresh failed") from exc


def _convert_analysis_to_response(analysis) -> WealthEffectAnalysisResponse:
    """Convert WealthEffectAnalysis dataclass to Pydantic response model."""
    # Convert current wealth
    current_wealth = None
    if analysis.current_wealth:
        w = analysis.current_wealth
        current_wealth = WealthCompositionModel(
            timestamp=w.timestamp.isoformat(),
            equityValueT=w.equity_value,
            realEstateValueT=w.real_estate_value,
            netWorthT=w.net_worth,
            wealthRatio=w.wealth_ratio,
            equityPct=w.equity_pct_of_assets,
            realEstatePct=w.real_estate_pct_of_assets,
            warningLevel=w.warning_level,
        )

    # Convert current ERP
    current_erp = None
    if analysis.current_erp:
        e = analysis.current_erp
        current_erp = EquityRiskPremiumModel(
            timestamp=e.timestamp.isoformat(),
            forwardPE=e.forward_pe,
            tenYearYield=e.ten_year_yield,
            earningsYield=e.earnings_yield,
            erp=e.erp,
            adjustedErp=e.adjusted_erp,
            yieldRegime=e.yield_regime,
            capeZone=e.cape_zone,
            erpStatus=e.erp_status,
            rawErpStatus=e.raw_erp_status,
        )

    # Convert current divergence
    current_divergence = None
    if analysis.current_divergence:
        d = analysis.current_divergence
        current_divergence = MoveTltDivergenceModel(
            timestamp=d.timestamp.isoformat(),
            moveIndex=d.move_index,
            tltPrice=d.tlt_price,
            tltDailyReturn=d.tlt_daily_return,
            correlation20d=d.correlation_20d,
            tlt52wLow=d.tlt_52w_low,
            tlt52wHigh=d.tlt_52w_high,
            divergenceSignal=d.divergence_signal,
            yieldBand=d.yield_band,
            spyReturn=d.spy_return,
        )

    # Convert chart A data
    chart_a_data = [
        ChartADataPointModel(
            date=p.date,
            equityPct=p.values.get("equity_pct", 0),
            realEstatePct=p.values.get("real_estate_pct", 0),
            wealthRatio=p.values.get("wealth_ratio", 0),
            warningLevel=p.metadata.get("warning_level", "normal"),
        )
        for p in analysis.chart_a_data
    ]

    # Convert chart B data (with CAPE-based valuation)
    chart_b_data = [
        ChartBDataPointModel(
            date=p.date,
            tenYearYield=p.values.get("ten_year_yield", 0),
            twoYearYield=p.values.get("two_year_yield"),
            threeMonthYield=p.values.get("three_month_yield"),
            sixMonthYield=p.values.get("six_month_yield"),
            thirtyYearYield=p.values.get("thirty_year_yield"),
            cape=p.values.get("cape", p.metadata.get("forward_pe", 20)),
            erp=p.values.get("erp", 0),
            adjustedErp=p.values.get("adjusted_erp", 0),
            earningsYield=p.values.get("earnings_yield", 0),
            yieldRegime=p.metadata.get("yield_regime", "normal"),
            capeZone=p.metadata.get("cape_zone", "fair"),
            erpStatus=p.metadata.get("erp_status", "fair"),
            rawErpStatus=p.metadata.get("raw_erp_status", "fair_value"),
        )
        for p in analysis.chart_b_data
    ]

    # Convert chart C data (with level-based regime classification)
    chart_c_data = [
        ChartCDataPointModel(
            date=p.date,
            moveIndex=p.move_index,
            tltReturn=p.tlt_return,
            tenYearYield=p.ten_year_yield,
            yieldBand=p.yield_band,
            spyReturn=p.spy_return,
            spyClose=p.spy_close,
            correlation20d=p.correlation_20d,
            tltPrice=p.tlt_price,
            vix=p.vix,
            # Level-based regime classification
            regime=p.regime,
            fedFunds=p.fed_funds,
            yield2y=p.yield_2y,
            cpiYoy=p.cpi_yoy,
            spread2y10y=p.spread_2y_10y,
            spread3m10y=p.spread_3m_10y,
        )
        for p in analysis.chart_c_data
    ]

    # Convert current balance sheet (NEW: Z.1 B.103)
    current_balance_sheet = None
    if analysis.current_balance_sheet:
        bs = analysis.current_balance_sheet
        current_balance_sheet = HouseholdBalanceSheetModel(
            timestamp=bs.timestamp.isoformat(),
            totalAssets=round(bs.total_assets, 2),
            equities=round(bs.equities, 2),
            realEstate=round(bs.real_estate, 2),
            pensions=round(bs.pensions, 2),
            deposits=round(bs.deposits, 2),
            totalLiabilities=round(bs.total_liabilities, 2),
            mortgages=round(bs.mortgages, 2),
            consumerCredit=round(bs.consumer_credit, 2),
            netWorth=round(bs.net_worth, 2),
            equityAllocationPct=round(bs.equity_allocation_pct, 1),
            realEstateAllocationPct=round(bs.real_estate_allocation_pct, 1),
            pensionAllocationPct=round(bs.pension_allocation_pct, 1),
            depositAllocationPct=round(bs.deposit_allocation_pct, 1),
            leverageRatio=round(bs.leverage_ratio * 100, 1),
            mortgageLtv=round(bs.mortgage_ltv * 100, 1),
            creditToDeposits=round(bs.credit_to_deposits * 100, 1),
            liquidRatio=round(bs.liquid_ratio * 100, 1),
            leverageStatus=bs.leverage_status,
            liquidityStatus=bs.liquidity_status,
        )

    # Convert chart D data (balance sheet)
    chart_d_data = [
        ChartDDataPointModel(
            date=p.date,
            totalAssets=p.values.get("total_assets", 0),
            equities=p.values.get("equities", 0),
            realEstate=p.values.get("real_estate", 0),
            pensions=p.values.get("pensions", 0),
            deposits=p.values.get("deposits", 0),
            totalLiabilities=p.values.get("total_liabilities", 0),
            mortgages=p.values.get("mortgages", 0),
            consumerCredit=p.values.get("consumer_credit", 0),
            netWorth=p.values.get("net_worth", 0),
            equityAllocationPct=p.values.get("equity_allocation_pct", 0),
            realEstateAllocationPct=p.values.get("real_estate_allocation_pct", 0),
            pensionAllocationPct=p.values.get("pension_allocation_pct", 0),
            depositAllocationPct=p.values.get("deposit_allocation_pct", 0),
            leverageRatio=p.values.get("leverage_ratio", 0),
            mortgageLtv=p.values.get("mortgage_ltv", 0),
            creditToDeposits=p.values.get("credit_to_deposits", 0),
            liquidRatio=p.values.get("liquid_ratio", 0),
            leverageStatus=p.metadata.get("leverage_status", "moderate"),
            liquidityStatus=p.metadata.get("liquidity_status", "adequate"),
        )
        for p in analysis.chart_d_data
    ]

    # Convert data freshness
    freshness = analysis.metadata.get("data_freshness", {})
    data_freshness = DataFreshnessModel(
        equities=freshness.get("equities").isoformat() if freshness.get("equities") else None,
        realEstate=freshness.get("real_estate").isoformat() if freshness.get("real_estate") else None,
        netWorth=freshness.get("net_worth").isoformat() if freshness.get("net_worth") else None,
        tenYearYield=freshness.get("ten_year_yield").isoformat() if freshness.get("ten_year_yield") else None,
        hyIndex=freshness.get("hy_index").isoformat() if freshness.get("hy_index") else None,
        # NEW: Balance sheet series freshness
        totalAssets=freshness.get("total_assets").isoformat() if freshness.get("total_assets") else None,
        totalLiabilities=freshness.get("total_liabilities").isoformat() if freshness.get("total_liabilities") else None,
        pensions=freshness.get("pensions").isoformat() if freshness.get("pensions") else None,
        deposits=freshness.get("deposits").isoformat() if freshness.get("deposits") else None,
        consumerCredit=freshness.get("consumer_credit").isoformat() if freshness.get("consumer_credit") else None,
        mortgages=freshness.get("mortgages").isoformat() if freshness.get("mortgages") else None,
    )

    return WealthEffectAnalysisResponse(
        asOf=analysis.as_of.isoformat(),
        currentWealth=current_wealth,
        currentErp=current_erp,
        currentDivergence=current_divergence,
        currentBalanceSheet=current_balance_sheet,
        chartAData=chart_a_data,
        chartBData=chart_b_data,
        chartCData=chart_c_data,
        chartDData=chart_d_data,
        dotcomErpLevel=analysis.dotcom_erp_level,
        historicalErpAvg=analysis.historical_erp_avg,
        dataFreshness=data_freshness,
        dataPoints={
            "wealth": analysis.metadata.get("wealth_data_points", 0),
            "erp": analysis.metadata.get("erp_data_points", 0),
            "divergence": analysis.metadata.get("divergence_data_points", 0),
            "balanceSheet": analysis.metadata.get("balance_sheet_data_points", 0),
        },
    )

