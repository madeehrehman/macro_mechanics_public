"""Simple in-memory rate limiter for chart agent endpoints. Key by user_id or client IP."""

from __future__ import annotations

import time
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request

from macro_mechanics.api.dependencies import get_current_user, get_optional_current_user

_store: dict[tuple[str, str], tuple[int, int]] = {}  # (key, endpoint) -> (window_start_ts, count)
_WINDOW_SEC = 60


def _window_ts() -> int:
    return int(time.time() // _WINDOW_SEC)


def _check_limit(key: str, endpoint: str, limit: int) -> None:
    now_ts = _window_ts()
    store_key = (key, endpoint)
    if store_key not in _store:
        _store[store_key] = (now_ts, 0)
    window_start, count = _store[store_key]
    if now_ts != window_start:
        window_start, count = now_ts, 0
        _store[store_key] = (window_start, count)
    count += 1
    _store[store_key] = (window_start, count)
    if count > limit:
        raise HTTPException(
            status_code=429,
            detail={"message": "Too many requests. Please try again in a minute.", "retry_after": 60},
            headers={"Retry-After": "60"},
        )


def chart_agent_rate_limit(limit_per_minute: int = 60):
    """Dependency: rate limit by user id or client IP. Use for POST /chart-agent/chat."""

    def _dep(request: Request, user: Optional[Any] = Depends(get_optional_current_user)) -> None:
        user_id = getattr(user, "id", None) if user is not None else None
        key = str(user_id) if user_id is not None else (request.client.host if request.client else "unknown")
        _check_limit(key, "chat", limit_per_minute)

    return _dep


def dynamic_chart_rate_limit(limit_per_minute: int = 120):
    """Dependency: rate limit by user id. Use for POST /dynamic-chart/data (auth required)."""

    def _dep(request: Request, user: Any = Depends(get_current_user)) -> None:
        user_id = getattr(user, "id", None) if user is not None else None
        key = str(user_id) if user_id is not None else (request.client.host if request.client else "unknown")
        _check_limit(key, "dynamic-chart", limit_per_minute)

    return _dep
