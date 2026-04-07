"""Data provider for the Money Supply Intelligence Module.

Fetches data from:
- FRED API: M2, M2 Velocity, Monetary Base, Fed Assets, TGA, RRP, Fed Funds, CPI
- yfinance: S&P 500 (SPY)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import pandas as pd
from loguru import logger
from sqlalchemy import desc

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope

# FRED Series IDs for Money Supply Module
FRED_SERIES = {
    "M2SL": "M2SL",  # M2 Money Stock (Monthly, Billions of Dollars)
    "M2V": "M2V",  # M2 Velocity (Quarterly, Ratio)
    "BOGMBASE": "BOGMBASE",  # Monetary Base (Weekly, Millions of Dollars)
    "WALCL": "WALCL",  # Fed Total Assets (Weekly, Millions of Dollars)
    "WDTGAL": "WDTGAL",  # Treasury General Account (TGA) - Weekly Wednesday Level (Millions)
    "RRPONTSYD": "RRPONTSYD",  # Reverse Repurchase Agreements (Daily, Billions - note: FRED reports in billions, not millions)
    "FEDFUNDS": "FEDFUNDS",  # Effective Federal Funds Rate (Daily, Percent)
    "CPIAUCSL": "CPIAUCSL",  # CPI for All Urban Consumers (Monthly, Index)
    "GDPC1": "GDPC1",  # Real Gross Domestic Product (Quarterly, Billions of Chained 2017 Dollars)
}


class MoneySupplyDataProvider:
    """Provides data for money supply analytics."""

    def __init__(self, database_settings: DatabaseSettings):
        self.database_settings = database_settings
        self._yf_available: Optional[bool] = None  # Lazy check

    @property
    def yf_available(self) -> bool:
        """Check if yfinance is available (lazy evaluation)."""
        if self._yf_available is None:
            try:
                import yfinance  # noqa: F401
                self._yf_available = True
                logger.info("yfinance is available for SPY data")
            except ImportError:
                logger.warning("yfinance not available - SPY data will be unavailable")
                self._yf_available = False
        return self._yf_available

    def get_fred_series(
        self,
        series_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Fetch a FRED series from the macro_series_values table.

        Args:
            series_id: FRED series identifier
            start_date: Start of date range (default: 10 years ago)
            end_date: End of date range (default: now)

        Returns:
            DataFrame with columns: timestamp, value
        """
        if start_date is None:
            start_date = datetime.now(timezone.utc) - timedelta(days=365 * 10)
        if end_date is None:
            end_date = datetime.now(timezone.utc)

        with marketdata_session_scope(self.database_settings) as session:
            rows = (
                session.query(
                    MacroSeriesValue.timestamp,
                    MacroSeriesValue.value,
                )
                .filter(MacroSeriesValue.series_id == series_id)
                .filter(MacroSeriesValue.timestamp >= start_date)
                .filter(MacroSeriesValue.timestamp <= end_date)
                .order_by(MacroSeriesValue.timestamp)
                .all()
            )

        if not rows:
            logger.warning(f"No data found for FRED series {series_id}")
            return pd.DataFrame(columns=["timestamp", "value"])

        df = pd.DataFrame(rows, columns=["timestamp", "value"])
        # Convert to datetime and normalize to nanoseconds precision for consistency
        # This ensures all timestamps have the same dtype regardless of database backend
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        df["timestamp"] = df["timestamp"].astype('datetime64[ns, UTC]')
        return df

    def get_m2_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get M2 Money Stock data."""
        return self.get_fred_series(FRED_SERIES["M2SL"], start_date, end_date)

    def get_m2_velocity_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get M2 Velocity data."""
        return self.get_fred_series(FRED_SERIES["M2V"], start_date, end_date)

    def get_monetary_base_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get Monetary Base data."""
        return self.get_fred_series(FRED_SERIES["BOGMBASE"], start_date, end_date)

    def get_fed_assets_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get Fed Total Assets data."""
        return self.get_fred_series(FRED_SERIES["WALCL"], start_date, end_date)

    def get_tga_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get Treasury General Account (TGA) data."""
        return self.get_fred_series(FRED_SERIES["WDTGAL"], start_date, end_date)

    def get_rrp_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get Reverse Repo data."""
        return self.get_fred_series(FRED_SERIES["RRPONTSYD"], start_date, end_date)

    def get_fed_funds_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get Effective Fed Funds Rate data."""
        return self.get_fred_series(FRED_SERIES["FEDFUNDS"], start_date, end_date)

    def get_cpi_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get CPI data."""
        return self.get_fred_series(FRED_SERIES["CPIAUCSL"], start_date, end_date)

    def get_real_gdp_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get Real GDP data (GDPC1 - Real Gross Domestic Product, Billions of Chained 2017 Dollars)."""
        return self.get_fred_series(FRED_SERIES["GDPC1"], start_date, end_date)

    def get_spy_data(
        self,
        period: str = "10y",
    ) -> Optional[pd.DataFrame]:
        """
        Fetch SPY ETF data from yfinance.

        Args:
            period: yfinance period string (e.g., "1y", "2y", "10y")

        Returns:
            DataFrame with columns: Date, Close
        """
        if not self.yf_available:
            return None

        try:
            import yfinance as yf

            spy = yf.Ticker("SPY")
            df = spy.history(period=period)

            if df.empty:
                logger.warning("No SPY data returned from yfinance")
                return None

            df = df.reset_index()
            # Convert Date to timezone-aware UTC timestamp
            # yfinance returns timezone-naive timestamps, so we localize to UTC
            df["Date"] = pd.to_datetime(df["Date"])
            if df["Date"].dt.tz is None:
                df["Date"] = df["Date"].dt.tz_localize('UTC')
            else:
                df["Date"] = df["Date"].dt.tz_convert('UTC')
            # Normalize to nanoseconds precision for consistency
            df["Date"] = df["Date"].astype('datetime64[ns, UTC]')
            df = df.rename(columns={"Date": "timestamp", "Close": "value"})

            return df[["timestamp", "value"]]

        except Exception as e:
            logger.error(f"Failed to fetch SPY data: {e}")
            return None

    def check_data_freshness(self) -> Dict[str, Optional[datetime]]:
        """Check when each FRED series was last updated."""
        freshness = {}
        for name, series_id in FRED_SERIES.items():
            with marketdata_session_scope(self.database_settings) as session:
                row = (
                    session.query(MacroSeriesValue.timestamp)
                    .filter(MacroSeriesValue.series_id == series_id)
                    .order_by(desc(MacroSeriesValue.timestamp))
                    .first()
                )
                freshness[name] = row[0] if row else None
        return freshness
