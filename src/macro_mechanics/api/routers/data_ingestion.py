"""Data Ingestion API router.

Provides endpoints to:
- Trigger full data refresh from all sources
- Check data freshness
- Get ingestion status
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel

from macro_mechanics.api.dependencies import get_config
from macro_mechanics.data_ingestion import UnifiedDataFetcher, DataIngestionResult

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/data-ingestion", tags=["data-ingestion"])

# Track ingestion status
_ingestion_status: Dict[str, Any] = {
    "is_running": False,
    "last_result": None,
    "last_run_at": None,
}


class IngestionResponse(BaseModel):
    """Response model for ingestion endpoints."""
    
    success: bool
    message: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_seconds: Optional[float] = None
    total_rows: Optional[int] = None
    fred: Optional[Dict[str, Any]] = None
    yfinance: Optional[Dict[str, Any]] = None
    shiller: Optional[Dict[str, Any]] = None


class FreshnessResponse(BaseModel):
    """Response model for data freshness check."""
    
    fred: Dict[str, Any]
    yfinance: Dict[str, Any]
    shiller: Dict[str, Any]


class StatusResponse(BaseModel):
    """Response model for ingestion status."""
    
    is_running: bool
    last_run_at: Optional[str] = None
    last_result: Optional[Dict[str, Any]] = None
    scheduler: Optional[Dict[str, Any]] = None  # Background scheduler status


def _run_ingestion(config, days_back: int) -> DataIngestionResult:
    """Run the data ingestion (blocking)."""
    global _ingestion_status
    
    _ingestion_status["is_running"] = True
    
    try:
        fetcher = UnifiedDataFetcher(config)
        result = fetcher.fetch_all(days_back=days_back)
        
        _ingestion_status["last_result"] = result.to_dict()
        _ingestion_status["last_run_at"] = result.completed_at.isoformat() if result.completed_at else None
        
        return result
    finally:
        _ingestion_status["is_running"] = False


@router.post("/refresh", response_model=IngestionResponse)
async def refresh_all_data(
    days_back: int = 3650,  # Default 10 years
    background_tasks: BackgroundTasks = None,
    run_async: bool = False,
    config=Depends(get_config),
):
    """
    Trigger a full data refresh from all sources.
    
    This fetches:
    - ~40 FRED economic series
    - 6 Yahoo Finance tickers (MOVE, VIX, TLT, IEF, SHY, SPY)
    - Shiller historical P/E data
    
    Args:
        days_back: Number of days of historical data to fetch (default: 10 years)
        run_async: If True, run in background and return immediately
        
    Returns:
        IngestionResponse with summary of fetched data
    """
    global _ingestion_status
    
    if _ingestion_status["is_running"]:
        raise HTTPException(
            status_code=409,
            detail="Data ingestion is already running. Please wait for it to complete."
        )
    
    if run_async and background_tasks:
        # Run in background
        background_tasks.add_task(_run_ingestion, config, days_back)
        return IngestionResponse(
            success=True,
            message="Data ingestion started in background. Check /status for progress.",
            started_at=datetime.now(timezone.utc).isoformat(),
        )
    
    # Run synchronously
    try:
        result = await asyncio.to_thread(_run_ingestion, config, days_back)
        
        return IngestionResponse(
            success=result.success,
            message="Data ingestion completed successfully" if result.success else "Data ingestion completed with errors",
            started_at=result.started_at.isoformat(),
            completed_at=result.completed_at.isoformat() if result.completed_at else None,
            duration_seconds=result.duration_seconds,
            total_rows=result.total_rows,
            fred={
                "series_attempted": result.fred_series_attempted,
                "series_success": result.fred_series_success,
                "rows_fetched": result.fred_rows_fetched,
                "errors": result.fred_errors,
            },
            yfinance={
                "tickers_attempted": result.yfinance_tickers_attempted,
                "tickers_success": result.yfinance_tickers_success,
                "rows_fetched": result.yfinance_rows_fetched,
                "errors": result.yfinance_errors,
            },
            shiller={
                "rows_fetched": result.shiller_rows_fetched,
                "error": result.shiller_error,
            },
        )
    except Exception as e:
        logger.error(f"Data ingestion failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Data ingestion failed: {str(e)}"
        )


@router.get("/status", response_model=StatusResponse)
async def get_ingestion_status():
    """
    Get current data ingestion status.
    
    Returns:
        StatusResponse with current status, last result, and background scheduler status
    """
    # Get scheduler status if available
    scheduler_status = None
    try:
        from macro_mechanics.data_ingestion.scheduler import get_scheduler
        scheduler = get_scheduler()
        if scheduler:
            scheduler_status = scheduler.get_status()
    except Exception as e:
        logger.debug(f"Could not get scheduler status: {e}")
    
    return StatusResponse(
        is_running=_ingestion_status["is_running"],
        last_run_at=_ingestion_status["last_run_at"],
        last_result=_ingestion_status["last_result"],
        scheduler=scheduler_status,
    )


@router.get("/freshness", response_model=FreshnessResponse)
async def get_data_freshness(config=Depends(get_config)):
    """
    Check freshness of all data sources.
    
    Returns timestamps of most recent data for each source.
    """
    try:
        fetcher = UnifiedDataFetcher(config)
        freshness = await asyncio.to_thread(fetcher.get_data_freshness)
        
        return FreshnessResponse(
            fred=freshness["fred"],
            yfinance=freshness["yfinance"],
            shiller=freshness["shiller"],
        )
    except Exception as e:
        logger.error(f"Freshness check failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Freshness check failed: {str(e)}"
        )

