"""Data provider for the Wealth Effect Intelligence Module.

Data Sources:
- yfinance (via macro_series_values table): Market data (MOVE, VIX, TLT, SPY)
- FRED (via macro_series_values table): Household wealth, Treasury yields, CPI, Fed Funds

ARCHITECTURE:
- Data is pre-harvested by UnifiedDataFetcher and stored in PostgreSQL
- This provider reads ONLY from the database - never fetches live data
- To refresh data, run: python -m macro_mechanics.data_ingestion.unified_fetcher
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from loguru import logger
from sqlalchemy import desc, func

from macro_mechanics.config import Config, DatabaseSettings
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope

# FRED Series IDs for Wealth Effect Module
# Note: Use "Q" suffix for quarterly Flow of Funds series (not "A" which is annual)
FRED_SERIES = {
    # Core household wealth (existing)
    "equities": "BOGZ1FL193064005Q",  # Household Corporate Equities (Quarterly, Millions)
    "real_estate": "BOGZ1FL155035013Q",  # Household Real Estate (Quarterly, Millions)
    "net_worth": "TNWBSHNO",  # Household Net Worth (Quarterly, Millions in Z.1)
    "ten_year_yield": "GS10",  # 10Y Treasury Rate (Monthly)
    "hy_index": "BAMLHYH0A0HYM2TRIV",  # High Yield Index (MOVE proxy)
    # Z.1 B.103 Expanded Balance Sheet - CORRECTED series IDs
    "total_assets": "TABSHNO",  # Household Total Assets (Billions)
    "total_liabilities": "TLBSHNO",  # Household Total Liabilities (Millions in Z.1)
    "pensions": "HNOPFAQ027S",  # Pension Entitlements (Millions)
    "checkable_deposits": "BOGZ1FL193020005Q",  # Checkable Deposits and Currency (Millions)
    "time_savings_deposits": "BOGZ1FL193030205Q",  # Time and Savings Deposits (Millions)
    "consumer_credit": "HCCSDODNS",  # Consumer Credit (Billions)
    "mortgages": "HHMSDODNS",  # Residential Mortgages (Billions)
}

# Additional FRED Series for Regime Classification
# These are the TRUE drivers of market regimes
FRED_REGIME_SERIES = {
    "fed_funds": "DFF",  # Federal Funds Effective Rate (Daily)
    "yield_3m": "DGS3MO",  # 3-Month Treasury Yield (Daily)
    "yield_6m": "DGS6MO",  # 6-Month Treasury Yield (Daily)
    "yield_2y": "DGS2",  # 2-Year Treasury Yield (Daily)
    "yield_5y": "DGS5",  # 5-Year Treasury Yield (Daily)
    "yield_10y": "DGS10",  # 10-Year Treasury Yield (Daily)
    "yield_30y": "DGS30",  # 30-Year Treasury Yield (Daily)
    "cpi_headline": "CPIAUCSL",  # CPI All Urban Consumers (Monthly)
    "cpi_core": "CPILFESL",  # Core CPI Less Food & Energy (Monthly)
}

# Default S&P 500 Forward P/E for 2025 estimates
DEFAULT_FORWARD_PE = 22.0

# Module-level cache for expensive data loads (shared across instances)
_DATA_CACHE: Dict[str, Dict] = {
    "move_tlt_merged": {"df": None, "loaded_at": 0.0},
    "regime_data": {"df": None, "loaded_at": 0.0},
}
_CACHE_TTL_SECONDS = 3600  # 1 hour


class WealthEffectDataProvider:
    """Provides data for wealth effect analytics.
    
    Data Sources:
    - yfinance: Primary source for all market data (MOVE, VIX, TLT, SPY)
    - FRED: Macro data (Fed Funds, yields, CPI, etc.)
    - Database: All data stored in MacroSeriesValue table
    
    All market data is fetched via yfinance and stored in the MacroSeriesValue table.
    """

    def __init__(self, database_settings: DatabaseSettings):
        self.database_settings = database_settings
        self._yf_available: Optional[bool] = None  # Lazy check (deprecated, kept for compatibility)
    
    def _persist_market_data(self, series_id: str, df: pd.DataFrame):
        """Persist market data to database for training."""
        if df.empty or "Date" not in df.columns:
            return
        
        try:
            # Get the value column (could be "Close", "value", "move_index", "vix", etc.)
            value_col = None
            for col in ["Close", "value", "move_index", "vix"]:
                if col in df.columns:
                    value_col = col
                    break
            
            if value_col is None:
                logger.debug(f"No value column found for {series_id}")
                return
            
            with marketdata_session_scope(self.database_settings) as session:
                from sqlalchemy.dialects.postgresql import insert
                
                records = []
                for _, row in df.iterrows():
                    if pd.isna(row[value_col]):
                        continue
                    records.append({
                        "series_id": series_id,
                        "series_name": series_id,
                        "timestamp": row["Date"],
                        "value": float(row[value_col]),
                        "source": "yfinance",
                        "units": "index" if series_id in ["MOVE", "VIX"] else "price",
                    })
                
                if records:
                    stmt = insert(MacroSeriesValue).values(records)
                    stmt = stmt.on_conflict_do_nothing(index_elements=["series_id", "timestamp"])
                    session.execute(stmt)
                    session.commit()
                    logger.debug(f"Persisted {len(records)} {series_id} records to database")
        except Exception as e:
            logger.debug(f"Failed to persist {series_id} to database: {e}")
            # Don't raise - persistence failure shouldn't break data fetching

    @property
    def yf_available(self) -> bool:
        """Check if yfinance is available (lazy evaluation)."""
        if self._yf_available is None:
            try:
                import yfinance  # noqa: F401
                self._yf_available = True
                logger.info("yfinance is available for MOVE/TLT data")
            except ImportError:
                logger.warning("yfinance not available - will use fallback values")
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
            start_date: Start of date range (default: 1990-01-01)
            end_date: End of date range (default: now)

        Returns:
            DataFrame with columns: timestamp, value
        """
        if start_date is None:
            start_date = datetime(1990, 1, 1, tzinfo=timezone.utc)
        if end_date is None:
            end_date = datetime.now(timezone.utc)
        
        # Database stores timezone-naive timestamps, so strip timezone for comparison
        if start_date.tzinfo is not None:
            start_date = start_date.replace(tzinfo=None)
        if end_date.tzinfo is not None:
            end_date = end_date.replace(tzinfo=None)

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
            
            # Debug: check how many total rows exist for this series
            if series_id == "CPIAUCSL":
                total_count = session.query(MacroSeriesValue).filter(MacroSeriesValue.series_id == series_id).count()
                min_max = session.query(
                    func.min(MacroSeriesValue.timestamp),
                    func.max(MacroSeriesValue.timestamp)
                ).filter(MacroSeriesValue.series_id == series_id).first()
                logger.debug(f"DB total for {series_id}: {total_count} rows, range: {min_max}")
                logger.debug(f"Query params: start={start_date}, end={end_date}, returned={len(rows)} rows")

        if not rows:
            logger.warning(f"No data found for FRED series {series_id}")
            return pd.DataFrame(columns=["timestamp", "value"])

        df = pd.DataFrame(rows, columns=["timestamp", "value"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df

    def get_latest_fred_value(self, series_id: str) -> Optional[Tuple[datetime, float]]:
        """Get the most recent value for a FRED series."""
        with marketdata_session_scope(self.database_settings) as session:
            row = (
                session.query(
                    MacroSeriesValue.timestamp,
                    MacroSeriesValue.value,
                )
                .filter(MacroSeriesValue.series_id == series_id)
                .order_by(desc(MacroSeriesValue.timestamp))
                .first()
            )
            if row:
                return (row.timestamp, float(row.value))
        return None

    def get_household_wealth_history(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get historical household wealth data (equities, real estate, net worth).

        Returns:
            DataFrame with columns: timestamp, equities, real_estate, net_worth
        """
        # Fetch each series
        df_equities = self.get_fred_series(FRED_SERIES["equities"], start_date, end_date)
        df_real_estate = self.get_fred_series(FRED_SERIES["real_estate"], start_date, end_date)
        df_net_worth = self.get_fred_series(FRED_SERIES["net_worth"], start_date, end_date)

        if df_equities.empty or df_real_estate.empty or df_net_worth.empty:
            logger.warning("Missing household wealth data - run FRED refresh")
            return pd.DataFrame()

        # Merge on timestamp (quarterly data should align)
        df = df_equities.rename(columns={"value": "equities"})
        df = df.merge(
            df_real_estate.rename(columns={"value": "real_estate"}),
            on="timestamp",
            how="outer",
        )
        df = df.merge(
            df_net_worth.rename(columns={"value": "net_worth"}),
            on="timestamp",
            how="outer",
        )

        # Convert to trillions for readability
        # Note: Equities & Real Estate are in millions, Net Worth is in billions
        if "equities" in df.columns:
            df["equities"] = df["equities"] / 1_000_000  # Millions to trillions
        if "real_estate" in df.columns:
            df["real_estate"] = df["real_estate"] / 1_000_000  # Millions to trillions
        if "net_worth" in df.columns:
            df["net_worth"] = df["net_worth"] / 1_000  # Billions to trillions

        df = df.sort_values("timestamp").dropna()
        return df

    def get_full_balance_sheet(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get complete Z.1 B.103 household balance sheet data.

        Returns DataFrame with columns:
        - timestamp: Date
        - equities: Corporate equities (trillions)
        - real_estate: Real estate (trillions)
        - net_worth: Net worth (trillions)
        - total_assets: Total assets (trillions)
        - total_liabilities: Total liabilities (trillions)
        - pensions: Pension entitlements (trillions)
        - deposits: Deposits (trillions)
        - consumer_credit: Consumer credit (trillions)
        - mortgages: Mortgage debt (trillions)
        
        Plus derived metrics:
        - equity_allocation_pct: Equities / Total Assets * 100
        - real_estate_allocation_pct: Real Estate / Total Assets * 100
        - pension_allocation_pct: Pensions / Total Assets * 100
        - deposit_allocation_pct: Deposits / Total Assets * 100
        - leverage_ratio: Total Liabilities / Net Worth
        - mortgage_to_real_estate: Mortgages / Real Estate (LTV proxy)
        - liquid_assets_ratio: Deposits / Total Assets
        """
        # Fetch all series - CORRECTED series IDs (verified against FRED API)
        # Unit conversion: FRED Z.1 series use mixed units. TLBSHNO is Millions; TNWBSHNO/TABSHNO
        # can be Billions or Millions depending on FRED release. HHMSDODNS/HCCSDODNS are Billions
        # in FRED docs but our pipeline stores Millions for some. Use 1_000_000 for series that
        # arrive in millions (correct for TLBSHNO per FRED; Economic Plumbing uses same for TNWBSHNO).
        series_to_fetch = {
            "equities": ("BOGZ1FL193064005Q", 1_000_000),  # Millions to trillions
            "real_estate": ("BOGZ1FL155035013Q", 1_000_000),  # Millions to trillions
            "net_worth": ("TNWBSHNO", 1_000_000),  # Millions to trillions (Z.1 FL series)
            "total_assets": ("TABSHNO", 1_000),  # Billions to trillions (FRED displays Billions)
            "total_liabilities": ("TLBSHNO", 1_000_000),  # Millions to trillions (FRED: Millions)
            "pensions": ("HNOPFAQ027S", 1_000_000),  # Millions to trillions
            "checkable_deposits": ("BOGZ1FL193020005Q", 1_000_000),  # Millions to trillions
            "time_savings_deposits": ("BOGZ1FL193030205Q", 1_000_000),  # Millions to trillions
            "consumer_credit": ("HCCSDODNS", 1_000_000),  # Millions to trillions (DB stores Millions)
            "mortgages": ("HHMSDODNS", 1_000_000),  # Millions to trillions (DB stores Millions)
        }
        
        dfs = {}
        for name, (series_id, divisor) in series_to_fetch.items():
            df_series = self.get_fred_series(series_id, start_date, end_date)
            if not df_series.empty:
                df_series = df_series.rename(columns={"value": name})
                df_series[name] = df_series[name] / divisor  # Convert to trillions
                dfs[name] = df_series
                logger.debug(f"Fetched {name}: {len(df_series)} rows")
            else:
                logger.warning(f"No data for {name} ({series_id})")
        
        if not dfs:
            logger.warning("No balance sheet data available - run FRED refresh")
            return pd.DataFrame()
        
        # Start with the first available series
        df_merged = None
        for name, df_series in dfs.items():
            if df_merged is None:
                df_merged = df_series
            else:
                df_merged = df_merged.merge(
                    df_series,
                    on="timestamp",
                    how="outer",
                )
        
        if df_merged is None or df_merged.empty:
            return pd.DataFrame()
        
        # Sort and forward-fill (quarterly data may have gaps)
        df_merged = df_merged.sort_values("timestamp")
        df_merged = df_merged.ffill()
        
        # Combine checkable + time/savings deposits into total "deposits"
        if "checkable_deposits" in df_merged.columns and "time_savings_deposits" in df_merged.columns:
            df_merged["deposits"] = df_merged["checkable_deposits"].fillna(0) + df_merged["time_savings_deposits"].fillna(0)
        elif "checkable_deposits" in df_merged.columns:
            df_merged["deposits"] = df_merged["checkable_deposits"]
        elif "time_savings_deposits" in df_merged.columns:
            df_merged["deposits"] = df_merged["time_savings_deposits"]
        
        # Calculate derived metrics
        if "equities" in df_merged.columns and "total_assets" in df_merged.columns:
            df_merged["equity_allocation_pct"] = (
                df_merged["equities"] / df_merged["total_assets"] * 100
            ).round(2)
        
        if "real_estate" in df_merged.columns and "total_assets" in df_merged.columns:
            df_merged["real_estate_allocation_pct"] = (
                df_merged["real_estate"] / df_merged["total_assets"] * 100
            ).round(2)
        
        if "pensions" in df_merged.columns and "total_assets" in df_merged.columns:
            df_merged["pension_allocation_pct"] = (
                df_merged["pensions"] / df_merged["total_assets"] * 100
            ).round(2)
        
        if "deposits" in df_merged.columns and "total_assets" in df_merged.columns:
            df_merged["deposit_allocation_pct"] = (
                df_merged["deposits"] / df_merged["total_assets"] * 100
            ).round(2)
            df_merged["liquid_assets_ratio"] = (
                df_merged["deposits"] / df_merged["total_assets"]
            ).round(4)
        
        if "total_liabilities" in df_merged.columns and "net_worth" in df_merged.columns:
            # Avoid division by zero
            df_merged["leverage_ratio"] = np.where(
                df_merged["net_worth"] > 0,
                (df_merged["total_liabilities"] / df_merged["net_worth"]).round(4),
                0.0,
            )
        
        if "mortgages" in df_merged.columns and "real_estate" in df_merged.columns:
            # Mortgage-to-real-estate ratio (like LTV for entire household sector)
            df_merged["mortgage_to_real_estate"] = np.where(
                df_merged["real_estate"] > 0,
                (df_merged["mortgages"] / df_merged["real_estate"]).round(4),
                0.0,
            )
        
        if "consumer_credit" in df_merged.columns and "deposits" in df_merged.columns:
            # Consumer credit to deposits ratio (stress indicator)
            df_merged["credit_to_deposits"] = np.where(
                df_merged["deposits"] > 0,
                (df_merged["consumer_credit"] / df_merged["deposits"]).round(4),
                0.0,
            )
        
        df_merged = df_merged.dropna(subset=["net_worth"])  # Require at least net worth
        logger.info(f"Full balance sheet: {len(df_merged)} quarters, {list(df_merged.columns)}")
        
        return df_merged

    def get_ten_year_yield_history(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get historical 10Y Treasury yield data."""
        df = self.get_fred_series(FRED_SERIES["ten_year_yield"], start_date, end_date)
        if not df.empty:
            df = df.rename(columns={"value": "ten_year_yield"})
        return df

    def get_two_year_yield_history(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get historical 2Y Treasury yield data."""
        df = self.get_fred_series(FRED_REGIME_SERIES["yield_2y"], start_date, end_date)
        if not df.empty:
            df = df.rename(columns={"value": "two_year_yield"})
        return df

    def get_thirty_year_yield_history(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get historical 30Y Treasury yield data."""
        df = self.get_fred_series(FRED_REGIME_SERIES["yield_30y"], start_date, end_date)
        if not df.empty:
            df = df.rename(columns={"value": "thirty_year_yield"})
        return df

    def get_six_month_yield_history(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get historical 6M Treasury yield data."""
        df = self.get_fred_series(FRED_REGIME_SERIES["yield_6m"], start_date, end_date)
        if not df.empty:
            df = df.rename(columns={"value": "six_month_yield"})
        return df

    def get_three_month_yield_history(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get historical 3M Treasury yield data."""
        df = self.get_fred_series(FRED_REGIME_SERIES["yield_3m"], start_date, end_date)
        if not df.empty:
            df = df.rename(columns={"value": "three_month_yield"})
        return df

    def get_regime_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get data for regime classification from FRED.
        
        Returns DataFrame with:
        - fed_funds: Federal Funds Effective Rate
        - yield_3m: 3-Month Treasury Yield
        - yield_6m: 6-Month Treasury Yield
        - yield_2y: 2-Year Treasury Yield
        - yield_5y: 5-Year Treasury Yield
        - yield_10y: 10-Year Treasury Yield
        - yield_30y: 30-Year Treasury Yield
        - cpi_headline: CPI All Urban (YoY%)
        - cpi_core: Core CPI (YoY%)
        - Multiple spreads: 2Y-3M, 2Y-6M, 2Y-5Y, 2Y-10Y, 2Y-30Y, 5Y-2Y, 5Y-10Y, 5Y-30Y,
          10Y-3M, 10Y-6M, 10Y-2Y, 10Y-5Y, 10Y-30Y, 30Y-10Y, 30Y-5Y, 30Y-2Y, etc.
        """
        if start_date is None:
            # Use 2016 to allow for 12-month YoY calculations starting from 2017
            # This captures the pre-COVID and post-COVID inflation dynamics
            start_date = datetime(2016, 1, 1, tzinfo=timezone.utc)
            logger.info(f"📅 get_regime_data: using DEFAULT start_date={start_date.date()}")
        else:
            logger.info(f"📅 get_regime_data: using PASSED start_date={start_date.date()}")
        if end_date is None:
            end_date = datetime.now(timezone.utc)
            
        result_dfs = []
        
        # Fetch each series
        for name, series_id in FRED_REGIME_SERIES.items():
            try:
                df = self.get_fred_series(series_id, start_date, end_date)
                if not df.empty:
                    df["Date"] = pd.to_datetime(df["timestamp"]).dt.date
                    df = df[["Date", "value"]].rename(columns={"value": name})
                    
                    # Calculate CPI YoY BEFORE merging (while data is still monthly)
                    # pct_change(periods=12) on monthly data = 12-month YoY change
                    if name == "cpi_headline":
                        # Resample to monthly frequency, keeping last value of each month
                        # This handles cases where database has multiple entries per month
                        df['Date'] = pd.to_datetime(df['Date'])
                        df = df.set_index('Date').resample('ME').last().dropna().reset_index()
                        df['Date'] = df['Date'].dt.date  # Convert back to date
                        
                        # Debug: log raw CPI index values to verify data
                        logger.debug(f"CPI {len(df)} monthly rows: first 3: {df[name].head(3).tolist()}, last 3: {df[name].tail(3).tolist()}")
                        logger.debug(f"CPI date range: {df['Date'].iloc[0]} to {df['Date'].iloc[-1]}")
                        
                        df["cpi_headline_yoy"] = df[name].pct_change(periods=12) * 100
                        
                        # DEBUG: Check CPI values around June 2022 (should be peak ~9%)
                        jun_2022_mask = df['Date'].astype(str).str.startswith('2022-06')
                        if jun_2022_mask.any():
                            jun_2022_cpi = df.loc[jun_2022_mask, name].iloc[0]
                            jun_2022_yoy = df.loc[jun_2022_mask, 'cpi_headline_yoy'].iloc[0]
                            logger.info(f"🔍 DEBUG Jun 2022: CPI={jun_2022_cpi:.2f}, YoY={jun_2022_yoy:.1f}%")
                        
                        jun_2021_mask = df['Date'].astype(str).str.startswith('2021-06')
                        if jun_2021_mask.any():
                            jun_2021_cpi = df.loc[jun_2021_mask, name].iloc[0]
                            logger.info(f"🔍 DEBUG Jun 2021: CPI={jun_2021_cpi:.2f}")
                        
                        # Find the max YoY value and its date
                        max_idx = df['cpi_headline_yoy'].idxmax()
                        if pd.notna(max_idx):
                            max_date = df.loc[max_idx, 'Date']
                            max_val = df.loc[max_idx, 'cpi_headline_yoy']
                            logger.debug(f"CPI YoY peak: {max_val:.1f}% on {max_date}")
                        logger.debug(f"CPI YoY range: {df['cpi_headline_yoy'].min():.1f}% to {df['cpi_headline_yoy'].max():.1f}%")
                    elif name == "cpi_core":
                        df["cpi_core_yoy"] = df[name].pct_change(periods=12) * 100
                    
                    result_dfs.append(df)
                    logger.debug(f"Fetched {name}: {len(df)} rows")
            except Exception as e:
                logger.warning(f"Failed to fetch {name} ({series_id}): {e}")
        
        if not result_dfs:
            logger.warning("No regime data available from FRED")
            return pd.DataFrame()
        
        # Deduplicate each series by Date before merging (keep last value)
        # This prevents Cartesian products from duplicate timestamps in source data
        for i, df in enumerate(result_dfs):
            if df["Date"].duplicated().any():
                dupe_count = df["Date"].duplicated().sum()
                logger.debug(f"Deduplicating series {i}: {dupe_count} duplicate dates")
                result_dfs[i] = df.drop_duplicates(subset=["Date"], keep="last")
        
        # Merge all series on Date
        df_merged = result_dfs[0]
        for df in result_dfs[1:]:
            df_merged = pd.merge(df_merged, df, on="Date", how="outer")
        
        # Final deduplication after merge (in case of any remaining issues)
        if df_merged["Date"].duplicated().any():
            dupe_count = df_merged["Date"].duplicated().sum()
            logger.warning(f"Post-merge deduplication: removing {dupe_count} duplicate dates")
            df_merged = df_merged.drop_duplicates(subset=["Date"], keep="last")
        
        # Sort by date and handle multi-frequency data properly
        # Note: CPI YoY is already calculated above while data was still monthly
        df_merged = df_merged.sort_values("Date")
        
        # Step 1: Forward-fill to propagate slower series (monthly CPI) to daily rows
        df_merged = df_merged.ffill()
        
        # Step 2: Back-fill ONLY the first few rows where ffill couldn't help
        # This handles series that start later than others (e.g., CPI YoY needs 12 months)
        # Limit to 30 days to avoid propagating stale data too far back
        df_merged = df_merged.bfill(limit=30)
        
        # Step 3: Drop any remaining rows with NaN in critical columns
        # This ensures we never pass garbage data to regime classification
        critical_cols = ["fed_funds", "yield_10y"]  # These should always have data
        available_critical = [c for c in critical_cols if c in df_merged.columns]
        if available_critical:
            before_drop = len(df_merged)
            df_merged = df_merged.dropna(subset=available_critical)
            if len(df_merged) < before_drop:
                logger.warning(f"Dropped {before_drop - len(df_merged)} rows with missing critical data")
        
        # Calculate spreads (in basis points conceptually, but keep as %)
        # Short-term spreads
        if "yield_2y" in df_merged.columns and "yield_3m" in df_merged.columns:
            df_merged["spread_2y_3m"] = df_merged["yield_2y"] - df_merged["yield_3m"]
        if "yield_2y" in df_merged.columns and "yield_6m" in df_merged.columns:
            df_merged["spread_2y_6m"] = df_merged["yield_2y"] - df_merged["yield_6m"]
        if "yield_5y" in df_merged.columns and "yield_2y" in df_merged.columns:
            df_merged["spread_5y_2y"] = df_merged["yield_5y"] - df_merged["yield_2y"]
        if "yield_5y" in df_merged.columns and "yield_10y" in df_merged.columns:
            df_merged["spread_5y_10y"] = df_merged["yield_5y"] - df_merged["yield_10y"]
        if "yield_5y" in df_merged.columns and "yield_30y" in df_merged.columns:
            df_merged["spread_5y_30y"] = df_merged["yield_5y"] - df_merged["yield_30y"]
        # 2Y spreads
        if "yield_2y" in df_merged.columns and "yield_5y" in df_merged.columns:
            df_merged["spread_2y_5y"] = df_merged["yield_2y"] - df_merged["yield_5y"]
        if "yield_2y" in df_merged.columns and "yield_10y" in df_merged.columns:
            df_merged["spread_2y_10y"] = df_merged["yield_2y"] - df_merged["yield_10y"]
        if "yield_2y" in df_merged.columns and "yield_30y" in df_merged.columns:
            df_merged["spread_2y_30y"] = df_merged["yield_2y"] - df_merged["yield_30y"]
        # 10Y spreads
        if "yield_10y" in df_merged.columns and "yield_3m" in df_merged.columns:
            df_merged["spread_10y_3m"] = df_merged["yield_10y"] - df_merged["yield_3m"]
        if "yield_10y" in df_merged.columns and "yield_6m" in df_merged.columns:
            df_merged["spread_10y_6m"] = df_merged["yield_10y"] - df_merged["yield_6m"]
        if "yield_10y" in df_merged.columns and "yield_2y" in df_merged.columns:
            df_merged["spread_10y_2y"] = df_merged["yield_10y"] - df_merged["yield_2y"]
        if "yield_10y" in df_merged.columns and "yield_5y" in df_merged.columns:
            df_merged["spread_10y_5y"] = df_merged["yield_10y"] - df_merged["yield_5y"]
        if "yield_10y" in df_merged.columns and "yield_30y" in df_merged.columns:
            df_merged["spread_10y_30y"] = df_merged["yield_10y"] - df_merged["yield_30y"]
        # 30Y spreads
        if "yield_30y" in df_merged.columns and "yield_10y" in df_merged.columns:
            df_merged["spread_30y_10y"] = df_merged["yield_30y"] - df_merged["yield_10y"]
        if "yield_30y" in df_merged.columns and "yield_5y" in df_merged.columns:
            df_merged["spread_30y_5y"] = df_merged["yield_30y"] - df_merged["yield_5y"]
        if "yield_30y" in df_merged.columns and "yield_2y" in df_merged.columns:
            df_merged["spread_30y_2y"] = df_merged["yield_30y"] - df_merged["yield_2y"]
        # Legacy spreads (keep for backward compatibility)
        if "yield_3m" in df_merged.columns and "yield_10y" in df_merged.columns:
            df_merged["spread_3m_10y"] = df_merged["yield_3m"] - df_merged["yield_10y"]
        
        # Log data quality summary for verification
        logger.info(f"Regime data: {len(df_merged)} rows, columns: {list(df_merged.columns)}")
        
        # Debug: Report any remaining NaN values
        nan_counts = df_merged.isna().sum()
        nan_cols = nan_counts[nan_counts > 0]
        if not nan_cols.empty:
            logger.warning(f"Remaining NaN counts after merge: {nan_cols.to_dict()}")
        
        # Debug: Report date range and value ranges for critical series
        if not df_merged.empty:
            date_range = f"{df_merged['Date'].iloc[0]} to {df_merged['Date'].iloc[-1]}"
            logger.debug(f"Regime data date range: {date_range}")
            
            for col in ["fed_funds", "cpi_headline_yoy", "yield_2y"]:
                if col in df_merged.columns:
                    valid_data = df_merged[col].dropna()
                    if not valid_data.empty:
                        logger.debug(f"  {col}: {valid_data.min():.2f} to {valid_data.max():.2f}")
        
        return df_merged

    def get_tlt_data(
        self,
        period: str = "5y",
        use_db_only: bool = False,
    ) -> Optional[pd.DataFrame]:
        """
        Fetch TLT ETF data from yfinance (stored in MacroSeriesValue table).

        Args:
            period: Ignored (kept for API compatibility). yfinance provides full history.
            use_db_only: Ignored (kept for API compatibility). yfinance data is in database.

        Returns:
            DataFrame with columns: Date, Open, High, Low, Close, Volume, daily_return
        """
        # Try unified fetcher format first (TLT_CLOSE)
        try:
            df_db = self.get_fred_series("TLT_CLOSE")
            if not df_db.empty:
                df_db = df_db.rename(columns={"timestamp": "Date", "value": "Close"})
                df_db["Date"] = pd.to_datetime(df_db["Date"]).dt.tz_localize(None)
                
                # Try to get Volume data
                try:
                    df_vol = self.get_fred_series("TLT_VOLUME")
                    if not df_vol.empty:
                        df_vol = df_vol.rename(columns={"timestamp": "Date", "value": "Volume"})
                        df_vol["Date"] = pd.to_datetime(df_vol["Date"]).dt.tz_localize(None)
                        df_db = pd.merge(df_db, df_vol[["Date", "Volume"]], on="Date", how="left")
                    else:
                        df_db["Volume"] = 0
                except Exception:
                    df_db["Volume"] = 0
                
                # Calculate derived fields
                df_db["daily_return"] = df_db["Close"].pct_change() * 100
                df_db["rolling_52w_low"] = df_db["Close"].rolling(window=252, min_periods=20).min()
                df_db["rolling_52w_high"] = df_db["Close"].rolling(window=252, min_periods=20).max()
                
                # For OHLC, use Close as proxy (yfinance stores Close, not full OHLC in MacroSeriesValue)
                df_db["Open"] = df_db["Close"]
                df_db["High"] = df_db["Close"]
                df_db["Low"] = df_db["Close"]
                
                logger.debug(f"Loaded {len(df_db)} TLT records from yfinance database")
                return df_db[["Date", "Open", "High", "Low", "Close", "Volume", "daily_return", "rolling_52w_low", "rolling_52w_high"]]
        except Exception as e:
            logger.debug(f"Could not load TLT from unified fetcher format: {e}")
        
        # Fallback to legacy format (TLT)
        try:
            df_db = self.get_fred_series("TLT")
            if not df_db.empty:
                df_db = df_db.rename(columns={"timestamp": "Date", "value": "Close"})
                df_db["Date"] = pd.to_datetime(df_db["Date"]).dt.tz_localize(None)
                df_db["daily_return"] = df_db["Close"].pct_change() * 100
                df_db["rolling_52w_low"] = df_db["Close"].rolling(window=252, min_periods=20).min()
                df_db["rolling_52w_high"] = df_db["Close"].rolling(window=252, min_periods=20).max()
                df_db["Open"] = df_db["Close"]
                df_db["High"] = df_db["Close"]
                df_db["Low"] = df_db["Close"]
                df_db["Volume"] = 0
                logger.debug(f"Loaded {len(df_db)} TLT records from legacy database")
                return df_db[["Date", "Open", "High", "Low", "Close", "Volume", "daily_return", "rolling_52w_low", "rolling_52w_high"]]
        except Exception as e:
            logger.debug(f"Could not load TLT from legacy database: {e}")

        logger.warning("No TLT data available from yfinance database")
        return None

    def get_spy_data(
        self,
        period: str = "5y",
        use_db_only: bool = False,
    ) -> Optional[pd.DataFrame]:
        """
        Fetch SPY ETF data from yfinance (stored in MacroSeriesValue table).

        Args:
            period: Ignored (kept for API compatibility). yfinance provides full history.
            use_db_only: Ignored (kept for API compatibility). Always reads from database.

        Returns:
            DataFrame with columns: Date, Close, daily_return
        """
        # Try unified fetcher format first (SPY_CLOSE)
        try:
            df_db = self.get_fred_series("SPY_CLOSE")
            if not df_db.empty:
                df_db = df_db.rename(columns={"timestamp": "Date", "value": "Close"})
                df_db["Date"] = pd.to_datetime(df_db["Date"]).dt.tz_localize(None)
                df_db["daily_return"] = df_db["Close"].pct_change() * 100
                logger.debug(f"Loaded {len(df_db)} SPY records from yfinance database")
                return df_db[["Date", "Close", "daily_return"]]
        except Exception as e:
            logger.debug(f"Could not load SPY from unified fetcher format: {e}")
        
        # Fallback to legacy format (SPY)
        try:
            df_db = self.get_fred_series("SPY")
            if not df_db.empty:
                df_db = df_db.rename(columns={"timestamp": "Date", "value": "Close"})
                df_db["Date"] = pd.to_datetime(df_db["Date"]).dt.tz_localize(None)
                df_db["daily_return"] = df_db["Close"].pct_change() * 100
                logger.debug(f"Loaded {len(df_db)} SPY records from legacy database")
                return df_db[["Date", "Close", "daily_return"]]
        except Exception as e:
            logger.debug(f"Could not load SPY from legacy database: {e}")

        logger.warning("No SPY data available from yfinance database")
        return None

    def calculate_volume_weighted_support(
        self,
        lookback_days: int = 252,
        num_levels: int = 3,
    ) -> Optional[Dict[str, float]]:
        """
        Calculate volume-weighted support levels for TLT.
        
        Uses Volume Profile analysis to identify High Volume Nodes (HVN) below
        current price where significant trading activity indicates support.
        
        Args:
            lookback_days: Days of history to analyze (default: 252 = 1 year)
            num_levels: Number of support levels to return
            
        Returns:
            Dict with keys: primary_support, secondary_support, volume_poc (Point of Control),
                           current_price, support_strength (0-1 confidence score)
        """
        df = self.get_tlt_data(period="2y")
        if df is None or df.empty:
            return None
            
        try:
            # Use last N days
            df = df.tail(lookback_days).copy()
            current_price = df["Close"].iloc[-1]
            
            # Create price bins for volume profile (50 cent increments)
            price_min = df["Low"].min()
            price_max = df["High"].max()
            bin_size = 0.50  # $0.50 price buckets
            
            bins = np.arange(price_min, price_max + bin_size, bin_size)
            
            # Distribute each day's volume across the price range it traded
            volume_profile = {}
            for _, row in df.iterrows():
                day_low = row["Low"]
                day_high = row["High"]
                day_volume = row["Volume"]
                day_close = row["Close"]
                
                # Weight volume more heavily near the close (where most activity settles)
                for bin_price in bins:
                    if day_low <= bin_price <= day_high:
                        # Closer to close = more weight
                        distance_from_close = abs(bin_price - day_close)
                        weight = 1.0 / (1.0 + distance_from_close)
                        
                        if bin_price not in volume_profile:
                            volume_profile[bin_price] = 0
                        volume_profile[bin_price] += day_volume * weight
            
            if not volume_profile:
                return None
                
            # Find Point of Control (POC) - price with highest volume
            poc_price = max(volume_profile, key=volume_profile.get)
            
            # Find support levels (high volume nodes below current price)
            support_candidates = {
                price: vol for price, vol in volume_profile.items() 
                if price < current_price
            }
            
            if not support_candidates:
                # No volume below current price, use 52w low
                return {
                    "primary_support": round(df["Low"].min(), 2),
                    "secondary_support": None,
                    "volume_poc": round(poc_price, 2),
                    "current_price": round(current_price, 2),
                    "support_strength": 0.3,
                }
            
            # Sort by volume (descending) to find highest volume support levels
            sorted_supports = sorted(
                support_candidates.items(), 
                key=lambda x: x[1], 
                reverse=True
            )
            
            # Get top support levels, but cluster nearby prices
            support_levels = []
            min_distance = 1.0  # Minimum $1 between support levels
            
            for price, volume in sorted_supports:
                # Check if this price is far enough from existing levels
                is_unique = all(
                    abs(price - existing) >= min_distance 
                    for existing in support_levels
                )
                if is_unique:
                    support_levels.append(price)
                if len(support_levels) >= num_levels:
                    break
            
            # Sort supports from highest to lowest (nearest to farthest from current price)
            support_levels.sort(reverse=True)
            
            # Calculate support strength based on volume concentration
            total_volume = sum(volume_profile.values())
            support_volume = sum(
                vol for price, vol in volume_profile.items() 
                if any(abs(price - s) < min_distance for s in support_levels)
            )
            support_strength = min(support_volume / total_volume * 2, 1.0) if total_volume > 0 else 0.5
            
            return {
                "primary_support": round(support_levels[0], 2) if len(support_levels) > 0 else None,
                "secondary_support": round(support_levels[1], 2) if len(support_levels) > 1 else None,
                "tertiary_support": round(support_levels[2], 2) if len(support_levels) > 2 else None,
                "volume_poc": round(poc_price, 2),
                "current_price": round(current_price, 2),
                "support_strength": round(support_strength, 2),
            }
            
        except Exception as e:
            logger.error(f"Failed to calculate volume-weighted support: {e}")
            return None

    def get_move_index(
        self,
        period: str = "5y",
        use_db_only: bool = False,
    ) -> Optional[pd.DataFrame]:
        """
        Fetch MOVE Index data from yfinance (stored in MacroSeriesValue table).

        Args:
            period: Ignored (kept for API compatibility).
            use_db_only: Ignored (kept for API compatibility). Always reads from database.

        Returns:
            DataFrame with columns: Date, move_index
        """
        # Try unified fetcher format first (^MOVE_CLOSE)
        for series_id in ["^MOVE_CLOSE", "MOVE"]:
            try:
                df_db = self.get_fred_series(series_id)
                if not df_db.empty:
                    df_db = df_db.rename(columns={"timestamp": "Date", "value": "move_index"})
                    logger.debug(f"Loaded {len(df_db)} MOVE records from yfinance database ({series_id})")
                    return df_db[["Date", "move_index"]]
            except Exception as e:
                logger.debug(f"Could not load MOVE from {series_id}: {e}")
        
        # Fallback: Use HY index daily changes as volatility proxy
        df_hy = self.get_fred_series(FRED_SERIES["hy_index"])
        if not df_hy.empty:
            df_hy = df_hy.rename(columns={"timestamp": "Date", "value": "hy_index"})
            df_hy["hy_return"] = df_hy["hy_index"].pct_change()
            df_hy["move_index"] = df_hy["hy_return"].rolling(20).std() * 100 * 50 + 80
            df_hy["move_index"] = df_hy["move_index"].fillna(80)
            logger.info("Using HY index proxy for MOVE")
            return df_hy[["Date", "move_index"]]

        logger.warning("No MOVE index data available")
        return None

    def get_vix_index(
        self,
        period: str = "5y",
        use_db_only: bool = False,
    ) -> Optional[pd.DataFrame]:
        """
        Fetch VIX Index data from yfinance (stored in MacroSeriesValue table).
        
        Args:
            period: Ignored (kept for API compatibility). yfinance provides full history.
            use_db_only: Ignored (kept for API compatibility). Always reads from database.
        
        Returns:
            DataFrame with columns: Date, vix
        """
        # Try unified fetcher format first (^VIX_CLOSE or VIX_CLOSE)
        for series_id in ["^VIX_CLOSE", "VIX_CLOSE"]:
            try:
                df_db = self.get_fred_series(series_id)
                if not df_db.empty:
                    df_db = df_db.rename(columns={"timestamp": "Date", "value": "vix"})
                    logger.debug(f"Loaded {len(df_db)} VIX records from yfinance database ({series_id})")
                    return df_db[["Date", "vix"]]
            except Exception as e:
                logger.debug(f"Could not load VIX from {series_id}: {e}")
        
        # Fallback to legacy format (VIX)
        try:
            df_db = self.get_fred_series("VIX")
            if not df_db.empty:
                df_db = df_db.rename(columns={"timestamp": "Date", "value": "vix"})
                logger.debug(f"Loaded {len(df_db)} VIX records from legacy database")
                return df_db[["Date", "vix"]]
        except Exception as e:
            logger.debug(f"Could not load VIX from legacy database: {e}")

        logger.warning("No VIX data available from yfinance database")
        return None

    def get_sp500_forward_pe(self) -> float:
        """
        Get current S&P 500 Forward P/E ratio.

        Returns:
            Forward P/E ratio (defaults to 22.0 if unavailable)
        """
        if not self.yf_available:
            return DEFAULT_FORWARD_PE

        try:
            import yfinance as yf

            spy = yf.Ticker("SPY")
            info = spy.info

            # Try forwardPE first, then trailingPE
            pe = info.get("forwardPE") or info.get("trailingPE")
            if pe and pe > 0:
                logger.debug(f"S&P 500 Forward P/E from yfinance: {pe:.2f}")
                return float(pe)

        except Exception as e:
            logger.debug(f"Could not fetch S&P 500 P/E: {e}")

        logger.info(f"Using default Forward P/E: {DEFAULT_FORWARD_PE}")
        return DEFAULT_FORWARD_PE

    def get_move_tlt_merged(
        self,
        lookback_days: int = 1300,  # ~5 years of trading days
        use_db_only: bool = True,  # Default: read from DB only (no yfinance fetches)
    ) -> Optional[pd.DataFrame]:
        """
        Get merged MOVE Index, TLT, and SPY data for divergence analysis.
        
        Default lookback is 5 years to capture full market cycles:
        - 2020 COVID crash (MOVE > 160, flight to quality)
        - 2022 bond bear market (MOVE peak 160.7 Oct 12, sustained elevated vol, TLT -30%)
        - 2023 Mar 20 SVB crisis (MOVE 182.6, flight-to-safety)
        - 2025 Apr 2-8 Tariff spike (Apr 2 announcement, Apr 8 MOVE peak 139.9)
        
        SPY returns are added to validate risk-on/risk-off classifications:
        - RISK-OFF RALLY: TLT up + SPY down = true flight to quality
        - CRISIS: TLT down + SPY down = both assets selling
        
        Args:
            lookback_days: Number of trading days to include
            use_db_only: If True (default), only read from database (no yfinance network calls)

        Returns:
            DataFrame with columns: Date, move_index, tlt_close, tlt_return,
                                   spy_close, spy_return, ten_year_yield, correlation_20d
        """
        # CHECK CACHE FIRST - return immediately if data is fresh
        cache = _DATA_CACHE["move_tlt_merged"]
        now = time.time()
        if cache["df"] is not None and (now - cache["loaded_at"]) < _CACHE_TTL_SECONDS:
            logger.debug("✅ Returning CACHED move_tlt_merged data (instant)")
            return cache["df"].copy()  # Return copy to prevent mutations
        
        logger.info("📊 Loading move_tlt_merged data (first request or cache expired)...")
        
        # Read from database by default (fast, no network calls)
        # SPY is the base (has full history from 2001), others are left-joined
        df_spy = self.get_spy_data(period="max", use_db_only=use_db_only)
        df_tlt = self.get_tlt_data(period="max", use_db_only=use_db_only)
        df_move = self.get_move_index(period="max", use_db_only=use_db_only)
        df_vix = self.get_vix_index(period="max", use_db_only=use_db_only)

        if df_spy is None:
            logger.warning("Cannot build market data - SPY (base) missing")
            return None

        # Start with SPY as base (has data from 2001)
        df_spy["Date"] = pd.to_datetime(df_spy["Date"]).dt.date
        df = df_spy[["Date", "Close", "daily_return"]].copy()
        df = df.rename(columns={"Close": "spy_close", "daily_return": "spy_return"})
        logger.info(f"Base SPY data: {len(df)} rows from {df['Date'].min()} to {df['Date'].max()}")

        # Add TLT data (left join - TLT only from 2016, fill with NaN for earlier dates)
        if df_tlt is not None and not df_tlt.empty:
            try:
                df_tlt["Date"] = pd.to_datetime(df_tlt["Date"]).dt.date
                tlt_merge = df_tlt[["Date", "Close", "daily_return", "rolling_52w_low", "rolling_52w_high"]].copy()
                tlt_merge = tlt_merge.rename(columns={
                    "Close": "tlt_close", 
                    "daily_return": "tlt_return",
                    "rolling_52w_low": "tlt_52w_low",
                    "rolling_52w_high": "tlt_52w_high"
                })
                df = pd.merge(df, tlt_merge, on="Date", how="left")
                tlt_count = df["tlt_close"].notna().sum()
                logger.debug(f"Added TLT data: {tlt_count} days")
            except Exception as e:
                logger.warning(f"Failed to merge TLT data: {e}")
                df["tlt_close"] = np.nan
                df["tlt_return"] = np.nan
        else:
            df["tlt_close"] = np.nan
            df["tlt_return"] = np.nan
            df["tlt_52w_low"] = np.nan
            df["tlt_52w_high"] = np.nan

        # Add MOVE data (left join - MOVE from ~2003)
        if df_move is not None and not df_move.empty:
            try:
                df_move["Date"] = pd.to_datetime(df_move["Date"]).dt.date
                df = pd.merge(df, df_move[["Date", "move_index"]], on="Date", how="left")
                move_count = df["move_index"].notna().sum()
                logger.debug(f"Added MOVE data: {move_count} days")
            except Exception as e:
                logger.warning(f"Failed to merge MOVE data: {e}")
                df["move_index"] = np.nan
        else:
            df["move_index"] = np.nan

        # Add VIX data (left join - VIX from 2005)
        if df_vix is not None and not df_vix.empty:
            try:
                df_vix["Date"] = pd.to_datetime(df_vix["Date"]).dt.date
                df = pd.merge(df, df_vix[["Date", "vix"]], on="Date", how="left")
                vix_count = df["vix"].notna().sum()
                logger.debug(f"Added VIX data: {vix_count} days")
            except Exception as e:
                logger.warning(f"Failed to merge VIX data: {e}")
                df["vix"] = np.nan
        else:
            df["vix"] = np.nan

        # Add 10Y yield (match by date)
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=lookback_days + 30)
        df_yield = self.get_ten_year_yield_history(start_date, end_date)

        if not df_yield.empty:
            df_yield["Date"] = pd.to_datetime(df_yield["timestamp"]).dt.date
            df_yield = df_yield[["Date", "ten_year_yield"]]
            df = pd.merge(df, df_yield, on="Date", how="left")
            df["ten_year_yield"] = df["ten_year_yield"].ffill()

        # Calculate 20-day rolling correlation between MOVE changes and TLT returns
        # This is more meaningful than price correlation for "flight to quality" analysis
        df["move_change"] = df["move_index"].pct_change() * 100  # MOVE daily change (%)
        if "tlt_return" in df.columns:
            df["correlation_20d"] = (
                df["move_change"]
                .rolling(20)
                .corr(df["tlt_return"])
            )
        else:
            df["correlation_20d"] = np.nan

        # Add regime classification data (Fed Funds, 2Y, spreads, CPI)
        # Use earliest date from market data to ensure full coverage
        earliest_date = df["Date"].min()
        if isinstance(earliest_date, (pd.Timestamp, datetime)):
            regime_start = datetime(earliest_date.year - 1, 1, 1, tzinfo=timezone.utc)  # 1 year buffer for CPI YoY
        else:
            regime_start = datetime(2002, 1, 1, tzinfo=timezone.utc)  # Default to 2002 for max MOVE data
        df_regime = self.get_regime_data(start_date=regime_start)
        if not df_regime.empty:
            df_regime["Date"] = pd.to_datetime(df_regime["Date"])
            df["Date"] = pd.to_datetime(df["Date"])
            
            # Select only the columns we need for regime classification
            regime_cols = ["Date", "fed_funds", "yield_2y", "yield_6m", "yield_3m", "yield_10y",
                          "cpi_headline_yoy", "cpi_core_yoy", 
                          "spread_2y_6m", "spread_2y_10y", "spread_3m_10y"]
            available_cols = ["Date"] + [c for c in regime_cols[1:] if c in df_regime.columns]
            df_regime_subset = df_regime[available_cols].copy()
            
            df = pd.merge(df, df_regime_subset, on="Date", how="left")
            # Forward-fill regime data (it's lower frequency)
            for col in available_cols[1:]:
                if col in df.columns:
                    df[col] = df[col].ffill()
            
            logger.info(f"Added regime data: {[c for c in available_cols[1:] if c in df.columns]}")
            
            # Data quality check: report any rows with missing regime data
            regime_cols_in_df = [c for c in available_cols[1:] if c in df.columns]
            if regime_cols_in_df:
                nan_mask = df[regime_cols_in_df].isna().any(axis=1)
                nan_count = nan_mask.sum()
                if nan_count > 0:
                    logger.warning(f"⚠️ {nan_count}/{len(df)} rows have missing regime data after merge")
                    # Show which columns have NaN and their counts
                    for col in regime_cols_in_df:
                        col_nan = df[col].isna().sum()
                        if col_nan > 0:
                            logger.warning(f"   {col}: {col_nan} NaN values")

        # Final data quality verification
        total_rows = len(df)
        complete_rows = df.dropna().shape[0]
        if complete_rows < total_rows:
            logger.info(f"📊 Data quality: {complete_rows}/{total_rows} rows are complete")
        else:
            logger.info(f"✅ Data quality: all {total_rows} rows are complete")

        # CACHE the result for future calls
        _DATA_CACHE["move_tlt_merged"]["df"] = df
        _DATA_CACHE["move_tlt_merged"]["loaded_at"] = time.time()
        logger.debug(f"✅ Cached move_tlt_merged data ({len(df)} rows)")

        return df

    def check_data_freshness(self) -> Dict[str, Optional[datetime]]:
        """Check when each FRED series was last updated."""
        freshness = {}
        for name, series_id in FRED_SERIES.items():
            result = self.get_latest_fred_value(series_id)
            freshness[name] = result[0] if result else None
        return freshness

