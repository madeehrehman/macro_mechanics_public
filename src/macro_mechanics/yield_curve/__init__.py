"""Yield Curve Analysis Module.

Provides comprehensive yield curve visualization and analysis:
- Dynamic yield curve snapshots with historical overlays
- Key spread monitoring (10Y-2Y, 10Y-3M) for recession signals
- Curve shape classification (Normal, Flat, Inverted)
- Historical surface data for 3D visualization
"""

from .data_provider import YieldCurveDataProvider
from .models import (
    YieldCurveSnapshot,
    SpreadData,
    CurveShape,
    YieldCurveAnalysis,
)

__all__ = [
    "YieldCurveDataProvider",
    "YieldCurveSnapshot",
    "SpreadData",
    "CurveShape",
    "YieldCurveAnalysis",
]

