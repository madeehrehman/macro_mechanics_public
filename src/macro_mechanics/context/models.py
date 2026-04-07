"""Dataclasses and shared models for the context tape service."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass
class ContextFeedConfig:
    """Configuration describing an individual market data feed."""

    name: str
    symbol: str
    source: str = "ibkr"
    sec_type: str = "STK"
    exchange: Optional[str] = None
    currency: str = "USD"
    primary_exchange: Optional[str] = None
    interval_seconds: float = 1.0
    fields: List[str] = field(default_factory=lambda: ["last", "bid", "ask"])
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ContextSnapshotPayload:
    """Normalized snapshot ready for persistence."""

    feature_name: str
    symbol: str
    metric: str
    value: float
    source: str
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SignalEventPayload:
    """High-level representation of a live signal trigger."""

    signal_name: str
    ticker: str
    direction: Optional[str]
    regime: Optional[str]
    probability: Optional[float]
    expected_move: Optional[float]
    horizon_minutes: int
    option_contract: Optional[Dict[str, Any]] = None
    status: str = "shadow"
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class FREDSeriesConfig:
    """Configuration for a FRED macro series download."""

    series_id: str
    name: str
    frequency: Optional[str] = "d"
    units: Optional[str] = None
    transform: str | None = None
    seasonal_adjustment: str | None = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MacroSeriesPayload:
    """Normalized macro series observation suitable for DB persistence."""

    series_id: str
    series_name: str
    timestamp: datetime
    value: float
    source: str = "fred"
    units: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CBOESeriesConfig:
    """Configuration for a CBOE CSV series."""

    name: str
    instrument: str
    category: str
    history_url: str
    metadata: Dict[str, Any] = field(default_factory=dict)

