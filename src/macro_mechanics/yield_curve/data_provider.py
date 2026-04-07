"""Data provider for Yield Curve analysis."""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from .models import (
    CurveShape,
    CurveShapeAnalysis,
    MATURITIES,
    SpreadData,
    SurfaceDataPoint,
    YieldCurveAnalysis,
    YieldCurveSnapshot,
    YieldPoint,
)

logger = logging.getLogger(__name__)


# FRED series ID to internal name mapping
FRED_SERIES_MAP = {
    "DGS3MO": "US_3M_YIELD",
    "DGS6MO": "US_6M_YIELD", 
    "DGS1": "US_1Y_YIELD",
    "DGS2": "US_2Y_YIELD",
    "DGS5": "US_5Y_YIELD",
    "DGS10": "US_10Y_YIELD",
    "DGS30": "US_30Y_YIELD",
    "T10Y2Y": "YC_SPREAD_10Y2Y",
    "T10Y3M": "YC_SPREAD_10Y3M",
}


class YieldCurveDataProvider:
    """Provides yield curve data from the database."""
    
    # Schema for marketdata tables
    SCHEMA = "capital_mechanics"
    
    def __init__(self, db: Session):
        self.db = db
    
    def _get_series_data(
        self,
        series_name: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Fetch time series data for a given series by name."""
        # Query directly by series_name (internal name like 'US_3M_YIELD')
        query = f"""
            SELECT timestamp, value 
            FROM {self.SCHEMA}.macro_series_values 
            WHERE series_name = :series_name
        """
        params = {"series_name": series_name}
        
        if start_date:
            query += " AND timestamp >= :start_date"
            params["start_date"] = start_date
        if end_date:
            query += " AND timestamp <= :end_date"
            params["end_date"] = end_date
            
        query += " ORDER BY timestamp"
        
        result = self.db.execute(text(query), params).fetchall()
        if not result:
            logger.warning(f"No data found for series: {series_name}")
            return pd.DataFrame()
            
        df = pd.DataFrame(result, columns=["timestamp", "value"])
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        return df
    
    def get_yield_curve_snapshot(
        self,
        target_date: Optional[datetime] = None,
    ) -> Optional[YieldCurveSnapshot]:
        """Get yield curve for a specific date (or most recent)."""
        if target_date is None:
            target_date = datetime.now()
            
        points = []
        
        for maturity in MATURITIES:
            series_name = FRED_SERIES_MAP.get(maturity["fred_series"])
            if not series_name:
                continue
                
            # Get the closest data point to target_date
            df = self._get_series_data(
                series_name,
                start_date=target_date - timedelta(days=7),
                end_date=target_date + timedelta(days=1),
            )
            
            if df.empty:
                continue
                
            # Find closest date
            df["date_diff"] = abs(df["timestamp"] - pd.Timestamp(target_date))
            closest = df.loc[df["date_diff"].idxmin()]
            
            points.append(YieldPoint(
                maturity=maturity["code"],
                maturity_months=maturity["months"],
                yield_value=float(closest["value"]),
            ))
            actual_date = closest["timestamp"].to_pydatetime()
        
        if not points:
            return None
            
        # Calculate spreads
        yield_10y = next((p.yield_value for p in points if p.maturity == "10Y"), None)
        yield_2y = next((p.yield_value for p in points if p.maturity == "2Y"), None)
        yield_3m = next((p.yield_value for p in points if p.maturity == "3M"), None)
        
        spread_10y_2y = yield_10y - yield_2y if yield_10y and yield_2y else None
        spread_10y_3m = yield_10y - yield_3m if yield_10y and yield_3m else None
        
        # Determine curve shape
        shape = self._classify_curve_shape(spread_10y_2y, spread_10y_3m)
        
        return YieldCurveSnapshot(
            date=actual_date if 'actual_date' in locals() else target_date,
            points=sorted(points, key=lambda p: p.maturity_months),
            spread_10y_2y=spread_10y_2y,
            spread_10y_3m=spread_10y_3m,
            shape=shape,
        )
    
    def _classify_curve_shape(
        self,
        spread_10y_2y: Optional[float],
        spread_10y_3m: Optional[float],
    ) -> CurveShape:
        """Classify yield curve shape based on spreads."""
        if spread_10y_2y is None or spread_10y_3m is None:
            return CurveShape.NORMAL
            
        # Both spreads negative = clearly inverted
        if spread_10y_2y < -0.1 and spread_10y_3m < -0.1:
            return CurveShape.INVERTED
            
        # Either spread negative = partially inverted (still concerning)
        if spread_10y_2y < 0 or spread_10y_3m < 0:
            return CurveShape.INVERTED
            
        # Spreads very small = flat
        if abs(spread_10y_2y) < 0.25 and abs(spread_10y_3m) < 0.25:
            return CurveShape.FLAT
            
        # Large positive spread = steep (recovery signal)
        if spread_10y_2y > 1.5 or spread_10y_3m > 2.0:
            return CurveShape.STEEP
            
        return CurveShape.NORMAL
    
    def get_spread_history(
        self,
        days_back: int = 365 * 5,
    ) -> List[SpreadData]:
        """Get historical spread data for charts."""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)
        
        # Get 10Y-2Y spread
        df_10y2y = self._get_series_data("YC_SPREAD_10Y2Y", start_date, end_date)
        
        # Get 10Y-3M spread (may need to calculate if not available)
        df_10y3m = self._get_series_data("YC_SPREAD_10Y3M", start_date, end_date)
        
        # If T10Y3M not available, calculate from individual yields
        if df_10y3m.empty:
            df_10y = self._get_series_data("US_10Y_YIELD", start_date, end_date)
            df_3m = self._get_series_data("US_3M_YIELD", start_date, end_date)
            
            if not df_10y.empty and not df_3m.empty:
                df_10y = df_10y.set_index("timestamp")
                df_3m = df_3m.set_index("timestamp")
                df_merged = df_10y.join(df_3m, lsuffix="_10y", rsuffix="_3m", how="inner")
                df_merged["value"] = df_merged["value_10y"] - df_merged["value_3m"]
                df_10y3m = df_merged.reset_index()[["timestamp", "value"]]
        
        # Merge spreads
        if df_10y2y.empty:
            return []
            
        df = df_10y2y.rename(columns={"value": "spread_10y_2y"})
        
        if not df_10y3m.empty:
            df_10y3m = df_10y3m.rename(columns={"value": "spread_10y_3m"})
            df = df.merge(df_10y3m, on="timestamp", how="outer")
        else:
            df["spread_10y_3m"] = None
            
        df = df.sort_values("timestamp").dropna(subset=["spread_10y_2y"])
        
        # Track inversion state
        result = []
        for _, row in df.iterrows():
            spread_2y = row.get("spread_10y_2y")
            spread_3m = row.get("spread_10y_3m")
            
            result.append(SpreadData(
                date=row["timestamp"].to_pydatetime(),
                spread_10y_2y=float(spread_2y) if pd.notna(spread_2y) else None,
                spread_10y_3m=float(spread_3m) if pd.notna(spread_3m) else None,
                is_inverted_10y_2y=spread_2y < 0 if pd.notna(spread_2y) else False,
                is_inverted_10y_3m=spread_3m < 0 if pd.notna(spread_3m) else False,
            ))
            
        return result
    
    def get_surface_data(
        self,
        days_back: int = 365 * 5,
        sample_frequency: str = "daily",
    ) -> List[SurfaceDataPoint]:
        """Get data for 3D surface/heatmap visualization."""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)
        
        result = []
        
        for maturity in MATURITIES:
            series_name = FRED_SERIES_MAP.get(maturity["fred_series"])
            if not series_name:
                continue
                
            df = self._get_series_data(series_name, start_date, end_date)
            
            if df.empty:
                continue
                
            # Sample data based on frequency
            df = df.set_index("timestamp")
            if sample_frequency == "daily":
                # Use daily data as-is (no resampling)
                df = df.dropna()
            elif sample_frequency == "weekly":
                df = df.resample("W").last().dropna()
            elif sample_frequency == "monthly":
                df = df.resample("M").last().dropna()
            else:
                # Default to daily if unknown frequency
                df = df.dropna()
                
            for timestamp, row in df.iterrows():
                result.append(SurfaceDataPoint(
                    date=timestamp.to_pydatetime(),
                    maturity_months=maturity["months"],
                    yield_value=float(row["value"]),
                ))
                
        return result
    
    def analyze_curve_shape(
        self,
        snapshot: YieldCurveSnapshot,
    ) -> CurveShapeAnalysis:
        """Detailed analysis of current curve shape."""
        spread_10y_2y = snapshot.spread_10y_2y or 0
        spread_10y_3m = snapshot.spread_10y_3m or 0
        
        # Calculate additional spreads
        yield_10y = snapshot.get_yield("10Y")
        yield_5y = snapshot.get_yield("5Y")
        yield_2y = snapshot.get_yield("2Y")
        
        spread_10y_5y = yield_10y - yield_5y if yield_10y and yield_5y else None
        spread_5y_2y = yield_5y - yield_2y if yield_5y and yield_2y else None
        
        # Determine signal and description
        shape = snapshot.shape
        
        if shape == CurveShape.INVERTED:
            inversion_depth = min(spread_10y_2y, spread_10y_3m)
            signal = "RECESSION WARNING"
            if inversion_depth < -0.5:
                description = "Deep inversion signals high recession probability within 12-18 months"
            else:
                description = "Curve inversion typically precedes recession by 12-18 months"
        elif shape == CurveShape.FLAT:
            signal = "TRANSITION ZONE"
            description = "Flat curve suggests economic uncertainty and potential policy pivot"
            inversion_depth = None
        elif shape == CurveShape.STEEP:
            signal = "RECOVERY MODE"
            description = "Steep curve indicates economic expansion expectations"
            inversion_depth = None
        else:
            signal = "NORMAL"
            description = "Healthy upward-sloping curve reflects growth expectations"
            inversion_depth = None
            
        # Calculate confidence based on spread magnitudes
        if shape == CurveShape.INVERTED:
            confidence = min(1.0, abs(min(spread_10y_2y, spread_10y_3m)) / 1.0)
        elif shape == CurveShape.FLAT:
            confidence = 1.0 - (abs(spread_10y_2y) + abs(spread_10y_3m)) / 1.0
        else:
            confidence = min(1.0, (spread_10y_2y + spread_10y_3m) / 3.0)
            
        return CurveShapeAnalysis(
            shape=shape,
            confidence=max(0, min(1, confidence)),
            spread_10y_2y=spread_10y_2y,
            spread_10y_3m=spread_10y_3m,
            spread_10y_5y=spread_10y_5y,
            spread_5y_2y=spread_5y_2y,
            inversion_depth=inversion_depth,
            signal=signal,
            description=description,
        )
    
    def get_full_analysis(
        self,
        spread_history_days: int = 365 * 5,
        surface_days: int = 365 * 5,  # Match spread history for consistency
    ) -> YieldCurveAnalysis:
        """Get complete yield curve analysis package."""
        now = datetime.now()
        
        # Get snapshots
        current = self.get_yield_curve_snapshot(now)
        one_month_ago = self.get_yield_curve_snapshot(now - timedelta(days=30))
        one_year_ago = self.get_yield_curve_snapshot(now - timedelta(days=365))
        
        if not current:
            logger.error("Could not get current yield curve snapshot")
            return YieldCurveAnalysis(
                as_of=now,
                current=YieldCurveSnapshot(date=now, points=[]),
            )
            
        # Shape analysis
        shape_analysis = self.analyze_curve_shape(current)
        
        # Historical spreads
        spread_history = self.get_spread_history(spread_history_days)
        
        # Surface data (using daily frequency for maximum granularity)
        surface_data = self.get_surface_data(surface_days, sample_frequency="daily")
        
        # Calculate recession probability based on inversion
        recession_prob = self._calculate_recession_probability(
            current, spread_history
        )
        
        return YieldCurveAnalysis(
            as_of=now,
            current=current,
            one_month_ago=one_month_ago,
            one_year_ago=one_year_ago,
            shape_analysis=shape_analysis,
            spread_history=spread_history,
            surface_data=surface_data,
            recession_probability=recession_prob,
            data_points={
                "spread_history": len(spread_history),
                "surface_points": len(surface_data),
            },
        )
    
    def _calculate_recession_probability(
        self,
        current: YieldCurveSnapshot,
        history: List[SpreadData],
    ) -> float:
        """
        Calculate recession probability based on yield curve signals.
        
        Based on Federal Reserve research:
        - 10Y-3M inversion has ~70% accuracy for recession within 18 months
        - Duration and depth of inversion increase probability
        """
        if not current.spread_10y_3m:
            return 0.0
            
        base_prob = 0.15  # Background recession probability
        
        # Check for current inversion
        if current.spread_10y_3m < 0:
            base_prob += 0.35  # Inversion adds significant risk
            
            # Depth matters
            if current.spread_10y_3m < -0.5:
                base_prob += 0.15
            if current.spread_10y_3m < -1.0:
                base_prob += 0.10
                
        # Check for recent un-inversion (often precedes recession)
        if history:
            recent = history[-90:]  # Last 90 days
            was_inverted = any(s.is_inverted_10y_3m for s in recent[:60])
            now_positive = current.spread_10y_3m > 0
            
            if was_inverted and now_positive:
                # Un-inversion is often the final signal
                base_prob += 0.20
                
        return min(0.95, base_prob)

