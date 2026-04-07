"""Liquidity data provider using free public data sources.

Fetches Treasury market liquidity indicators from:
- Yahoo Finance: MOVE index, Treasury ETF volumes, VIX
- FRED: Financial stress indices, spreads
- Treasury.gov: Auction bid-to-cover ratios (future enhancement)

This module replaces the IBKR-based provider to enable public deployment
without commercial data licensing restrictions.

Persistence: Snapshots can be saved to PostgreSQL for historical analysis.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, TYPE_CHECKING

import pandas as pd
import yfinance as yf
from loguru import logger

if TYPE_CHECKING:
    from macro_mechanics.config import DatabaseSettings


@dataclass
class LiquidityMetrics:
    """Current Treasury market liquidity metrics."""
    
    # MOVE Index (bond volatility)
    move_index: Optional[float] = None
    move_percentile_90d: Optional[float] = None
    move_change_1d: Optional[float] = None
    
    # Treasury ETF data
    tlt_price: Optional[float] = None
    tlt_volume: Optional[int] = None
    tlt_avg_volume_20d: Optional[float] = None
    tlt_volume_ratio: Optional[float] = None  # Current / 20d avg
    tlt_change_1d: Optional[float] = None  # Daily % change
    
    ief_price: Optional[float] = None
    ief_volume: Optional[int] = None
    ief_volume_ratio: Optional[float] = None
    ief_change_1d: Optional[float] = None  # Daily % change
    
    shy_price: Optional[float] = None
    shy_volume: Optional[int] = None
    shy_volume_ratio: Optional[float] = None
    shy_change_1d: Optional[float] = None  # Daily % change
    
    # VIX (equity volatility for cross-asset context)
    vix: Optional[float] = None
    vix_percentile_90d: Optional[float] = None
    
    # Composite scores
    liquidity_health_score: Optional[float] = None  # 0-100, higher = better liquidity
    liquidity_status: str = "unknown"  # flowing, normal, tight, stressed
    
    # Metadata
    timestamp: Optional[datetime] = None
    data_source: str = "yfinance"


@dataclass
class LiquidityHistoryPoint:
    """Historical liquidity data point for charting."""
    
    date: str
    move_index: Optional[float] = None
    tlt_volume: Optional[int] = None
    tlt_volume_ratio: Optional[float] = None
    vix: Optional[float] = None
    liquidity_score: Optional[float] = None


class LiquidityDataProvider:
    """Provides Treasury market liquidity data using free public sources."""

    # Treasury ETFs for liquidity proxy
    TREASURY_ETFS = {
        "TLT": {"name": "20+ Year Treasury Bond ETF", "tenor": 20},
        "IEF": {"name": "7-10 Year Treasury Bond ETF", "tenor": 10},
        "SHY": {"name": "1-3 Year Treasury Bond ETF", "tenor": 2},
    }

    # Volatility indices
    VOL_INDICES = {
        "^MOVE": {"name": "MOVE Index", "description": "Bond market volatility"},
        "^VIX": {"name": "VIX Index", "description": "Equity market volatility"},
    }

    def __init__(self, db_settings: Optional["DatabaseSettings"] = None):
        """
        Initialize provider.
        
        Args:
            db_settings: Optional database settings for persistence.
                        If provided, snapshots will be saved to PostgreSQL.
        """
        self.db_settings = db_settings
        self._storage = None

    @property
    def storage(self):
        """Lazy-load storage helper."""
        if self._storage is None and self.db_settings is not None:
            from macro_mechanics.context.storage import ContextStorage
            self._storage = ContextStorage(self.db_settings)
        return self._storage

    def get_current_metrics(self) -> LiquidityMetrics:
        """
        Get current Treasury market liquidity metrics.
        
        Returns:
            LiquidityMetrics with current data from yfinance
        """
        metrics = LiquidityMetrics(timestamp=datetime.now(timezone.utc))
        
        try:
            # Fetch MOVE index
            move_data = self._fetch_index_data("^MOVE", days=90)
            if move_data is not None and len(move_data) > 0:
                metrics.move_index = float(move_data['Close'].iloc[-1])
                metrics.move_percentile_90d = self._calculate_percentile(move_data['Close'])
                if len(move_data) >= 2:
                    metrics.move_change_1d = float(
                        (move_data['Close'].iloc[-1] - move_data['Close'].iloc[-2]) 
                        / move_data['Close'].iloc[-2] * 100
                    )
            
            # Fetch VIX
            vix_data = self._fetch_index_data("^VIX", days=90)
            if vix_data is not None and len(vix_data) > 0:
                metrics.vix = float(vix_data['Close'].iloc[-1])
                metrics.vix_percentile_90d = self._calculate_percentile(vix_data['Close'])
            
            # Fetch Treasury ETF data
            for symbol, info in self.TREASURY_ETFS.items():
                etf_data = self._fetch_etf_data(symbol, days=30)
                if etf_data is not None and len(etf_data) > 0:
                    price = float(etf_data['Close'].iloc[-1])
                    volume = int(etf_data['Volume'].iloc[-1])
                    avg_volume_20d = float(etf_data['Volume'].tail(20).mean())
                    volume_ratio = volume / avg_volume_20d if avg_volume_20d > 0 else 1.0
                    
                    # Calculate daily change
                    daily_change = None
                    if len(etf_data) >= 2:
                        prev_close = float(etf_data['Close'].iloc[-2])
                        if prev_close > 0:
                            daily_change = ((price - prev_close) / prev_close) * 100
                    
                    if symbol == "TLT":
                        metrics.tlt_price = price
                        metrics.tlt_volume = volume
                        metrics.tlt_avg_volume_20d = avg_volume_20d
                        metrics.tlt_volume_ratio = volume_ratio
                        metrics.tlt_change_1d = daily_change
                    elif symbol == "IEF":
                        metrics.ief_price = price
                        metrics.ief_volume = volume
                        metrics.ief_volume_ratio = volume_ratio
                        metrics.ief_change_1d = daily_change
                    elif symbol == "SHY":
                        metrics.shy_price = price
                        metrics.shy_volume = volume
                        metrics.shy_volume_ratio = volume_ratio
                        metrics.shy_change_1d = daily_change
            
            # Calculate composite liquidity health score
            metrics.liquidity_health_score = self._calculate_liquidity_score(metrics)
            metrics.liquidity_status = self._determine_liquidity_status(metrics)
            
        except Exception as e:
            logger.error(f"Error fetching liquidity metrics: {e}")
        
        return metrics

    def get_liquidity_history(self, days: int = 365) -> List[LiquidityHistoryPoint]:
        """
        Get historical liquidity data for charting.
        
        Args:
            days: Number of days of history to fetch
            
        Returns:
            List of LiquidityHistoryPoint for charting
        """
        history = []
        
        try:
            # Fetch historical data
            move_data = self._fetch_index_data("^MOVE", days=days)
            vix_data = self._fetch_index_data("^VIX", days=days)
            tlt_data = self._fetch_etf_data("TLT", days=days)
            
            if move_data is None or len(move_data) == 0:
                logger.warning("No MOVE data available for history")
                return history
            
            # Calculate rolling 20-day average volume for TLT
            if tlt_data is not None and len(tlt_data) > 0:
                tlt_data['AvgVolume20d'] = tlt_data['Volume'].rolling(20).mean()
                tlt_data['VolumeRatio'] = tlt_data['Volume'] / tlt_data['AvgVolume20d']
            
            # Merge all data on date
            dates = move_data.index
            
            for date in dates:
                date_str = date.strftime("%Y-%m-%d")
                
                move_val = float(move_data.loc[date, 'Close']) if date in move_data.index else None
                
                vix_val = None
                if vix_data is not None and date in vix_data.index:
                    vix_val = float(vix_data.loc[date, 'Close'])
                
                tlt_vol = None
                tlt_vol_ratio = None
                if tlt_data is not None and date in tlt_data.index:
                    tlt_vol = int(tlt_data.loc[date, 'Volume'])
                    if pd.notna(tlt_data.loc[date, 'VolumeRatio']):
                        tlt_vol_ratio = float(tlt_data.loc[date, 'VolumeRatio'])
                
                # Calculate simple liquidity score for historical point
                score = self._calculate_historical_score(move_val, vix_val, tlt_vol_ratio)
                
                history.append(LiquidityHistoryPoint(
                    date=date_str,
                    move_index=move_val,
                    tlt_volume=tlt_vol,
                    tlt_volume_ratio=tlt_vol_ratio,
                    vix=vix_val,
                    liquidity_score=score,
                ))
            
        except Exception as e:
            logger.error(f"Error fetching liquidity history: {e}")
        
        return history

    def get_liquidity_summary(self, persist: bool = False) -> Dict:
        """
        Get comprehensive liquidity summary (replaces IBKR version).
        
        Args:
            persist: If True and db_settings provided, save snapshot to database
        
        Returns:
            Dict with:
            - current_metrics: Current liquidity readings
            - etf_data: Treasury ETF prices and volumes
            - vol_indices: MOVE and VIX readings
            - liquidity_score: Composite health score (0-100)
            - liquidity_status: Status string
            - timestamp: ISO timestamp
        """
        metrics = self.get_current_metrics()
        
        summary = {
            "current_metrics": {
                "move_index": metrics.move_index,
                "move_percentile_90d": metrics.move_percentile_90d,
                "move_change_1d": round(metrics.move_change_1d, 2) if metrics.move_change_1d else None,
                "vix": metrics.vix,
                "vix_percentile_90d": metrics.vix_percentile_90d,
            },
            "etf_data": {
                "TLT": {
                    "name": "20+ Year Treasury Bond ETF",
                    "price": metrics.tlt_price,
                    "volume": metrics.tlt_volume,
                    "avg_volume_20d": round(metrics.tlt_avg_volume_20d, 0) if metrics.tlt_avg_volume_20d else None,
                    "volume_ratio": round(metrics.tlt_volume_ratio, 2) if metrics.tlt_volume_ratio else None,
                    "daily_change": round(metrics.tlt_change_1d, 2) if metrics.tlt_change_1d is not None else None,
                },
                "IEF": {
                    "name": "7-10 Year Treasury Bond ETF",
                    "price": metrics.ief_price,
                    "volume": metrics.ief_volume,
                    "volume_ratio": round(metrics.ief_volume_ratio, 2) if metrics.ief_volume_ratio else None,
                    "daily_change": round(metrics.ief_change_1d, 2) if metrics.ief_change_1d is not None else None,
                },
                "SHY": {
                    "name": "1-3 Year Treasury Bond ETF",
                    "price": metrics.shy_price,
                    "volume": metrics.shy_volume,
                    "volume_ratio": round(metrics.shy_volume_ratio, 2) if metrics.shy_volume_ratio else None,
                    "daily_change": round(metrics.shy_change_1d, 2) if metrics.shy_change_1d is not None else None,
                },
            },
            "liquidity_score": metrics.liquidity_health_score,
            "liquidity_status": metrics.liquidity_status,
            "timestamp": metrics.timestamp.isoformat() if metrics.timestamp else None,
            "data_source": "yfinance (free, delayed 15-20 min)",
        }
        
        # Persist to database if requested
        if persist and self.storage is not None:
            try:
                self.persist_liquidity_snapshot(metrics)
                summary["persisted"] = True
            except Exception as e:
                logger.error(f"Failed to persist liquidity snapshot: {e}")
                summary["persisted"] = False
                summary["persist_error"] = str(e)
        
        return summary

    def persist_liquidity_snapshot(self, metrics: LiquidityMetrics) -> int:
        """
        Persist liquidity metrics to database.
        
        Args:
            metrics: LiquidityMetrics to persist
        
        Returns:
            Number of records persisted
        """
        if self.storage is None:
            logger.warning("No database settings - cannot persist liquidity snapshot")
            return 0
        
        timestamp = metrics.timestamp or datetime.now(timezone.utc)
        
        # Build ETF spread data (using volume ratio as liquidity proxy)
        etf_spreads = {}
        
        for symbol, info in self.TREASURY_ETFS.items():
            if symbol == "TLT" and metrics.tlt_price is not None:
                etf_spreads[symbol] = {
                    "name": info["name"],
                    "tenor": info["tenor"],
                    "price": metrics.tlt_price,
                    "volume": metrics.tlt_volume,
                    "volume_ratio": metrics.tlt_volume_ratio,
                    # Estimate spread from volume ratio (higher volume = tighter spread)
                    "spread_bps": self._estimate_spread_from_volume(metrics.tlt_volume_ratio),
                }
            elif symbol == "IEF" and metrics.ief_price is not None:
                etf_spreads[symbol] = {
                    "name": info["name"],
                    "tenor": info["tenor"],
                    "price": metrics.ief_price,
                    "volume": metrics.ief_volume,
                    "volume_ratio": metrics.ief_volume_ratio,
                    "spread_bps": self._estimate_spread_from_volume(metrics.ief_volume_ratio),
                }
            elif symbol == "SHY" and metrics.shy_price is not None:
                etf_spreads[symbol] = {
                    "name": info["name"],
                    "tenor": info["tenor"],
                    "price": metrics.shy_price,
                    "volume": metrics.shy_volume,
                    "volume_ratio": metrics.shy_volume_ratio,
                    "spread_bps": self._estimate_spread_from_volume(metrics.shy_volume_ratio),
                }
        
        # Build vol index data (as pseudo "futures" for the spread table)
        vol_data = {}
        if metrics.move_index is not None:
            vol_data["MOVE"] = {
                "name": "MOVE Bond Vol Index",
                "tenor": None,
                "last": metrics.move_index,
                "percentile_90d": metrics.move_percentile_90d,
                "change_1d": metrics.move_change_1d,
                "spread_bps": None,  # Vol index, not spread
            }
        if metrics.vix is not None:
            vol_data["VIX"] = {
                "name": "VIX Equity Vol Index",
                "tenor": None,
                "last": metrics.vix,
                "percentile_90d": metrics.vix_percentile_90d,
                "spread_bps": None,
            }
        
        # Persist using the storage helper
        return self.storage.persist_treasury_liquidity_summary(
            timestamp=timestamp,
            futures_spreads=vol_data,  # Use vol indices as "futures" equivalent
            etf_spreads=etf_spreads,
            liquidity_status=metrics.liquidity_status,
        )

    def _estimate_spread_from_volume(self, volume_ratio: Optional[float]) -> Optional[float]:
        """
        Estimate bid-ask spread from volume ratio.
        
        Higher volume typically correlates with tighter spreads.
        This is a rough approximation for when we don't have live quotes.
        
        Args:
            volume_ratio: Current volume / 20-day average volume
        
        Returns:
            Estimated spread in basis points
        """
        if volume_ratio is None:
            return None
        
        # Base spread assumption: 1-2 bps for liquid Treasury ETFs
        # Adjust based on volume: higher volume = tighter spread
        if volume_ratio >= 2.0:
            return 0.5  # Very high volume = very tight
        elif volume_ratio >= 1.5:
            return 1.0
        elif volume_ratio >= 1.0:
            return 1.5
        elif volume_ratio >= 0.7:
            return 2.0
        else:
            return 3.0  # Low volume = wider spread

    def get_historical_liquidity_from_db(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 1000,
    ) -> List[Dict]:
        """
        Retrieve historical liquidity data from database.
        
        Args:
            start_date: Start of date range
            end_date: End of date range
            limit: Maximum records
        
        Returns:
            List of historical liquidity summaries
        """
        if self.storage is None:
            logger.warning("No database settings - cannot retrieve historical data")
            return []
        
        return self.storage.get_treasury_liquidity_history(
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )

    def _fetch_index_data(self, symbol: str, days: int = 90) -> Optional[pd.DataFrame]:
        """Fetch index data from yfinance."""
        try:
            ticker = yf.Ticker(symbol)
            end_date = datetime.now()
            start_date = end_date - timedelta(days=days)
            data = ticker.history(start=start_date, end=end_date)
            if data.empty:
                logger.warning(f"No data returned for {symbol}")
                return None
            return data
        except Exception as e:
            logger.warning(f"Failed to fetch {symbol}: {e}")
            return None

    def _fetch_etf_data(self, symbol: str, days: int = 30) -> Optional[pd.DataFrame]:
        """Fetch ETF data from yfinance."""
        try:
            ticker = yf.Ticker(symbol)
            end_date = datetime.now()
            start_date = end_date - timedelta(days=days)
            data = ticker.history(start=start_date, end=end_date)
            if data.empty:
                logger.warning(f"No data returned for {symbol}")
                return None
            return data
        except Exception as e:
            logger.warning(f"Failed to fetch {symbol}: {e}")
            return None

    def _calculate_percentile(self, series: pd.Series) -> float:
        """Calculate percentile of current value vs history."""
        if len(series) == 0:
            return 50.0
        current = series.iloc[-1]
        percentile = (series < current).sum() / len(series) * 100
        return round(percentile, 1)

    def _calculate_liquidity_score(self, metrics: LiquidityMetrics) -> float:
        """
        Calculate composite liquidity health score (0-100).
        
        Higher score = better liquidity conditions.
        
        Components:
        - MOVE Index (40%): Lower = better liquidity
        - TLT Volume Ratio (30%): Higher = more activity (can be stress or opportunity)
        - VIX (20%): Lower = calmer markets
        - Cross-asset divergence (10%): MOVE/VIX ratio
        """
        score = 50.0  # Start at neutral
        weights_applied = 0.0
        
        # MOVE Index component (40% weight)
        # MOVE < 80 = excellent, 80-100 = normal, 100-120 = elevated, > 120 = stressed
        if metrics.move_index is not None:
            if metrics.move_index < 80:
                move_score = 100
            elif metrics.move_index < 100:
                move_score = 100 - (metrics.move_index - 80) * 2.5  # 100 -> 50
            elif metrics.move_index < 120:
                move_score = 50 - (metrics.move_index - 100) * 2  # 50 -> 10
            else:
                move_score = max(0, 10 - (metrics.move_index - 120) * 0.5)
            
            score = score * (1 - 0.4) + move_score * 0.4
            weights_applied += 0.4
        
        # TLT Volume Ratio component (30% weight)
        # Normal volume (0.8-1.2x) = good, extreme volume can indicate stress
        if metrics.tlt_volume_ratio is not None:
            if 0.8 <= metrics.tlt_volume_ratio <= 1.5:
                vol_score = 80  # Normal range = healthy
            elif metrics.tlt_volume_ratio < 0.8:
                vol_score = 60  # Low volume = less liquidity
            elif metrics.tlt_volume_ratio <= 2.0:
                vol_score = 70  # Elevated but not extreme
            else:
                vol_score = 50  # Very high volume = potential stress
            
            if weights_applied > 0:
                remaining = 1 - weights_applied
                score = score * (remaining / (remaining + 0.3)) + vol_score * (0.3 / (remaining + 0.3))
            else:
                score = vol_score
            weights_applied += 0.3
        
        # VIX component (20% weight)
        if metrics.vix is not None:
            if metrics.vix < 15:
                vix_score = 90
            elif metrics.vix < 20:
                vix_score = 80
            elif metrics.vix < 25:
                vix_score = 60
            elif metrics.vix < 30:
                vix_score = 40
            else:
                vix_score = max(0, 40 - (metrics.vix - 30) * 2)
            
            if weights_applied > 0:
                remaining = 1 - weights_applied
                score = score * (remaining / (remaining + 0.2)) + vix_score * (0.2 / (remaining + 0.2))
            else:
                score = vix_score
            weights_applied += 0.2
        
        # MOVE/VIX divergence component (10% weight)
        # Typically MOVE and VIX move together; divergence can signal dislocations
        if metrics.move_index is not None and metrics.vix is not None and metrics.vix > 0:
            move_vix_ratio = metrics.move_index / metrics.vix
            # Normal ratio is around 4-6
            if 3.5 <= move_vix_ratio <= 7:
                divergence_score = 80  # Normal relationship
            else:
                divergence_score = 50  # Unusual divergence
            
            if weights_applied > 0:
                remaining = 1 - weights_applied
                score = score * (remaining / (remaining + 0.1)) + divergence_score * (0.1 / (remaining + 0.1))
        
        return round(max(0, min(100, score)), 1)

    def _calculate_historical_score(
        self, 
        move: Optional[float], 
        vix: Optional[float], 
        tlt_vol_ratio: Optional[float]
    ) -> Optional[float]:
        """Calculate simplified liquidity score for historical data point."""
        if move is None:
            return None
        
        # Simplified scoring for historical points
        score = 50.0
        
        # MOVE component
        if move < 80:
            score += 30
        elif move < 100:
            score += 15
        elif move < 120:
            score -= 10
        else:
            score -= 25
        
        # VIX component
        if vix is not None:
            if vix < 20:
                score += 15
            elif vix < 30:
                score += 5
            else:
                score -= 15
        
        return round(max(0, min(100, score)), 1)

    def _determine_liquidity_status(self, metrics: LiquidityMetrics) -> str:
        """Determine liquidity status from metrics."""
        score = metrics.liquidity_health_score
        
        if score is None:
            return "unknown"
        elif score >= 75:
            return "flowing"
        elif score >= 55:
            return "normal"
        elif score >= 35:
            return "tight"
        else:
            return "stressed"


# Standalone test
if __name__ == "__main__":
    provider = LiquidityDataProvider()
    
    print("Fetching Treasury market liquidity (free data sources)...")
    summary = provider.get_liquidity_summary()
    
    print(f"\n=== VOLATILITY INDICES ===")
    print(f"  MOVE Index: {summary['current_metrics']['move_index']}")
    print(f"  MOVE 90d Percentile: {summary['current_metrics']['move_percentile_90d']}%")
    print(f"  MOVE 1d Change: {summary['current_metrics']['move_change_1d']}%")
    print(f"  VIX: {summary['current_metrics']['vix']}")
    
    print(f"\n=== TREASURY ETFS ===")
    for sym, data in summary["etf_data"].items():
        print(f"  {sym} ({data['name']}): ${data['price']:.2f}, Vol Ratio: {data.get('volume_ratio', 'N/A')}")
    
    print(f"\n=== LIQUIDITY HEALTH ===")
    print(f"  Score: {summary['liquidity_score']}/100")
    print(f"  Status: {summary['liquidity_status'].upper()}")
    print(f"  Data Source: {summary['data_source']}")
