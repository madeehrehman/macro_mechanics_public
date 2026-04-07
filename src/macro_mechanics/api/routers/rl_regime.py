"""RL Market Regime API Router (EXPERIMENTAL).

Provides endpoints for the Macro RL Super Agent regime classifier.
This is an EXPERIMENTAL ML-based system under development.

Endpoints:
- GET /api/rl-regime/current - Get current regime prediction
- GET /api/rl-regime/history - Get historical regime timeline
- GET /api/rl-regime/probabilities - Get probability distribution

PERFORMANCE: Uses precomputed regimes from database to avoid expensive
re-computation on every request.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from macro_mechanics.api.dependencies import get_config, require_permission
from macro_mechanics.database.models import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rl-regime", tags=["rl-regime"])

# Cache for regime predictions - LONG TTL to avoid re-computation
_regime_cache: dict = {"result": None, "expires": 0.0}
_history_cache: dict = {"result": None, "expires": 0.0}
CACHE_TTL_SECONDS = 3600  # 1 hour - regimes don't change frequently
HISTORY_CACHE_TTL = 7200  # 2 hours for history

# Pre-loaded cache at module import (filled on first access)
_preloaded_current: Optional[dict] = None


# =============================================================================
# Response Models
# =============================================================================

class RegimeFeature(BaseModel):
    """A feature contributing to regime classification."""
    feature: str
    value: float


class RegimeProbability(BaseModel):
    """Probability for a regime type."""
    regime: str
    probability: float
    color: str


class FedSentiment(BaseModel):
    """Fed sentiment analysis."""
    hawkish_score: float
    sentiment_type: str
    last_updated: Optional[str] = None


class CurrentRegimeResponse(BaseModel):
    """Response for current regime endpoint."""
    regime: str
    regime_description: str
    regime_color: str
    confidence: float
    probabilities: List[RegimeProbability]
    top_features: List[RegimeFeature]
    fed_sentiment: Optional[FedSentiment] = None
    timestamp: str
    model_info: Dict[str, str] = Field(default_factory=dict)


class RegimeHistoryPoint(BaseModel):
    """A single point in regime history."""
    date: str
    regime: str
    confidence: float
    color: str


class RegimeHistoryResponse(BaseModel):
    """Response for regime history endpoint."""
    history: List[RegimeHistoryPoint]
    regime_counts: Dict[str, int]
    date_range: Dict[str, str]


class RegimeProbabilitiesResponse(BaseModel):
    """Response for regime probabilities endpoint."""
    probabilities: List[RegimeProbability]
    current_regime: str
    confidence: float


# =============================================================================
# RL Regime Colors (8 simplified regimes for ML)
# =============================================================================

REGIME_COLORS = {
    "CRISIS": "#DC2626",         # Red
    "STAGFLATION": "#EA580C",    # Orange-red  
    "INFLATION_SHOCK": "#F59E0B", # Amber
    "TIGHTENING": "#EAB308",     # Yellow
    "EASING": "#22C55E",         # Green
    "RISK_OFF": "#6366F1",       # Indigo
    "RISK_ON": "#06B6D4",        # Cyan
    "GOLDILOCKS": "#10B981",     # Emerald
}

REGIME_DESCRIPTIONS = {
    "CRISIS": "Severe market stress, risk-off, deleveraging",
    "STAGFLATION": "High inflation + slowing growth, policy dilemma",
    "INFLATION_SHOCK": "Sudden inflation spike, rates catching up",
    "TIGHTENING": "Active Fed hiking, rising rates, cautious risk",
    "EASING": "Fed cutting rates, supportive policy",
    "RISK_OFF": "Elevated uncertainty, flight to safety",
    "RISK_ON": "Rising confidence, equity rally, credit tightens",
    "GOLDILOCKS": "Optimal conditions: moderate growth + low inflation",
}


# =============================================================================
# Endpoints
# =============================================================================

@router.get("/current", response_model=CurrentRegimeResponse)
async def get_current_regime(
    current_user: User = Depends(require_permission("rl_regime:view")),
    config=Depends(get_config),
):
    """
    Get the current market regime from RL Agent PRECOMPUTED data.
    
    NOTE: This is an EXPERIMENTAL ML-based classification system.
    
    Returns:
        CurrentRegimeResponse with:
        - regime: Current regime classification (RL prediction)
        - confidence: Model confidence (0-100%)
        - probabilities: Distribution across all regimes
    """
    import time
    global _preloaded_current
    now = time.time()
    
    # Check in-memory cache FIRST (instant)
    if _regime_cache["result"] is not None and now < _regime_cache["expires"]:
        return _regime_cache["result"]
    
    def _get_current_from_precomputed():
        """Get most recent regime from precomputed table - NO fresh computation!"""
        from macro_mechanics.wealth_effect.regime_precompute import get_precomputed_regimes
        
        # Get last 30 days - or fall back to getting recent historical data
        end_d = date.today()
        start_d = end_d - timedelta(days=30)
        
        df = get_precomputed_regimes(config.database, start_d, end_d)
        
        if df.empty:
            # Try getting the MOST RECENT available data (could be older)
            from macro_mechanics.database.session import marketdata_session_scope
            from sqlalchemy import text
            
            try:
                with marketdata_session_scope(config.database) as session:
                    schema = config.database.marketdata_schema
                    result = session.execute(text(
                        f"SELECT date, regime, confidence FROM {schema}.precomputed_regimes "
                        f"ORDER BY date DESC LIMIT 1"
                    ))
                    row = result.fetchone()
                    if row:
                        latest_date, regime, confidence = row
                        # Build response from most recent available
                        probs = []
                        for r, c in REGIME_COLORS.items():
                            p = confidence if r == regime else (100 - confidence) / 7
                            probs.append(RegimeProbability(regime=r, probability=round(p, 1), color=c))
                        probs.sort(key=lambda x: -x.probability)
                        
                        return CurrentRegimeResponse(
                            regime=regime,
                            regime_description=REGIME_DESCRIPTIONS.get(regime, ""),
                            regime_color=REGIME_COLORS.get(regime, "#888888"),
                            confidence=round(confidence, 1),
                            probabilities=probs,
                            top_features=[],
                            fed_sentiment=None,
                            timestamp=datetime.now().isoformat(),
                            model_info={
                                "model": "Decision Transformer (RL)",
                                "status": "experimental",
                                "source": "precomputed",
                                "as_of": str(latest_date),
                            },
                        )
            except Exception as e:
                logger.warning(f"Failed to get latest precomputed regime: {e}")
            
            # Ultimate fallback - no expensive computation
            return CurrentRegimeResponse(
                regime="RISK_ON",
                regime_description=REGIME_DESCRIPTIONS["RISK_ON"],
                regime_color=REGIME_COLORS["RISK_ON"],
                confidence=50.0,
                probabilities=[
                    RegimeProbability(regime=r, probability=12.5, color=c)
                    for r, c in REGIME_COLORS.items()
                ],
                top_features=[],
                fed_sentiment=None,
                timestamp=datetime.now().isoformat(),
                model_info={"model": "Fallback", "status": "experimental", "note": "No precomputed data"},
            )
        
        # Get most recent row
        latest = df.iloc[-1]
        regime = latest["regime"]
        confidence = latest["confidence"]
        
        # Build uniform probabilities with current regime boosted
        probs = []
        for r, c in REGIME_COLORS.items():
            p = confidence if r == regime else (100 - confidence) / 7
            probs.append(RegimeProbability(regime=r, probability=round(p, 1), color=c))
        
        # Sort by probability descending
        probs.sort(key=lambda x: -x.probability)
        
        return CurrentRegimeResponse(
            regime=regime,
            regime_description=REGIME_DESCRIPTIONS.get(regime, ""),
            regime_color=REGIME_COLORS.get(regime, "#888888"),
            confidence=round(confidence, 1),
            probabilities=probs,
            top_features=[],  # Not stored in precomputed
            fed_sentiment=None,  # Could add from separate cache
            timestamp=datetime.now().isoformat(),
            model_info={
                "model": "Decision Transformer (RL)",
                "version": "1.0",
                "status": "experimental",
                "source": "precomputed",
            },
        )
    
    try:
        # Run synchronously - it's a simple DB read
        result = _get_current_from_precomputed()
    except Exception as exc:
        logger.error("RL Regime fetch failed: %s", exc, exc_info=True)
        # Return fallback
        result = CurrentRegimeResponse(
            regime="RISK_ON",
            regime_description=REGIME_DESCRIPTIONS["RISK_ON"],
            regime_color=REGIME_COLORS["RISK_ON"],
            confidence=30.0,
            probabilities=[
                RegimeProbability(regime=r, probability=12.5, color=c)
                for r, c in REGIME_COLORS.items()
            ],
            top_features=[],
            fed_sentiment=None,
            timestamp=datetime.now().isoformat(),
            model_info={"model": "Fallback", "status": "experimental", "error": str(exc)},
        )
    
    # Cache for 1 hour
    _regime_cache["result"] = result
    _regime_cache["expires"] = now + CACHE_TTL_SECONDS
    logger.info(f"Cached RL regime result until {datetime.fromtimestamp(now + CACHE_TTL_SECONDS)}")
    
    return result


@router.get("/history", response_model=RegimeHistoryResponse)
async def get_regime_history(
    current_user: User = Depends(require_permission("rl_regime:view")),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    config=Depends(get_config),
):
    """
    Get historical RL regime classifications.
    
    NOTE: This is from the EXPERIMENTAL RL/ML-based system.
    
    Args:
        start_date: Start of date range (default: 2016)
        end_date: End of date range (default: today)
        
    Returns:
        RegimeHistoryResponse with daily regime history
    """
    import time
    now = time.time()
    
    # Parse dates - default to ALL historical data from 2016
    try:
        end_d = date.fromisoformat(end_date) if end_date else date.today()
        start_d = date.fromisoformat(start_date) if start_date else date(2016, 1, 1)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {e}")
    
    # Check cache (only for default date range)
    cache_key = f"rl_{start_d}_{end_d}"
    if _history_cache.get("key") == cache_key and now < _history_cache.get("expires", 0):
        logger.debug("Returning cached RL regime history")
        return _history_cache["result"]
    
    def _get_history():
        from macro_mechanics.wealth_effect.regime_precompute import get_precomputed_regimes
        from macro_mechanics.config import Config
        
        config = Config()
        df = get_precomputed_regimes(config.database, start_d, end_d)
        
        if df.empty:
            return RegimeHistoryResponse(
                history=[],
                regime_counts={},
                date_range={"start": str(start_d), "end": str(end_d)},
            )
        
        # Convert to response
        history = []
        for _, row in df.iterrows():
            d = row["date"]
            if hasattr(d, "isoformat"):
                d = d.isoformat()
            else:
                d = str(d)
            
            history.append(RegimeHistoryPoint(
                date=d,
                regime=row["regime"],
                confidence=round(row["confidence"], 1),
                color=REGIME_COLORS.get(row["regime"], "#888888"),
            ))
        
        # Count regimes
        counts = df["regime"].value_counts().to_dict()
        
        return RegimeHistoryResponse(
            history=history,
            regime_counts=counts,
            date_range={"start": str(start_d), "end": str(end_d)},
        )
    
    try:
        result = await asyncio.to_thread(_get_history)
    except Exception as exc:
        logger.error("RL Regime history failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get RL regime history")
    
    # Cache for 2 hours
    _history_cache["result"] = result
    _history_cache["key"] = cache_key
    _history_cache["expires"] = now + HISTORY_CACHE_TTL
    
    return result


@router.get("/probabilities", response_model=RegimeProbabilitiesResponse)
async def get_regime_probabilities(
    current_user: User = Depends(require_permission("rl_regime:view")),
    config=Depends(get_config),
):
    """
    Get RL probability distribution across all regime types.
    
    Returns:
        RegimeProbabilitiesResponse with probabilities sorted by likelihood
    """
    # Reuse current regime endpoint
    current = await get_current_regime(config)
    
    return RegimeProbabilitiesResponse(
        probabilities=current.probabilities,
        current_regime=current.regime,
        confidence=current.confidence,
    )


@router.get("/descriptions")
async def get_regime_descriptions(
    current_user: User = Depends(require_permission("rl_regime:view")),
):
    """
    Get descriptions and colors for all RL regime types.
    
    Returns:
        Dict mapping regime name to description and color
    """
    return {
        regime: {
            "description": REGIME_DESCRIPTIONS.get(regime, ""),
            "color": color,
        }
        for regime, color in REGIME_COLORS.items()
    }


# Cache for chart data
_chart_cache: dict = {"result": None, "expires": 0.0}


class ChartDataPoint(BaseModel):
    """Single point for chart data."""
    date: str
    move: Optional[float] = None
    tlt: Optional[float] = None
    spy: Optional[float] = None
    vix: Optional[float] = None
    regime: str
    confidence: float
    color: str


class ChartDataResponse(BaseModel):
    """Response with chart data for visualization."""
    data: List[ChartDataPoint]
    date_range: Dict[str, str]


@router.get("/chart-data", response_model=ChartDataResponse)
async def get_chart_data(
    current_user: User = Depends(require_permission("rl_regime:view")),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    config=Depends(get_config),
):
    """
    Get chart data with MOVE/TLT/SPY/VIX + RL regime classifications.
    
    READ-ONLY from database - NO yfinance fetches.
    """
    import time
    now = time.time()
    
    # Parse dates
    try:
        end_d = date.fromisoformat(end_date) if end_date else date.today()
        start_d = date.fromisoformat(start_date) if start_date else date(2016, 1, 1)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {e}")
    
    cache_key = f"rl_{start_d}_{end_d}"
    
    # Check cache
    if (_chart_cache["result"] is not None and 
        _chart_cache.get("key") == cache_key and 
        now < _chart_cache["expires"]):
        return _chart_cache["result"]
    
    def _get_chart_data():
        """Read chart data from database ONLY - no external fetches."""
        from macro_mechanics.database.session import marketdata_session_scope
        from sqlalchemy import text
        import pandas as pd
        
        schema = config.database.marketdata_schema
        
        with marketdata_session_scope(config.database) as session:
            # Get precomputed regimes (RL-based)
            regime_query = f"""
                SELECT date, regime, confidence 
                FROM {schema}.precomputed_regimes
                WHERE date >= :start_date AND date <= :end_date
                ORDER BY date
            """
            regime_result = session.execute(text(regime_query), {
                "start_date": start_d,
                "end_date": end_d,
            })
            regimes_df = pd.DataFrame(regime_result.fetchall(), columns=["date", "regime", "confidence"])
            
            # Get market data from macro_series_values table
            def get_series(series_id: str, col_name: str) -> pd.DataFrame:
                query = f"""
                    SELECT DATE(timestamp) as date, value as {col_name}
                    FROM {schema}.macro_series_values
                    WHERE series_id = :series_id
                    AND DATE(timestamp) >= :start_date 
                    AND DATE(timestamp) <= :end_date
                    ORDER BY timestamp
                """
                try:
                    result = session.execute(text(query), {
                        "series_id": series_id,
                        "start_date": start_d,
                        "end_date": end_d,
                    })
                    return pd.DataFrame(result.fetchall(), columns=["date", col_name])
                except Exception as e:
                    logger.warning(f"Failed to get {series_id} data: {e}")
                    return pd.DataFrame(columns=["date", col_name])
            
            move_df = get_series("MOVE", "move")
            tlt_df = get_series("TLT", "tlt")
            spy_df = get_series("SPY", "spy")
            vix_df = get_series("VIX", "vix")
        
        # Merge all data on date
        if regimes_df.empty:
            return ChartDataResponse(data=[], date_range={"start": str(start_d), "end": str(end_d)})
        
        # Convert dates to string for merging
        regimes_df["date"] = pd.to_datetime(regimes_df["date"]).dt.strftime("%Y-%m-%d")
        if not move_df.empty:
            move_df["date"] = pd.to_datetime(move_df["date"]).dt.strftime("%Y-%m-%d")
        if not tlt_df.empty:
            tlt_df["date"] = pd.to_datetime(tlt_df["date"]).dt.strftime("%Y-%m-%d")
        if not spy_df.empty:
            spy_df["date"] = pd.to_datetime(spy_df["date"]).dt.strftime("%Y-%m-%d")
        if not vix_df.empty:
            vix_df["date"] = pd.to_datetime(vix_df["date"]).dt.strftime("%Y-%m-%d")
        
        # Left join market data to regimes
        merged = regimes_df
        if not move_df.empty:
            merged = merged.merge(move_df, on="date", how="left")
        else:
            merged["move"] = None
        if not tlt_df.empty:
            merged = merged.merge(tlt_df, on="date", how="left")
        else:
            merged["tlt"] = None
        if not spy_df.empty:
            merged = merged.merge(spy_df, on="date", how="left")
        else:
            merged["spy"] = None
        if not vix_df.empty:
            merged = merged.merge(vix_df, on="date", how="left")
        else:
            merged["vix"] = None
        
        # Build response
        data_points = []
        for _, row in merged.iterrows():
            data_points.append(ChartDataPoint(
                date=row["date"],
                move=float(row["move"]) if pd.notna(row.get("move")) else None,
                tlt=float(row["tlt"]) if pd.notna(row.get("tlt")) else None,
                spy=float(row["spy"]) if pd.notna(row.get("spy")) else None,
                vix=float(row["vix"]) if pd.notna(row.get("vix")) else None,
                regime=row["regime"],
                confidence=float(row["confidence"]),
                color=REGIME_COLORS.get(row["regime"], "#888888"),
            ))
        
        return ChartDataResponse(
            data=data_points,
            date_range={"start": str(start_d), "end": str(end_d)},
        )
    
    try:
        result = _get_chart_data()
    except Exception as exc:
        logger.error("RL Chart data fetch failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
    
    # Cache for 2 hours
    _chart_cache["result"] = result
    _chart_cache["key"] = cache_key
    _chart_cache["expires"] = now + HISTORY_CACHE_TTL
    
    return result

