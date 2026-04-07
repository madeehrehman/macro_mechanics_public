"""Data models for the Money Supply Intelligence Module."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class MoneySupplyKPIs:
    """Key Performance Indicators for money supply."""
    
    timestamp: datetime
    
    # M2 Metrics
    m2_current: float  # Current M2 in billions
    m2_yoy_pct: Optional[float]  # Year-over-year percentage change
    
    # M2 Velocity
    m2_velocity: Optional[float]  # Current M2 velocity
    
    # Liquidity Impulse
    liquidity_impulse: Optional[float]  # M2 YoY % - CPI YoY %
    
    # M2 Growth Status
    m2_growth_status: str  # "expansionary", "restrictive", or "neutral"
    
    # Net Liquidity
    net_liquidity: Optional[float]  # Fed Assets - TGA - RRP (billions)
    
    # Money Multiplier
    money_multiplier: Optional[float]  # M2 / Monetary Base
    
    # Fed Funds Rate
    fed_funds_rate: Optional[float]  # Current effective Fed funds rate


@dataclass
class ChartDataPoint:
    """Generic chart data point for time series."""
    
    date: str  # ISO format date string
    timestamp: datetime
    values: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MoneySupplyAnalysis:
    """Complete money supply analysis result."""
    
    as_of: datetime
    
    # Current KPIs
    kpis: MoneySupplyKPIs
    
    # Historical series for charts
    m2_history: List[ChartDataPoint] = field(default_factory=list)
    m2_velocity_history: List[ChartDataPoint] = field(default_factory=list)
    net_liquidity_history: List[ChartDataPoint] = field(default_factory=list)
    money_multiplier_history: List[ChartDataPoint] = field(default_factory=list)
    fed_funds_history: List[ChartDataPoint] = field(default_factory=list)
    spy_history: List[ChartDataPoint] = field(default_factory=list)
    
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MoneySupplySummary:
    """Market intelligence summary for alerting."""
    
    timestamp: datetime
    
    # Primary signals
    m2_growth_status: str  # "expansionary", "restrictive", or "neutral"
    liquidity_regime: str  # "expansionary" or "restrictive" based on impulse
    
    # Detail metrics
    m2_yoy_pct: Optional[float]
    liquidity_impulse: Optional[float]
    net_liquidity: Optional[float]
    money_multiplier: Optional[float]
    
    # Warning flags
    warnings: List[str] = field(default_factory=list)
    
    def to_json(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        return {
            "m2_growth_status": self.m2_growth_status,
            "liquidity_regime": self.liquidity_regime,
            "timestamp": self.timestamp.isoformat(),
            "details": {
                "m2_yoy_pct": round(self.m2_yoy_pct, 2) if self.m2_yoy_pct else None,
                "liquidity_impulse": round(self.liquidity_impulse, 2) if self.liquidity_impulse else None,
                "net_liquidity": round(self.net_liquidity, 2) if self.net_liquidity else None,
                "money_multiplier": round(self.money_multiplier, 2) if self.money_multiplier else None,
            },
            "warnings": self.warnings,
        }
