"""Chart agent API: conversational chat and dynamic chart data.

Endpoints:
- GET  /api/chart-agent/session - Get or create persistent chat session (auth required).
- GET  /api/chart-agent/session/{session_id}/messages - List messages for session (auth required).
- POST /api/chart-agent/chat - Send message; optional session_id for persistent context (loads last 100 from DB).
- POST /api/dynamic-chart/data - Get time series data for a chart spec.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from loguru import logger
from openai import AuthenticationError as OpenAIAuthenticationError
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from macro_mechanics.api.dependencies import get_config, get_current_user, get_db_session, get_optional_current_user
from macro_mechanics.api.rate_limit import chart_agent_rate_limit, dynamic_chart_rate_limit
from macro_mechanics.chart_agent.llm_agent import ModelMismatchError, chat as llm_chat, chat_with_tools
from macro_mechanics.chart_agent.series_catalog import get_allowed_series_ids
from macro_mechanics.chart_agent.tools import execute_tool, get_tools_for_request, get_tools_for_user
from macro_mechanics.database.models import ChartAgentMessage, ChartAgentSession, MacroSeriesValue, User
from macro_mechanics.database.session import marketdata_session_scope

router_chat = APIRouter(prefix="/chart-agent", tags=["chart-agent"])
router_chart = APIRouter(prefix="/dynamic-chart", tags=["dynamic-chart"])

# Max messages to send to LLM as context (persistent session)
CHAT_CONTEXT_MESSAGE_LIMIT = 100


# --- Request/Response models ---


class ChatMessageHistoryItem(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: Optional[List[ChatMessageHistoryItem]] = Field(default=None, max_length=20)
    session_id: Optional[int] = Field(default=None, description="Persistent session; when set, history is loaded from DB (last 100) and reply is stored.")


class ChartSpecModel(BaseModel):
    seriesIds: List[str] = Field(default_factory=list)
    seriesNames: Optional[Dict[str, str]] = None
    chartType: str = Field(default="line", pattern="^(line|area)$")
    title: Optional[str] = None
    dateRange: Optional[Dict[str, str]] = None


class ChatResponse(BaseModel):
    reply: str
    chartSpec: Optional[ChartSpecModel] = None  # First spec; kept for backward compat
    chartSpecs: Optional[List[ChartSpecModel]] = None  # One or more charts (use when agent returns separate charts)
    chartData: Optional[List[Dict[str, Any]]] = None
    suggestedFollowUps: Optional[List[str]] = None  # Phase 4: 2-3 short follow-up questions as chips


class SessionResponse(BaseModel):
    session_id: int
    name: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SessionSummary(BaseModel):
    id: int
    name: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SessionsResponse(BaseModel):
    sessions: List[SessionSummary]


class MessageItem(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime


class MessagesResponse(BaseModel):
    messages: List[MessageItem]


class DynamicChartRequest(BaseModel):
    spec: ChartSpecModel


class DynamicChartResponse(BaseModel):
    data: List[Dict[str, Any]]
    failed_series_ids: Optional[List[str]] = None  # series that errored during fetch (others still returned)


def _fetch_series_data(
    series_id: str,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    database_settings=None,
) -> List[tuple]:
    """Fetch series from macro_series_values. Returns list of (timestamp, value)."""
    if database_settings is None:
        return []
    if end_date is None:
        end_date = datetime.now(timezone.utc)
    if start_date is None:
        start_date = end_date - timedelta(days=365 * 10)

    with marketdata_session_scope(database_settings) as session:
        rows = (
            session.query(MacroSeriesValue.timestamp, MacroSeriesValue.value)
            .filter(MacroSeriesValue.series_id == series_id)
            .filter(MacroSeriesValue.timestamp >= start_date)
            .filter(MacroSeriesValue.timestamp <= end_date)
            .order_by(MacroSeriesValue.timestamp)
            .all()
        )
    return [(r.timestamp, r.value) for r in rows]


@router_chat.get("/session", response_model=SessionResponse)
async def get_or_create_session(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    """Get or create the current user's persistent Macro Assistant chat session."""
    session = (
        db.query(ChartAgentSession)
        .filter(ChartAgentSession.user_id == user.id)
        .order_by(desc(ChartAgentSession.updated_at))
        .first()
    )
    if session is None:
        session = ChartAgentSession(user_id=user.id)
        db.add(session)
        db.commit()
        db.refresh(session)
    return SessionResponse(
        session_id=session.id,
        name=session.name,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


class CreateSessionRequest(BaseModel):
    name: Optional[str] = None


@router_chat.post("/session", response_model=SessionResponse)
async def create_session(
    request: CreateSessionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
):
    """
    Create a new persistent Macro Assistant chat session for the current user.
    """
    name = (request.name or "").strip() or None
    session = ChartAgentSession(user_id=user.id, name=name)
    db.add(session)
    db.commit()
    db.refresh(session)
    return SessionResponse(
        session_id=session.id,
        name=session.name,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router_chat.get("/sessions", response_model=SessionsResponse)
async def list_sessions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    limit: int = 100,
):
    """
    List all Macro Assistant chat sessions for the current user, most recent first.
    """
    limit = min(max(limit, 1), 500)
    rows = (
        db.query(ChartAgentSession)
        .filter(ChartAgentSession.user_id == user.id)
        .order_by(desc(ChartAgentSession.updated_at))
        .limit(limit)
        .all()
    )
    return SessionsResponse(
        sessions=[
            SessionSummary(
                id=s.id,
                name=s.name,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
            for s in rows
        ]
    )


@router_chat.get("/session/{session_id}/messages", response_model=MessagesResponse)
async def get_session_messages(
    session_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_session),
    offset: int = 0,
    limit: int = 200,
):
    """List messages for the given session (session must belong to current user). Supports pagination."""
    limit = min(limit, 500)
    session = db.query(ChartAgentSession).filter(
        ChartAgentSession.id == session_id,
        ChartAgentSession.user_id == user.id,
    ).first()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    rows = (
        db.query(ChartAgentMessage)
        .filter(ChartAgentMessage.session_id == session_id)
        .order_by(ChartAgentMessage.created_at)
        .offset(offset)
        .limit(limit)
        .all()
    )
    return MessagesResponse(
        messages=[
            MessageItem(id=m.id, role=m.role, content=m.content, created_at=m.created_at)
            for m in rows
        ]
    )


def _get_llm_api_key(config) -> Optional[str]:
    """Chart agent LLM API key: CHART_AGENT_LLM_API_KEY or OPENAI_API_KEY. Strips whitespace and surrounding quotes."""
    source = "config"
    key = getattr(config, "chart_agent_llm", None) and getattr(config.chart_agent_llm, "api_key", None)
    if not key:
        source = "OPENAI_API_KEY env"
        key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    key = key.strip().strip('"').strip("'")
    if key:
        logger.debug("Chart agent API key loaded from {} ({}...{})", source, key[:8], key[-4:])
    return key if key else None


# Max series IDs per dynamic-chart request
MAX_SERIES_PER_CHART_REQUEST = 20


@router_chat.post("/chat", response_model=ChatResponse)
async def chart_agent_chat(
    request: ChatRequest,
    http_request: Request,
    config=Depends(get_config),
    user: Optional[User] = Depends(get_optional_current_user),
    db: Optional[Session] = Depends(get_db_session),
    _rate_limit: None = Depends(chart_agent_rate_limit(60)),
):
    """
    Chat with the LLM-based chart agent. Returns a natural-language reply and optional
    chartSpec. When session_id is provided (and user is authenticated), history is
    loaded from the DB (last 100 messages) and the exchange is persisted.
    """
    request_id = str(uuid.uuid4())
    logger.info("Chart agent chat request_id={}", request_id)
    message = request.message.strip()
    history: List[Dict[str, str]] = []

    if request.session_id is not None:
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Session persistence requires authentication. Log in and send session_id to save chat history.",
            )
        session = (
            db.query(ChartAgentSession)
            .filter(
                ChartAgentSession.id == request.session_id,
                ChartAgentSession.user_id == user.id,
            )
            .first()
        )
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")
        # Load most recent N messages from DB (descending, then reverse for chronological order)
        rows = (
            db.query(ChartAgentMessage)
            .filter(ChartAgentMessage.session_id == request.session_id)
            .order_by(desc(ChartAgentMessage.created_at))
            .limit(CHAT_CONTEXT_MESSAGE_LIMIT)
            .all()
        )
        rows.reverse()
        history = [{"role": m.role, "content": m.content} for m in rows]
        # Persist user message and touch session
        user_msg = ChartAgentMessage(session_id=request.session_id, role="user", content=message)
        db.add(user_msg)
        # Auto-name the session from the first user message if it has no name yet
        if not (session.name and session.name.strip()):
            snippet = message.strip().replace("\n", " ")
            if len(snippet) > 80:
                snippet = snippet[:77] + "..."
            if snippet:
                session.name = snippet
        session.updated_at = datetime.now(timezone.utc)
        db.commit()
    else:
        history = [{"role": m.role, "content": m.content} for m in (request.history or [])][-20:]

    api_key = _get_llm_api_key(config)
    if not api_key:
        _from_config = getattr(config, "chart_agent_llm", None) and getattr(config.chart_agent_llm, "api_key", None)
        logger.warning(
            "Chart agent: no API key. config.chart_agent_llm.api_key={}, OPENAI_API_KEY={}, CHART_AGENT_LLM_API_KEY={}",
            "set" if _from_config else "missing",
            "set" if os.getenv("OPENAI_API_KEY") else "missing",
            "set" if os.getenv("CHART_AGENT_LLM_API_KEY") else "missing",
        )
        raise HTTPException(
            status_code=503,
            detail="Chart agent requires an LLM API key. Set CHART_AGENT_LLM_API_KEY or OPENAI_API_KEY in .env and run the API from the project root so .env is loaded.",
        )

    llm_settings = getattr(config, "chart_agent_llm", None)
    model = getattr(llm_settings, "model", "gpt-4o-mini") if llm_settings else "gpt-4o-mini"
    base_url = getattr(llm_settings, "base_url", None) if llm_settings else None
    timeout = getattr(llm_settings, "timeout_seconds", 60.0) if llm_settings else 60.0

    use_tools = user is not None and db is not None
    tools_list = get_tools_for_request(message, user, db) if use_tools else []

    try:
        if use_tools and tools_list:
            reply, chart_specs_raw, suggested_follow_ups = chat_with_tools(
                message,
                history=history,
                api_key=api_key,
                model=model,
                base_url=base_url,
                timeout=timeout,
                config=config,
                user=user,
                db=db,
                execute_tool_fn=execute_tool,
                get_tools_fn=lambda: get_tools_for_request(message, user, db),
            )
        else:
            reply, chart_specs_raw, suggested_follow_ups = llm_chat(
                message,
                history=history,
                api_key=api_key,
                model=model,
                base_url=base_url,
                timeout=timeout,
            )
    except OpenAIAuthenticationError as e:
        logger.warning("Chart agent: invalid LLM API key ({}), request_id={}", e, request_id)
        raise HTTPException(
            status_code=401,
            detail="Invalid LLM API key. Check OPENAI_API_KEY or CHART_AGENT_LLM_API_KEY in .env and verify the key at https://platform.openai.com/account/api-keys",
        )
    except ModelMismatchError as e:
        logger.warning("Chart agent: model mismatch ({}), request_id={}", e, request_id)
        raise HTTPException(
            status_code=502,
            detail=f"Chart agent rejected response: {e}. The API returned a different model than requested (possible downgrade).",
        )
    except Exception as e:
        logger.exception("Chart agent LLM call failed: {}, request_id={}", e, request_id)
        raise HTTPException(
            status_code=502,
            detail=f"Chart agent request failed: {str(e)}. Check your API key and network.",
        )

    if request.session_id is not None and user is not None and db is not None:
        assistant_msg = ChartAgentMessage(
            session_id=request.session_id, role="assistant", content=reply
        )
        db.add(assistant_msg)
        db.commit()

    chart_specs: List[ChartSpecModel] = []
    if chart_specs_raw:
        for d in chart_specs_raw:
            try:
                spec = ChartSpecModel(
                    seriesIds=d.get("seriesIds") or [],
                    seriesNames=d.get("seriesNames"),
                    chartType=d.get("chartType") or "line",
                    title=d.get("title"),
                    dateRange=d.get("dateRange"),
                )
                if spec.seriesIds:
                    chart_specs.append(spec)
            except Exception as spec_err:
                logger.warning("Skipping malformed chart spec from LLM: {} — {}", d, spec_err)
                continue
    chart_spec = chart_specs[0] if chart_specs else None
    return ChatResponse(
        reply=reply,
        chartSpec=chart_spec,
        chartSpecs=chart_specs if chart_specs else None,
        suggestedFollowUps=suggested_follow_ups,
    )


@router_chart.post("/data", response_model=DynamicChartResponse)
async def dynamic_chart_data(
    request: DynamicChartRequest,
    http_request: Request,
    config=Depends(get_config),
    user: User = Depends(get_current_user),
    _rate_limit: None = Depends(dynamic_chart_rate_limit(120)),
):
    """
    Return time series data for the given chart spec (list of series IDs).
    Requires authentication. Series IDs must be in the catalog allowlist.
    Data is merged by date; missing dates for a series are omitted for that series.
    """
    request_id = str(uuid.uuid4())
    logger.info("Dynamic chart data request_id={}", request_id)
    spec = request.spec
    if not spec.seriesIds:
        return DynamicChartResponse(data=[])

    if len(spec.seriesIds) > MAX_SERIES_PER_CHART_REQUEST:
        raise HTTPException(
            status_code=400,
            detail={
                "message": f"Too many series; maximum {MAX_SERIES_PER_CHART_REQUEST} per request.",
                "max_series": MAX_SERIES_PER_CHART_REQUEST,
            },
        )
    allowed = get_allowed_series_ids()
    invalid_ids = [sid for sid in spec.seriesIds if sid not in allowed]
    if invalid_ids:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Invalid or disallowed series IDs. Use only series from the chart catalog.",
                "invalid_series_ids": invalid_ids,
            },
        )

    start_date = None
    end_date = None
    if spec.dateRange:
        if spec.dateRange.get("start"):
            try:
                start_date = datetime.fromisoformat(spec.dateRange["start"].replace("Z", "+00:00"))
            except ValueError:
                pass
        if spec.dateRange.get("end"):
            try:
                end_date = datetime.fromisoformat(spec.dateRange["end"].replace("Z", "+00:00"))
            except ValueError:
                pass
    if end_date is None:
        end_date = datetime.now(timezone.utc)
    if start_date is None:
        start_date = end_date - timedelta(days=365 * 10)

    # Fetch each series (one failure does not 500 the request)
    by_date: Dict[str, Dict[str, Any]] = {}
    failed_series_ids: List[str] = []
    for series_id in spec.seriesIds:
        try:
            rows = _fetch_series_data(
                series_id,
                start_date=start_date,
                end_date=end_date,
                database_settings=config.database,
            )
            for ts, value in rows:
                key = ts.date().isoformat() if hasattr(ts, "date") else str(ts)[:10]
                if key not in by_date:
                    by_date[key] = {"date": key}
                by_date[key][series_id] = value
        except Exception as e:
            logger.warning("Chart data fetch failed for series {}: {}", series_id, e)
            failed_series_ids.append(series_id)

    # Sort by date and return list
    sorted_dates = sorted(by_date.keys())
    data = [by_date[d] for d in sorted_dates]
    return DynamicChartResponse(
        data=data,
        failed_series_ids=failed_series_ids if failed_series_ids else None,
    )
