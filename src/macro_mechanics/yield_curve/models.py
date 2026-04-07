"""Data models for Yield Curve analysis."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional


class CurveShape(str, Enum):
    """Classification of yield curve shape."""
    NORMAL = "NORMAL"           # Long rates > Short rates (healthy economy)
    FLAT = "FLAT"               # Long rates ≈ Short rates (uncertainty)
    INVERTED = "INVERTED"       # Short rates > Long rates (recession signal)
    STEEP = "STEEP"             # Unusually wide spread (recovery signal)


@dataclass
class YieldPoint:
    """Single point on the yield curve."""
    maturity: str               # e.g., "3M", "2Y", "10Y"
    maturity_months: int        # Numeric months (3, 24, 120)
    yield_value: float          # Yield in percentage
    
    
@dataclass
class YieldCurveSnapshot:
    """Complete yield curve at a point in time."""
    date: datetime
    points: List[YieldPoint]
    
    # Pre-calculated metrics
    spread_10y_2y: Optional[float] = None
    spread_10y_3m: Optional[float] = None
    shape: CurveShape = CurveShape.NORMAL
    
    def get_yield(self, maturity: str) -> Optional[float]:
        """Get yield for a specific maturity."""
        for point in self.points:
            if point.maturity == maturity:
                return point.yield_value
        return None


@dataclass
class SpreadData:
    """Historical spread data for recession monitoring."""
    date: datetime
    spread_10y_2y: Optional[float] = None
    spread_10y_3m: Optional[float] = None
    
    # Classification
    is_inverted_10y_2y: bool = False
    is_inverted_10y_3m: bool = False
    
    # Days since last inversion/un-inversion
    days_inverted_10y_2y: Optional[int] = None
    days_inverted_10y_3m: Optional[int] = None


@dataclass  
class CurveShapeAnalysis:
    """Analysis of current curve shape and implications."""
    shape: CurveShape
    confidence: float           # 0-1 confidence in classification
    
    # Key spreads
    spread_10y_2y: float
    spread_10y_3m: float
    spread_10y_5y: Optional[float] = None
    spread_5y_2y: Optional[float] = None
    
    # Inversion details
    inversion_depth: Optional[float] = None     # How negative is the spread
    inversion_duration_days: Optional[int] = None
    
    # Historical context
    percentile_vs_history: Optional[float] = None
    
    # Narrative
    signal: str = ""            # e.g., "RECESSION WARNING", "RECOVERY SIGNAL"
    description: str = ""


@dataclass
class SurfaceDataPoint:
    """Single point for 3D surface visualization."""
    date: datetime
    maturity_months: int
    yield_value: float


@dataclass
class YieldCurveAnalysis:
    """Complete yield curve analysis package."""
    as_of: datetime
    
    # Current snapshot with overlays
    current: YieldCurveSnapshot
    one_month_ago: Optional[YieldCurveSnapshot] = None
    one_year_ago: Optional[YieldCurveSnapshot] = None
    
    # Shape analysis
    shape_analysis: Optional[CurveShapeAnalysis] = None
    
    # Historical spreads for charts
    spread_history: List[SpreadData] = field(default_factory=list)
    
    # Surface data for 3D/heatmap
    surface_data: List[SurfaceDataPoint] = field(default_factory=list)
    
    # Recession indicators
    recession_probability: Optional[float] = None
    
    # Metadata
    data_points: Dict[str, int] = field(default_factory=dict)


# Maturity configuration
MATURITIES = [
    {"code": "3M", "fred_series": "DGS3MO", "months": 3, "label": "3 Month"},
    {"code": "6M", "fred_series": "DGS6MO", "months": 6, "label": "6 Month"},
    {"code": "1Y", "fred_series": "DGS1", "months": 12, "label": "1 Year"},
    {"code": "2Y", "fred_series": "DGS2", "months": 24, "label": "2 Year"},
    {"code": "5Y", "fred_series": "DGS5", "months": 60, "label": "5 Year"},
    {"code": "10Y", "fred_series": "DGS10", "months": 120, "label": "10 Year"},
    {"code": "30Y", "fred_series": "DGS30", "months": 360, "label": "30 Year"},
]

# Spread configuration
SPREADS = {
    "10Y-2Y": {"long": "DGS10", "short": "DGS2", "fred_series": "T10Y2Y"},
    "10Y-3M": {"long": "DGS10", "short": "DGS3MO", "fred_series": "T10Y3M"},
}

