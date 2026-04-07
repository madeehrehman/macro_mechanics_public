"""Market Regime API Router (RULE-BASED).

Provides endpoints for the original rule-based regime classifier.
Uses MOVE, VIX, Fed Funds, CPI, yield curves for classification.

This is the PRODUCTION system that properly detects CRISIS events.

**PRE-COMPUTED DATA**: Regimes are pre-computed at startup and stored in
the `rule_based_regimes` database table. API endpoints read from this table
for INSTANT responses. Only new days are computed incrementally.

Endpoints:
- GET /api/regime/current - Get current regime classification
- GET /api/regime/history - Get historical regime timeline
- GET /api/regime/chart-data - Get chart data with regimes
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

router = APIRouter(prefix="/regime", tags=["regime"])

# In-memory cache - loaded ONCE at startup, served instantly thereafter
_regime_cache: dict = {"result": None, "expires": 0.0}
_history_cache: dict = {"result": None, "key": None, "expires": 0.0}
_chart_cache: dict = {"result": None, "key": None, "expires": 0.0}
_db_regimes_cache: dict = {"df": None, "loaded_at": 0.0}  # Cache full DB data
CACHE_TTL_SECONDS = 7200  # 2 hours
HISTORY_CACHE_TTL = 7200  # 2 hours
DB_CACHE_TTL = 3600  # 1 hour for raw DB data


def _get_cached_db_regimes():
    """Get regimes from DB with caching - only load once per hour."""
    import time
    now = time.time()
    
    if _db_regimes_cache["df"] is not None and now < _db_regimes_cache["loaded_at"] + DB_CACHE_TTL:
        return _db_regimes_cache["df"]
    
    from macro_mechanics.wealth_effect.regime_precompute import get_rule_based_regimes
    from macro_mechanics.config import Config
    
    cfg = Config()
    df = get_rule_based_regimes(cfg.database)
    
    _db_regimes_cache["df"] = df
    _db_regimes_cache["loaded_at"] = now
    
    return df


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


class CurrentRegimeResponse(BaseModel):
    """Response for current regime endpoint."""
    regime: str
    regime_description: str
    regime_color: str
    confidence: float
    probabilities: List[RegimeProbability]
    top_features: List[RegimeFeature]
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
    # Additional fields for tooltip
    fedFunds: Optional[float] = None
    cpiYoy: Optional[float] = None
    tenYearYield: Optional[float] = None
    yield2y: Optional[float] = None
    spread2y10y: Optional[float] = None
    spread3m10y: Optional[float] = None
    correlation20d: Optional[float] = None
    tltReturn: Optional[float] = None
    spyReturn: Optional[float] = None


class ChartDataResponse(BaseModel):
    """Response with chart data for visualization."""
    data: List[ChartDataPoint]
    date_range: Dict[str, str]


# =============================================================================
# Rule-Based Regime Colors (13 regimes from original system)
# =============================================================================

REGIME_COLORS = {
    "LIQUIDITY_CRISIS": "#DC2626",    # Red - systemic crisis
    "EQUITY_CRISIS": "#EF4444",       # Red-400
    "STAGFLATION": "#EA580C",         # Orange-red  
    "BOND_BEAR_MARKET": "#F97316",    # Orange
    "INFLATION_STRESS": "#F59E0B",    # Amber
    "HAWKISH": "#EAB308",             # Yellow
    "RATE_NORMALIZATION": "#84CC16",  # Lime
    "DOVISH_PIVOT": "#22C55E",        # Green
    "FLIGHT_TO_QUALITY": "#6366F1",   # Indigo
    "TIGHTENING_PLATEAU": "#8B5CF6",  # Violet
    "GOLDILOCKS": "#10B981",          # Emerald
    "RISK_ON": "#06B6D4",             # Cyan
    "TRANSITIONAL": "#64748B",        # Slate
}

REGIME_DESCRIPTIONS = {
    "LIQUIDITY_CRISIS": "Extreme volatility in bonds and equities - systemic stress",
    "EQUITY_CRISIS": "Equity market stress - equity-specific volatility, bonds calm",
    "STAGFLATION": "High rates + positive correlation + elevated vol + inflation",
    "BOND_BEAR_MARKET": "Bond volatility elevated, equities calm - bond-specific stress",
    "INFLATION_STRESS": "Inflation elevated, bonds don't hedge, equity vol moderate",
    "HAWKISH": "Fed tightening cycle - inflation fight, markets not yet stressed",
    "RATE_NORMALIZATION": "Fed easing from restrictive - soft landing path, low vol",
    "DOVISH_PIVOT": "Accommodative policy - growth support, low volatility",
    "FLIGHT_TO_QUALITY": "Bonds hedging equities during stress - risk-off dynamics",
    "TIGHTENING_PLATEAU": "Rates restrictive, inflation moderating, vol normalizing",
    "GOLDILOCKS": "Low vol, 2% inflation target, supportive policy, bonds hedge",
    "RISK_ON": "Normal risk appetite - equities and bonds both risk-on",
    "TRANSITIONAL": "Mixed signals - regime in transition",
}


# =============================================================================
# Endpoints
# =============================================================================

@router.get("/current", response_model=CurrentRegimeResponse)
async def get_current_regime(
    current_user: User = Depends(require_permission("regime:view")),
    config=Depends(get_config),
):
    """
    Get the current market regime using RULE-BASED classification.
    
    READS FROM PRE-COMPUTED TABLE for instant response.
    Uses MOVE, VIX, Fed Funds, CPI, yield curves for classification.
    
    Returns:
        CurrentRegimeResponse with current regime and confidence
    """
    import time
    now = time.time()
    
    # Check cache first
    if _regime_cache["result"] is not None and now < _regime_cache["expires"]:
        logger.debug("Returning cached current regime")
        return _regime_cache["result"]
    
    def _get_current_from_db():
        """Get current regime from pre-computed table (instant via cache)."""
        # Use cached DB data
        df = _get_cached_db_regimes()
        
        if df.empty:
            logger.warning("No pre-computed regimes available")
            return None
        
        # Get most recent
        latest = df.iloc[-1]
        regime_name = latest["regime"]
        confidence = float(latest["confidence"])
        
        # Build features from stored values
        features = []
        if latest.get("move_index"):
            features.append(RegimeFeature(feature="MOVE Index", value=round(float(latest["move_index"]), 1)))
        if latest.get("vix"):
            features.append(RegimeFeature(feature="VIX", value=round(float(latest["vix"]), 1)))
        if latest.get("fed_funds"):
            features.append(RegimeFeature(feature="Fed Funds", value=round(float(latest["fed_funds"]), 2)))
        if latest.get("cpi_yoy"):
            features.append(RegimeFeature(feature="CPI YoY", value=round(float(latest["cpi_yoy"]), 2)))
        
        # Build probabilities
        probs = []
        for r, c in REGIME_COLORS.items():
            p = confidence if r == regime_name else (100 - confidence) / (len(REGIME_COLORS) - 1)
            probs.append(RegimeProbability(regime=r, probability=round(p, 1), color=c))
        probs.sort(key=lambda x: -x.probability)
        
        return CurrentRegimeResponse(
            regime=regime_name,
            regime_description=REGIME_DESCRIPTIONS.get(regime_name, ""),
            regime_color=REGIME_COLORS.get(regime_name, "#888888"),
            confidence=round(confidence, 1),
            probabilities=probs,
            top_features=features[:4],
            timestamp=datetime.now().isoformat(),
            model_info={
                "model": "Rule-Based",
                "version": "1.0",
                "status": "production",
                "source": "pre-computed",
            },
        )
    
    try:
        result = _get_current_from_db()
        if result is None:
            # Fallback
            result = CurrentRegimeResponse(
                regime="TRANSITIONAL",
                regime_description="Pre-computed data not available",
                regime_color=REGIME_COLORS["TRANSITIONAL"],
                confidence=0.0,
                probabilities=[
                    RegimeProbability(regime=r, probability=100/len(REGIME_COLORS), color=c)
                    for r, c in REGIME_COLORS.items()
                ],
                top_features=[],
                timestamp=datetime.now().isoformat(),
                model_info={"model": "Fallback", "note": "Run precomputation"},
            )
    except Exception as exc:
        logger.error("Regime fetch failed: %s", exc, exc_info=True)
        result = CurrentRegimeResponse(
            regime="TRANSITIONAL",
            regime_description="System error",
            regime_color=REGIME_COLORS["TRANSITIONAL"],
            confidence=0.0,
            probabilities=[
                RegimeProbability(regime=r, probability=100/len(REGIME_COLORS), color=c)
                for r, c in REGIME_COLORS.items()
            ],
            top_features=[],
            timestamp=datetime.now().isoformat(),
            model_info={"model": "Fallback", "error": str(exc)},
        )
    
    # Cache for 1 hour
    _regime_cache["result"] = result
    _regime_cache["expires"] = now + CACHE_TTL_SECONDS
    
    return result


@router.get("/history", response_model=RegimeHistoryResponse)
async def get_regime_history(
    current_user: User = Depends(require_permission("regime:view")),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    config=Depends(get_config),
):
    """
    Get historical regime classifications using RULE-BASED system.
    
    READS FROM PRE-COMPUTED TABLE for instant response.
    
    Args:
        start_date: Start of date range (default: 2016-01-01)
        end_date: End of date range (default: today)
        
    Returns:
        RegimeHistoryResponse with daily regime history
    """
    import time
    now = time.time()
    
    # Parse dates
    try:
        end_d = date.fromisoformat(end_date) if end_date else date.today()
        start_d = date.fromisoformat(start_date) if start_date else date(2016, 1, 1)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {e}")
    
    # Check cache
    cache_key = f"rule_{start_d}_{end_d}"
    if _history_cache.get("key") == cache_key and now < _history_cache.get("expires", 0):
        logger.debug("Returning cached regime history")
        return _history_cache["result"]
    
    def _get_history_from_db():
        """Get regime history from pre-computed table (instant via cache)."""
        import pandas as pd
        
        # Use cached DB data and filter by date
        df = _get_cached_db_regimes()
        
        if not df.empty:
            df = df.copy()
            df["date"] = pd.to_datetime(df["date"]).dt.date
            mask = (df["date"] >= start_d) & (df["date"] <= end_d)
            df = df[mask]
        
        if df.empty:
            return RegimeHistoryResponse(
                history=[],
                regime_counts={},
                date_range={"start": str(start_d), "end": str(end_d)},
            )
        
        # Build history list
        history = []
        regime_counts: Dict[str, int] = {}
        
        for _, row in df.iterrows():
            d = row["date"]
            if hasattr(d, "strftime"):
                d = d.strftime("%Y-%m-%d")
            else:
                d = str(d)
            
            regime_name = row["regime"]
            confidence = float(row["confidence"])
            
            history.append(RegimeHistoryPoint(
                date=d,
                regime=regime_name,
                confidence=round(confidence, 1),
                color=REGIME_COLORS.get(regime_name, "#888888"),
            ))
            
            regime_counts[regime_name] = regime_counts.get(regime_name, 0) + 1
        
        return RegimeHistoryResponse(
            history=history,
            regime_counts=regime_counts,
            date_range={"start": str(start_d), "end": str(end_d)},
        )
    
    try:
        result = _get_history_from_db()
    except Exception as exc:
        logger.error("Regime history fetch failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch regime history")
    
    # Cache for 1 hour
    _history_cache["result"] = result
    _history_cache["key"] = cache_key
    _history_cache["expires"] = now + HISTORY_CACHE_TTL
    
    return result


@router.get("/chart-data", response_model=ChartDataResponse)
async def get_chart_data(
    current_user: User = Depends(require_permission("regime:view")),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    config=Depends(get_config),
):
    """
    Get chart data with MOVE/TLT/SPY/VIX + RULE-BASED regime classifications.
    
    READS FROM PRE-COMPUTED TABLE + market data for instant response.
    """
    import time
    now = time.time()
    
    # Parse dates
    try:
        end_d = date.fromisoformat(end_date) if end_date else date.today()
        start_d = date.fromisoformat(start_date) if start_date else date(2016, 1, 1)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {e}")
    
    cache_key = f"rule_chart_{start_d}_{end_d}"
    
    # Check cache
    if (_chart_cache["result"] is not None and 
        _chart_cache.get("key") == cache_key and 
        now < _chart_cache["expires"]):
        logger.debug("Returning cached chart data")
        return _chart_cache["result"]
    
    def _get_chart_data_from_db():
        """Get chart data from pre-computed regimes + market data (instant via cache)."""
        from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
        from macro_mechanics.config import Config
        import pandas as pd
        
        cfg = Config()
        
        # Get pre-computed regimes from cache
        regimes_df = _get_cached_db_regimes()
        
        if not regimes_df.empty:
            regimes_df = regimes_df.copy()
            regimes_df["date"] = pd.to_datetime(regimes_df["date"]).dt.date
            mask = (regimes_df["date"] >= start_d) & (regimes_df["date"] <= end_d)
            regimes_df = regimes_df[mask]
        
        if regimes_df.empty:
            return ChartDataResponse(data=[], date_range={"start": str(start_d), "end": str(end_d)})
        
        # Get market data for charts (TLT, SPY)
        provider = WealthEffectDataProvider(cfg.database)
        market_df = provider.get_move_tlt_merged()
        
        if not market_df.empty:
            market_df["Date"] = pd.to_datetime(market_df["Date"])
            market_df["date"] = market_df["Date"].dt.date
        
        # Merge regimes with market data
        regimes_df["date"] = pd.to_datetime(regimes_df["date"]).dt.date
        
        # Build chart data
        data_points = []
        
        for _, row in regimes_df.iterrows():
            d = row["date"]
            regime_name = row["regime"]
            confidence = float(row["confidence"])
            move_index = float(row["move_index"]) if row.get("move_index") else None
            vix = float(row["vix"]) if row.get("vix") else None
            fed_funds = float(row["fed_funds"]) if row.get("fed_funds") else None
            cpi_yoy = float(row["cpi_yoy"]) if row.get("cpi_yoy") else None
            
            # Try to get additional data from market data
            tlt = None
            spy = None
            ten_year_yield = None
            yield_2y = None
            spread_2y_10y = None
            spread_3m_10y = None
            correlation_20d = None
            tlt_return = None
            spy_return = None
            
            if not market_df.empty:
                market_row = market_df[market_df["date"] == d]
                if not market_row.empty:
                    mr = market_row.iloc[0]
                    tlt = float(mr.get("tlt_close")) if pd.notna(mr.get("tlt_close")) else None
                    spy = float(mr.get("spy_close")) if pd.notna(mr.get("spy_close")) else None
                    ten_year_yield = float(mr.get("yield_10y")) if pd.notna(mr.get("yield_10y")) else None
                    yield_2y = float(mr.get("yield_2y")) if pd.notna(mr.get("yield_2y")) else None
                    spread_2y_10y = float(mr.get("spread_2y_10y")) if pd.notna(mr.get("spread_2y_10y")) else None
                    spread_3m_10y = float(mr.get("spread_3m_10y")) if pd.notna(mr.get("spread_3m_10y")) else None
                    correlation_20d = float(mr.get("correlation_20d")) if pd.notna(mr.get("correlation_20d")) else None
                    tlt_return = float(mr.get("tlt_return")) if pd.notna(mr.get("tlt_return")) else None
                    spy_return = float(mr.get("spy_return")) if pd.notna(mr.get("spy_return")) else None
            
            d_str = d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)
            
            data_points.append(ChartDataPoint(
                date=d_str,
                move=move_index,
                tlt=tlt,
                spy=spy,
                vix=vix,
                regime=regime_name,
                confidence=round(confidence, 1),
                color=REGIME_COLORS.get(regime_name, "#888888"),
                fedFunds=fed_funds,
                cpiYoy=cpi_yoy,
                tenYearYield=ten_year_yield,
                yield2y=yield_2y,
                spread2y10y=spread_2y_10y,
                spread3m10y=spread_3m_10y,
                correlation20d=correlation_20d,
                tltReturn=tlt_return,
                spyReturn=spy_return,
            ))
        
        return ChartDataResponse(
            data=data_points,
            date_range={"start": str(start_d), "end": str(end_d)},
        )
    
    try:
        result = _get_chart_data_from_db()
    except Exception as exc:
        logger.error("Chart data fetch failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
    
    # Cache for 1 hour
    _chart_cache["result"] = result
    _chart_cache["key"] = cache_key
    _chart_cache["expires"] = now + HISTORY_CACHE_TTL
    
    return result


@router.get("/descriptions")
async def get_regime_descriptions(
    current_user: User = Depends(require_permission("regime:view")),
):
    """
    Get descriptions and colors for all regime types.
    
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
