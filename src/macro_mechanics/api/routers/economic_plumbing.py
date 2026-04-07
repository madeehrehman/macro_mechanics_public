"""Economic Plumbing Command Center API router.

Endpoints:
- GET /api/economic-plumbing/analysis - Full analysis with all four modules
- POST /api/economic-plumbing/refresh - Refresh FRED data
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException

from macro_mechanics.api.dependencies import get_config
from macro_mechanics.api.models.economic_plumbing import (
    AssetIntegrityChartPointModel,
    AssetIntegrityMetricsModel,
    EconomicPlumbingAnalysisResponse,
    EconomicPlumbingRefreshResponse,
    InflationChartPointModel,
    InflationMetricsModel,
    LaborTightnessChartPointModel,
    LaborTightnessMetricsModel,
    LiquidityChartPointModel,
    LiquidityMetricsModel,
    ProductivityChartPointModel,
    ProductivityMetricsModel,
    ShockResistanceScoreModel,
    SolvencyChartPointModel,
    SolvencyMetricsModel,
)
from macro_mechanics.context.fred_service import FREDIngestionService
from macro_mechanics.economic_plumbing.analyzer import EconomicPlumbingAnalyzer
from macro_mechanics.economic_plumbing.data_provider import FRED_PLUMBING_SERIES

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/economic-plumbing", tags=["economic-plumbing"])

# Cache for analysis results (5-minute TTL)
_analysis_cache: dict = {"result": None, "expires": 0.0}
CACHE_TTL_SECONDS = 300  # 5 minutes


def invalidate_cache():
    """Invalidate the analysis cache (call after refresh)."""
    _analysis_cache["result"] = None
    _analysis_cache["expires"] = 0.0


@router.get("/analysis", response_model=EconomicPlumbingAnalysisResponse)
async def get_economic_plumbing_analysis(config=Depends(get_config)):
    """
    Get full economic plumbing analysis with all four modules.

    Returns:
        EconomicPlumbingAnalysisResponse with:
        - Solvency (The Cushion): Household equity ratio, corporate dry powder
        - Liquidity (The Pipes): Treasury depth, Fed facilities
        - Asset Integrity (The Foundation): Tobin's Q, infrastructure
        - Productivity (The Engine): Labor participation, output gap
        - Shock Resistance Score: Composite metric
    """
    now = time.time()

    # Check cache
    if _analysis_cache["result"] is not None and now < _analysis_cache["expires"]:
        logger.debug("Returning cached economic plumbing analysis")
        return _analysis_cache["result"]

    def _run_analysis():
        analyzer = EconomicPlumbingAnalyzer(config.database)
        return analyzer.analyze()

    try:
        analysis = await asyncio.to_thread(_run_analysis)
    except Exception as exc:
        logger.error("Economic plumbing analysis failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Analysis failed") from exc

    # Convert to response model
    response = _convert_analysis_to_response(analysis)

    # Cache the result
    _analysis_cache["result"] = response
    _analysis_cache["expires"] = now + CACHE_TTL_SECONDS

    return response


@router.post("/refresh", response_model=EconomicPlumbingRefreshResponse)
async def refresh_economic_plumbing_data(config=Depends(get_config)):
    """
    Refresh all economic plumbing data:
    - FRED data (Solvency, Productivity, Asset Integrity)
    - Treasury market liquidity snapshot (persisted to DB)

    Fetches data for:
    - Solvency: Household net worth, debt
    - Productivity: Labor participation, GDP, potential GDP
    - Asset Integrity: Wilshire 5000, nonfinancial corporate equity
    - Liquidity: MOVE index, VIX, Treasury ETF volumes (live snapshot)
    """
    from macro_mechanics.economic_plumbing.liquidity_provider import LiquidityDataProvider
    
    def _run_refresh():
        started_at = datetime.now(timezone.utc)

        fred_service = FREDIngestionService(config.fred, config.database)
        
        # Get all economic plumbing series IDs
        all_series_ids = list(FRED_PLUMBING_SERIES.values())
        
        # Refresh each series individually to avoid one failure stopping all
        total_rows = 0
        successful_series = []
        failed_series = []
        
        try:
            for series_id in all_series_ids:
                try:
                    # Full backfill for historical data
                    backfill_rows = fred_service.sync(
                        series_ids=[series_id],
                        refresh=False,
                        backfill_days_override=365 * 10,  # 10 years for full historical context
                    )
                    
                    # Incremental refresh for latest values
                    refresh_rows = fred_service.sync(
                        series_ids=[series_id],
                        refresh=True,
                    )
                    
                    total_rows += backfill_rows + refresh_rows
                    successful_series.append(series_id)
                    logger.info(f"Successfully refreshed {series_id}: {backfill_rows + refresh_rows} rows")
                except Exception as e:
                    logger.warning(f"Failed to refresh {series_id}: {e}")
                    failed_series.append(series_id)
        finally:
            fred_service.close()

        # Also capture live Treasury liquidity snapshot
        liquidity_persisted = False
        liquidity_status = None
        try:
            liquidity_provider = LiquidityDataProvider(db_settings=config.database)
            liquidity_summary = liquidity_provider.get_liquidity_summary(persist=True)
            liquidity_persisted = liquidity_summary.get("persisted", False)
            liquidity_status = liquidity_summary.get("liquidity_status")
            logger.info(f"Captured liquidity snapshot: status={liquidity_status}, persisted={liquidity_persisted}")
        except Exception as e:
            logger.warning(f"Failed to capture liquidity snapshot: {e}")

        completed_at = datetime.now(timezone.utc)
        
        if failed_series:
            logger.warning(f"Failed series: {failed_series}")

        return {
            "fred_rows": total_rows,
            "started_at": started_at.isoformat(),
            "completed_at": completed_at.isoformat(),
            "series_refreshed": successful_series,
            "liquidity_snapshot_persisted": liquidity_persisted,
            "liquidity_status": liquidity_status,
        }

    try:
        result = await asyncio.to_thread(_run_refresh)
        # Invalidate cache after refresh
        invalidate_cache()
        return EconomicPlumbingRefreshResponse(
            fredRows=result["fred_rows"],
            startedAt=result["started_at"],
            completedAt=result["completed_at"],
            seriesRefreshed=result["series_refreshed"],
            liquiditySnapshotPersisted=result["liquidity_snapshot_persisted"],
            liquidityStatus=result["liquidity_status"],
        )
    except Exception as exc:
        logger.error("Economic plumbing data refresh failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Refresh failed") from exc


def _convert_analysis_to_response(analysis) -> EconomicPlumbingAnalysisResponse:
    """Convert EconomicPlumbingAnalysis dataclass to Pydantic response model."""
    
    # Convert solvency
    solvency = None
    if analysis.solvency:
        s = analysis.solvency
        solvency = SolvencyMetricsModel(
            timestamp=s.timestamp.isoformat(),
            householdNetWorth=round(s.household_net_worth, 2),
            householdDebt=round(s.household_debt, 2),
            householdEquityRatio=round(s.household_equity_ratio, 2),
            corporateCash=round(s.corporate_cash, 2) if s.corporate_cash else None,
            fedFunds=round(s.fed_funds, 2) if s.fed_funds is not None else None,
            solvencyStatus=s.solvency_status,
            distanceFromDanger=round(s.distance_from_danger, 2),
        )

    # Convert liquidity
    liquidity = None
    if analysis.liquidity:
        l = analysis.liquidity
        liquidity = LiquidityMetricsModel(
            timestamp=l.timestamp.isoformat(),
            netLiquidity=round(l.net_liquidity, 2) if l.net_liquidity else None,
            fedBalanceSheet=round(l.fed_balance_sheet, 2) if l.fed_balance_sheet else None,
            tgaBalance=round(l.tga_balance, 3) if l.tga_balance else None,
            reverseRepo=round(l.reverse_repo, 2) if l.reverse_repo else None,
            m2=round(l.m2, 2) if l.m2 else None,
            m2YoyPct=round(l.m2_yoy_pct, 1) if l.m2_yoy_pct else None,
            m2Velocity=round(l.m2_velocity, 2) if l.m2_velocity else None,
            treasuryBidAskSpread=l.treasury_bid_ask_spread,
            treasuryDepthIndex=l.treasury_depth_index,
            liquidityStatus=l.liquidity_status,
            pipesStatus=l.pipes_status,
            liquidityRegime=l.liquidity_regime if hasattr(l, 'liquidity_regime') else None,
        )

    # Convert asset integrity
    asset_integrity = None
    if analysis.asset_integrity:
        a = analysis.asset_integrity
        # Get historical average from metadata (calculated from actual data)
        historical_avg_q = analysis.metadata.get("historical_avg_tobins_q", 0.85)
        asset_integrity = AssetIntegrityMetricsModel(
            timestamp=a.timestamp.isoformat(),
            marketValueEquities=round(a.market_value_equities, 2),
            replacementCost=round(a.replacement_cost, 2),
            tobinsQ=round(a.tobins_q, 2),
            speculationPremiumPct=round(a.speculation_premium_pct, 1),
            paperWealthPremium=round(a.paper_wealth_premium, 1),
            vsHistoricalAvgPct=round(a.vs_historical_avg_pct(historical_avg_q), 0),
            fairValueGapPct=round(a.fair_value_gap_pct, 0),
            bubbleStatus=a.bubble_status,
            asceInfrastructureGrade=a.asce_infrastructure_grade,
            infrastructureGap=a.infrastructure_gap,
        )

    # Convert productivity
    productivity = None
    if analysis.productivity:
        p = analysis.productivity
        productivity = ProductivityMetricsModel(
            timestamp=p.timestamp.isoformat(),
            primeAgeParticipation=round(p.prime_age_participation, 1),
            overallParticipation=round(p.overall_participation, 1),
            unemploymentRate=round(p.unemployment_rate, 1),
            realGdp=round(p.real_gdp, 2),
            potentialGdp=round(p.potential_gdp, 2),
            outputGapPct=round(p.output_gap_pct, 2),
            engineStatus=p.engine_status,
            temperatureStatus=p.temperature_status,
        )

    # Convert inflation (Tier 1 Modern Phillips Curve)
    inflation = None
    if analysis.inflation:
        inf = analysis.inflation
        inflation = InflationMetricsModel(
            timestamp=inf.timestamp.isoformat(),
            cpi_headline_yoy_pct=round(inf.cpi_headline_yoy_pct, 1) if inf.cpi_headline_yoy_pct is not None else None,
            cpi_core_yoy_pct=round(inf.cpi_core_yoy_pct, 1) if inf.cpi_core_yoy_pct is not None else None,
            inflation_expectations_10y=round(inf.inflation_expectations_10y, 2) if inf.inflation_expectations_10y is not None else None,
            inflation_expectations_mich=round(inf.inflation_expectations_mich, 2) if inf.inflation_expectations_mich is not None else None,
            inflation_expectations_5y=round(inf.inflation_expectations_5y, 2) if inf.inflation_expectations_5y is not None else None,
        )

    # Convert labor tightness
    labor_tightness = None
    if analysis.labor_tightness:
        lt = analysis.labor_tightness
        labor_tightness = LaborTightnessMetricsModel(
            timestamp=lt.timestamp.isoformat(),
            job_openings=round(lt.job_openings, 0),
            unemployed=round(lt.unemployed, 0),
            vacancy_unemployment_ratio=round(lt.vacancy_unemployment_ratio, 2),
            unemployment_rate=round(lt.unemployment_rate, 1) if lt.unemployment_rate is not None else None,
            prime_age_lfpr=round(lt.prime_age_lfpr, 1) if lt.prime_age_lfpr is not None else None,
        )

    # Convert shock resistance score
    shock_resistance = None
    if analysis.shock_resistance:
        sr = analysis.shock_resistance
        shock_resistance = ShockResistanceScoreModel(
            timestamp=sr.timestamp.isoformat(),
            householdScore=sr.household_score,
            corporateScore=sr.corporate_score,
            overallScore=sr.overall_score,
            percentileVsHistory=sr.percentile_vs_history,
            rating=sr.rating,
        )

    # Convert chart data
    analyzer = EconomicPlumbingAnalyzer(None)  # Just for chart conversion methods
    
    solvency_history = []
    if analysis.solvency_history:
        solvency_history = [
            SolvencyChartPointModel(
                date=m.timestamp.strftime("%Y-%m-%d"),
                householdEquityRatio=round(m.household_equity_ratio, 2),
                householdNetWorth=round(m.household_net_worth, 2),
                householdDebt=round(m.household_debt, 2),
                corporateCash=round(m.corporate_cash, 2) if m.corporate_cash else None,
                fedFunds=round(m.fed_funds, 2) if m.fed_funds is not None else None,
                solvencyStatus=m.solvency_status,
            )
            for m in analysis.solvency_history
        ]

    productivity_history = []
    if analysis.productivity_history:
        productivity_history = [
            ProductivityChartPointModel(
                date=m.timestamp.strftime("%Y-%m-%d"),
                primeAgeParticipation=round(m.prime_age_participation, 1),
                outputGapPct=round(m.output_gap_pct, 2),
                realGdp=round(m.real_gdp, 2),
                potentialGdp=round(m.potential_gdp, 2),
                engineStatus=m.engine_status,
            )
            for m in analysis.productivity_history
        ]

    asset_integrity_history = []
    if analysis.asset_integrity_history:
        asset_integrity_history = [
            AssetIntegrityChartPointModel(
                date=m.timestamp.strftime("%Y-%m-%d"),
                tobinsQ=round(m.tobins_q, 2),
                marketValue=round(m.market_value_equities, 2),
                replacementCost=round(m.replacement_cost, 2),
                bubbleStatus=m.bubble_status,
            )
            for m in analysis.asset_integrity_history
        ]

    liquidity_history = []
    if analysis.liquidity_history:
        liquidity_history = [
            LiquidityChartPointModel(
                date=m.date,
                netLiquidity=round(m.net_liquidity, 2),
                fedBalanceSheet=round(m.fed_balance_sheet, 2),
                tga=round(m.tga, 3),
                reverseRepo=round(m.reverse_repo, 2),
                m2=round(m.m2, 2) if m.m2 else None,
                m2YoyPct=round(m.m2_yoy_pct, 1) if m.m2_yoy_pct else None,
                m2Velocity=round(m.m2_velocity, 2) if m.m2_velocity else None,
            )
            for m in analysis.liquidity_history
        ]

    inflation_history = []
    if analysis.inflation_history:
        inflation_history = [
            InflationChartPointModel(
                date=m.date,
                cpi_headline_yoy_pct=m.cpi_headline_yoy_pct,
                cpi_core_yoy_pct=m.cpi_core_yoy_pct,
                inflation_expectations_10y=m.inflation_expectations_10y,
                inflation_expectations_mich=m.inflation_expectations_mich,
                inflation_expectations_5y=m.inflation_expectations_5y,
            )
            for m in analysis.inflation_history
        ]

    labor_tightness_history = []
    if analysis.labor_tightness_history:
        labor_tightness_history = [
            LaborTightnessChartPointModel(
                date=m.date,
                job_openings=m.job_openings,
                unemployed=m.unemployed,
                vacancy_unemployment_ratio=m.vacancy_unemployment_ratio,
                unemployment_rate=round(m.unemployment_rate, 1) if m.unemployment_rate is not None else None,
                prime_age_lfpr=round(m.prime_age_lfpr, 1) if m.prime_age_lfpr is not None else None,
            )
            for m in analysis.labor_tightness_history
        ]

    return EconomicPlumbingAnalysisResponse(
        asOf=analysis.as_of.isoformat(),
        solvency=solvency,
        liquidity=liquidity,
        assetIntegrity=asset_integrity,
        productivity=productivity,
        inflation=inflation,
        laborTightness=labor_tightness,
        shockResistance=shock_resistance,
        solvencyHistory=solvency_history,
        productivityHistory=productivity_history,
        assetIntegrityHistory=asset_integrity_history,
        liquidityHistory=liquidity_history,
        inflationHistory=inflation_history,
        laborTightnessHistory=labor_tightness_history,
        overallHealth=analysis.overall_health,
        dataPoints={
            "solvency": analysis.metadata.get("solvency_data_points", 0),
            "productivity": analysis.metadata.get("productivity_data_points", 0),
            "assetIntegrity": analysis.metadata.get("asset_integrity_data_points", 0),
            "liquidity": analysis.metadata.get("liquidity_data_points", 0),
            "inflation": analysis.metadata.get("inflation_data_points", 0),
            "laborTightness": analysis.metadata.get("labor_tightness_data_points", 0),
        },
    )


@router.get("/liquidity/live")
async def get_live_liquidity(persist: bool = False, config=Depends(get_config)):
    """
    Get Treasury market liquidity data from free public sources.
    
    Data sources (all free, no IBKR required):
    - MOVE Index: Bond market volatility (Yahoo Finance)
    - Treasury ETF volumes: TLT, IEF, SHY (Yahoo Finance)
    - VIX: Equity volatility for cross-asset context (Yahoo Finance)
    
    Args:
        persist: If True, save snapshot to database for historical tracking
    
    Returns:
    - Liquidity health score (0-100)
    - Liquidity status (flowing/normal/tight/stressed)
    - ETF price and volume data
    - Volatility indices
    - persisted: Whether data was saved to database (if persist=True)
    """
    from macro_mechanics.economic_plumbing.liquidity_provider import LiquidityDataProvider
    
    def _fetch_liquidity():
        """Fetch liquidity data from yfinance."""
        provider = LiquidityDataProvider(db_settings=config.database if persist else None)
        return provider.get_liquidity_summary(persist=persist)
    
    try:
        summary = await asyncio.to_thread(_fetch_liquidity)
        return summary
    except Exception as exc:
        logger.error(f"Liquidity fetch failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Liquidity fetch failed: {str(exc)}")


@router.get("/treasury-auctions")
async def get_treasury_auctions(days: int = 30, config=Depends(get_config)):
    """
    Get Treasury auction demand data from Treasury.gov.
    
    Data source: Treasury.gov (free, public domain)
    
    Args:
        days: Number of days of auction history (default 30)
    
    Returns:
        Summary of bid-to-cover ratios and demand indicators
    """
    from macro_mechanics.economic_plumbing.treasury_auction_provider import TreasuryAuctionProvider
    
    def _fetch_auctions():
        provider = TreasuryAuctionProvider()
        summary = provider.get_demand_summary(days=days)
        auctions = provider.get_recent_auctions(days=days)
        
        return {
            "summary": {
                "avgBillBidToCover": summary.avg_bill_bid_to_cover,
                "avgNoteBidToCover": summary.avg_note_bid_to_cover,
                "avgBondBidToCover": summary.avg_bond_bid_to_cover,
                "overallAvgBidToCover": summary.overall_avg_bid_to_cover,
                "bidToCoverTrend": summary.bid_to_cover_trend,
                "demandStatus": summary.demand_status,
                "auctionsAnalyzed": summary.auctions_analyzed,
                "dateRangeStart": summary.date_range_start,
                "dateRangeEnd": summary.date_range_end,
            },
            "recentAuctions": [
                {
                    "date": a.auction_date.strftime("%Y-%m-%d"),
                    "type": a.security_type,
                    "term": a.security_term,
                    "bidToCover": a.bid_to_cover_ratio,
                    "highYield": a.high_yield,
                    "offeringAmount": a.offering_amount,
                }
                for a in auctions[:20]  # Last 20 auctions
            ],
            "dataSource": "Treasury.gov (free, public domain)",
        }
    
    try:
        result = await asyncio.to_thread(_fetch_auctions)
        return result
    except Exception as exc:
        logger.error(f"Treasury auction fetch failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Auction data fetch failed: {str(exc)}")


@router.get("/liquidity/history")
async def get_liquidity_history(days: int = 365, config=Depends(get_config)):
    """
    Get historical Treasury market liquidity data for charting.
    
    This fetches LIVE data from yfinance (delayed 15-20 min).
    For persisted historical data, use /liquidity/history/db
    
    Args:
        days: Number of days of history (default 365)
    
    Returns:
        List of daily liquidity data points with MOVE, VIX, TLT volume
    """
    from macro_mechanics.economic_plumbing.liquidity_provider import LiquidityDataProvider
    
    def _fetch_history():
        provider = LiquidityDataProvider()
        return provider.get_liquidity_history(days=days)
    
    try:
        history = await asyncio.to_thread(_fetch_history)
        return {
            "history": [
                {
                    "date": h.date,
                    "moveIndex": h.move_index,
                    "tltVolume": h.tlt_volume,
                    "tltVolumeRatio": h.tlt_volume_ratio,
                    "vix": h.vix,
                    "liquidityScore": h.liquidity_score,
                }
                for h in history
            ],
            "dataPoints": len(history),
            "dataSource": "yfinance (free, 15-20 min delay)",
        }
    except Exception as exc:
        logger.error(f"Liquidity history fetch failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"History fetch failed: {str(exc)}")


@router.get("/liquidity/history/db")
async def get_liquidity_history_from_db(days: int = 30, config=Depends(get_config)):
    """
    Get persisted Treasury market liquidity data from database.
    
    This returns snapshots that were previously saved using persist=True
    on the /liquidity/live endpoint.
    
    Args:
        days: Number of days of history (default 30)
    
    Returns:
        List of persisted liquidity snapshots
    """
    from datetime import timedelta
    from macro_mechanics.economic_plumbing.liquidity_provider import LiquidityDataProvider
    
    def _fetch_history():
        provider = LiquidityDataProvider(db_settings=config.database)
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=days)
        return provider.get_historical_liquidity_from_db(
            start_date=start_date,
            end_date=end_date,
        )
    
    try:
        history = await asyncio.to_thread(_fetch_history)
        return {
            "history": history,
            "dataPoints": len(history),
            "dataSource": "PostgreSQL (persisted snapshots)",
        }
    except Exception as exc:
        logger.error(f"DB liquidity history fetch failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"DB history fetch failed: {str(exc)}")


@router.post("/liquidity/snapshot")
async def capture_liquidity_snapshot(config=Depends(get_config)):
    """
    Capture and persist a Treasury market liquidity snapshot.
    
    This is a convenience endpoint that fetches current liquidity data
    and immediately persists it to the database.
    
    Use this for scheduled data collection (e.g., cron job every hour).
    
    Returns:
        Liquidity summary with persistence confirmation
    """
    from macro_mechanics.economic_plumbing.liquidity_provider import LiquidityDataProvider
    
    def _capture_snapshot():
        """Fetch and persist liquidity snapshot."""
        provider = LiquidityDataProvider(db_settings=config.database)
        return provider.get_liquidity_summary(persist=True)
    
    try:
        summary = await asyncio.to_thread(_capture_snapshot)
        return {
            **summary,
            "action": "snapshot_captured",
        }
    except Exception as exc:
        logger.error(f"Liquidity snapshot capture failed: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Snapshot capture failed: {str(exc)}")

