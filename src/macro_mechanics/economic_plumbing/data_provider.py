"""Data provider for the Economic Plumbing Command Center.

Fetches data from:
- FRED API: Household balance sheet, labor stats, GDP, corporate cash
- NY Fed: Treasury market depth, repo facility usage (future)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from loguru import logger
from sqlalchemy import desc, func

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope


# FRED Series IDs for Economic Plumbing
# Using verified working series from Fed Z.1 and standard FRED
FRED_PLUMBING_SERIES = {
    # Solvency Module - Z.1 Table B.103
    "household_net_worth": "TNWBSHNO",  # Households Net Worth (Quarterly, Millions) - VERIFIED WORKING
    "household_debt": "TLBSHNO",  # Households Total Liabilities (Quarterly, Millions) - VERIFIED WORKING
    "corporate_cash": "QFRTCASHINFUSNO",  # Corporate Cash (Quarterly) - may need aggregation
    
    # Productivity Module - Standard FRED series
    "prime_age_lfpr": "LNS11300060",  # Prime-Age (25-54) Labor Force Participation Rate (Monthly)
    "overall_lfpr": "CIVPART",  # Overall Labor Force Participation Rate (Monthly)
    "unemployment": "UNRATE",  # Unemployment Rate U3 (Monthly)
    "real_gdp": "GDPC1",  # Real GDP (Quarterly, Billions, SAAR) - Already in config
    "potential_gdp": "GDPPOT",  # Potential GDP (Quarterly, Billions, SAAR)
    
    # Inflation & Expectations (Tier 1 Modern Phillips Curve)
    "cpi_headline": "CPIAUCSL",  # CPI All Urban Consumers (Monthly)
    "cpi_core": "CPILFESL",  # Core CPI Less Food & Energy (Monthly)
    "inflation_expectations_10y": "T10YIE",  # 10-Year Breakeven Inflation Rate (Daily)
    "inflation_expectations_mich": "MICH",  # Michigan 1-Year Inflation Expectation (Monthly)
    "inflation_expectations_5y": "EXPINF5YR",  # Cleveland Fed 5-Year Expected Inflation (Monthly)
    
    # Labor Market Tightness (V/U ratio = Job Openings / Unemployed)
    "job_openings": "JTSJOL",  # Job Openings Total Nonfarm (Monthly, thousands)
    "unemployed": "UNEMPLOY",  # Unemployed Persons (Monthly, thousands)
    
    # Asset Integrity Module - Tobin's Q = Market Value / Net Worth
    "market_value_equities": "NCBCEL",  # Nonfinancial Corporate Business; Corporate Equities; Market Value (Millions)
    "net_worth": "TNWMVBSNNCB",  # Net Worth of Nonfinancial Corporate Business (Millions)
    
    # Liquidity Module - Net Liquidity = Fed Balance Sheet - TGA - Reverse Repo
    "fed_balance_sheet": "WALCL",  # Fed Total Assets (Billions)
    "tga_balance": "WDTGAL",  # Treasury General Account (Millions)
    "reverse_repo": "RRPONTSYD",  # ON RRP (Billions)
    "m2_money_stock": "M2SL",  # M2 Money Supply (Billions)
    "m2_velocity": "M2V",  # Velocity of M2
    "fed_funds": "DFF",  # Federal Funds Rate (for context)
}


class EconomicPlumbingDataProvider:
    """Provides data for Economic Plumbing analytics."""

    def __init__(self, database_settings: DatabaseSettings):
        self.database_settings = database_settings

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
        
        # Database stores timezone-naive timestamps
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

    # =========================================================================
    # SOLVENCY MODULE DATA
    # =========================================================================

    def get_solvency_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get household solvency data (net worth and debt).

        Returns DataFrame with columns:
        - timestamp
        - household_net_worth (trillions)
        - household_debt (trillions)
        - household_equity_ratio
        """
        df_nw = self.get_fred_series(
            FRED_PLUMBING_SERIES["household_net_worth"], start_date, end_date
        )
        df_debt = self.get_fred_series(
            FRED_PLUMBING_SERIES["household_debt"], start_date, end_date
        )

        if df_nw.empty or df_debt.empty:
            logger.warning("Missing solvency data - run FRED refresh")
            return pd.DataFrame()

        # Merge on timestamp
        df = df_nw.rename(columns={"value": "household_net_worth"})
        df = df.merge(
            df_debt.rename(columns={"value": "household_debt"}),
            on="timestamp",
            how="outer",
        )

        # Convert from millions to trillions (TNWBSHNO and TLBSHNO are in Millions)
        df["household_net_worth"] = df["household_net_worth"] / 1_000_000
        df["household_debt"] = df["household_debt"] / 1_000_000

        # Calculate equity ratio
        df["household_equity_ratio"] = np.where(
            df["household_debt"] > 0,
            df["household_net_worth"] / df["household_debt"],
            0.0,
        )

        # Try to get corporate cash (may not be available)
        df_cash = self.get_fred_series(
            FRED_PLUMBING_SERIES["corporate_cash"], start_date, end_date
        )
        if not df_cash.empty:
            df_cash = df_cash.rename(columns={"value": "corporate_cash"})
            # Convert to trillions (assuming millions or billions depending on series)
            df_cash["corporate_cash"] = df_cash["corporate_cash"] / 1_000_000
            df = df.merge(df_cash, on="timestamp", how="left")
        else:
            df["corporate_cash"] = None

        # Merge Federal Funds Rate (DFF) for policy context - daily series aligned to quarterly
        df_fed = self.get_fred_series(
            FRED_PLUMBING_SERIES["fed_funds"], start_date, end_date
        )
        if not df_fed.empty:
            df_fed = df_fed.rename(columns={"value": "fed_funds"}).sort_values("timestamp")
            df = pd.merge_asof(
                df.sort_values("timestamp"),
                df_fed[["timestamp", "fed_funds"]],
                on="timestamp",
                direction="backward",
                tolerance=pd.Timedelta(days=120),  # ~1 quarter
            )
        else:
            df["fed_funds"] = np.nan

        df = df.sort_values("timestamp").ffill().dropna(subset=["household_net_worth"])
        
        logger.info(f"Solvency data: {len(df)} quarters")
        return df

    # =========================================================================
    # PRODUCTIVITY MODULE DATA
    # =========================================================================

    def get_productivity_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get productivity/labor data.

        Returns DataFrame with columns:
        - timestamp
        - prime_age_lfpr (%)
        - overall_lfpr (%)
        - unemployment (%)
        - real_gdp (trillions)
        - potential_gdp (trillions)
        - output_gap_pct
        """
        series_map = {
            "prime_age_lfpr": FRED_PLUMBING_SERIES["prime_age_lfpr"],
            "overall_lfpr": FRED_PLUMBING_SERIES["overall_lfpr"],
            "unemployment": FRED_PLUMBING_SERIES["unemployment"],
            "real_gdp": FRED_PLUMBING_SERIES["real_gdp"],
            "potential_gdp": FRED_PLUMBING_SERIES["potential_gdp"],
        }

        dfs = {}
        for name, series_id in series_map.items():
            df_series = self.get_fred_series(series_id, start_date, end_date)
            if not df_series.empty:
                dfs[name] = df_series.rename(columns={"value": name})
                logger.debug(f"Fetched {name}: {len(df_series)} rows")
            else:
                logger.warning(f"No data for {name} ({series_id})")

        if not dfs:
            return pd.DataFrame()

        # Merge all series
        df_merged = None
        for name, df_series in dfs.items():
            if df_merged is None:
                df_merged = df_series
            else:
                df_merged = df_merged.merge(df_series, on="timestamp", how="outer")

        if df_merged is None or df_merged.empty:
            return pd.DataFrame()

        # Convert GDP from billions to trillions
        if "real_gdp" in df_merged.columns:
            df_merged["real_gdp"] = df_merged["real_gdp"] / 1_000
        if "potential_gdp" in df_merged.columns:
            df_merged["potential_gdp"] = df_merged["potential_gdp"] / 1_000

        # Calculate output gap
        if "real_gdp" in df_merged.columns and "potential_gdp" in df_merged.columns:
            df_merged["output_gap_pct"] = np.where(
                df_merged["potential_gdp"] > 0,
                ((df_merged["real_gdp"] - df_merged["potential_gdp"]) / df_merged["potential_gdp"]) * 100,
                0.0,
            )

        df_merged = df_merged.sort_values("timestamp").ffill()
        
        logger.info(f"Productivity data: {len(df_merged)} rows")
        return df_merged

    # =========================================================================
    # ASSET INTEGRITY MODULE DATA
    # =========================================================================

    def get_asset_integrity_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get asset integrity data for Tobin's Q calculation.
        
        Uses NCBCEL (market value of corporate equities) and NCBEILQ027S (historical cost)
        as a proxy for Tobin's Q.

        Returns DataFrame with columns:
        - timestamp
        - market_value (trillions)
        - replacement_cost (trillions) 
        - tobins_q
        """
        # Market value of corporate equities
        df_market = self.get_fred_series(
            FRED_PLUMBING_SERIES["market_value_equities"], start_date, end_date
        )
        # Net worth as replacement cost proxy
        df_net_worth = self.get_fred_series(
            FRED_PLUMBING_SERIES["net_worth"], start_date, end_date
        )

        if df_market.empty and df_net_worth.empty:
            logger.warning("Missing asset integrity data - no series available")
            return pd.DataFrame()
        
        # If we only have market cap, use a historical average ratio
        if df_net_worth.empty and not df_market.empty:
            logger.info("Using market cap only with estimated net worth ratio")
            df = df_market.rename(columns={"value": "market_value"})
            # NCBCEL is in millions - convert to trillions
            df["market_value"] = df["market_value"] / 1_000_000
            # Estimate net worth as ~52% of market value (historical average)
            df["replacement_cost"] = df["market_value"] * 0.52
            # Calculate Tobin's Q from estimated replacement cost
            # Q = market_value / replacement_cost = market_value / (market_value * 0.52) = 1 / 0.52 ≈ 1.92
            df["tobins_q"] = np.where(
                df["replacement_cost"] > 0,
                df["market_value"] / df["replacement_cost"],
                0.0,
            )
        else:
            # Merge both series
            df = df_market.rename(columns={"value": "market_value"})
            df = df.merge(
                df_net_worth.rename(columns={"value": "replacement_cost"}),
                on="timestamp",
                how="outer",
            )

            # Both NCBCEL and TNWMVBSNNCB are in millions - convert to trillions
            df["market_value"] = df["market_value"] / 1_000_000
            df["replacement_cost"] = df["replacement_cost"] / 1_000_000

            # Calculate Tobin's Q = Market Value / Net Worth
            df["tobins_q"] = np.where(
                df["replacement_cost"] > 0,
                df["market_value"] / df["replacement_cost"],
                0.0,
            )

        df = df.sort_values("timestamp").ffill().dropna(subset=["market_value"])
        
        logger.info(f"Asset integrity data: {len(df)} rows")
        return df

    # =========================================================================
    # LIQUIDITY MODULE DATA
    # =========================================================================

    def get_liquidity_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get comprehensive liquidity data for historical analysis.
        
        Net Liquidity = Fed Balance Sheet - TGA - Reverse Repo
        
        Returns DataFrame with columns:
        - timestamp
        - fed_balance_sheet (trillions)
        - tga (trillions)
        - reverse_repo (trillions)
        - net_liquidity (trillions)
        - m2 (trillions)
        - m2_velocity
        - m2_yoy_pct (year-over-year % change)
        """
        # Fetch all liquidity series
        df_fed_bs = self.get_fred_series(
            FRED_PLUMBING_SERIES["fed_balance_sheet"], start_date, end_date
        )
        df_tga = self.get_fred_series(
            FRED_PLUMBING_SERIES["tga_balance"], start_date, end_date
        )
        df_rrp = self.get_fred_series(
            FRED_PLUMBING_SERIES["reverse_repo"], start_date, end_date
        )
        df_m2 = self.get_fred_series(
            FRED_PLUMBING_SERIES["m2_money_stock"], start_date, end_date
        )
        df_velocity = self.get_fred_series(
            FRED_PLUMBING_SERIES["m2_velocity"], start_date, end_date
        )
        
        # Log what we got
        logger.info(f"Liquidity data: Fed BS={len(df_fed_bs)}, TGA={len(df_tga)}, RRP={len(df_rrp)}, M2={len(df_m2)}, Velocity={len(df_velocity)}")
        
        # Start with Fed Balance Sheet as base
        if df_fed_bs.empty:
            logger.warning("No Fed Balance Sheet data - returning M2 only")
            if df_m2.empty:
                return pd.DataFrame()
            df = df_m2.rename(columns={"value": "m2"})
            df["m2"] = df["m2"] / 1_000  # Billions to trillions
            df = df.sort_values("timestamp")
            # Calculate M2 YoY
            df["m2_yoy_pct"] = df["m2"].pct_change(periods=12) * 100
            return df
        
        # Build comprehensive liquidity dataframe
        # WALCL is in MILLIONS of dollars
        df = df_fed_bs.rename(columns={"value": "fed_balance_sheet"})
        df["fed_balance_sheet"] = df["fed_balance_sheet"] / 1_000_000  # Millions to trillions
        
        # Merge TGA (WDTGAL is in MILLIONS, convert to trillions)
        if not df_tga.empty:
            df = df.merge(
                df_tga.rename(columns={"value": "tga"}),
                on="timestamp",
                how="outer",
            )
            df["tga"] = df["tga"] / 1_000_000  # Millions to trillions
        else:
            df["tga"] = 0
        
        # Merge Reverse Repo (RRPONTSYD is in BILLIONS, convert to trillions)
        if not df_rrp.empty:
            df = df.merge(
                df_rrp.rename(columns={"value": "reverse_repo"}),
                on="timestamp",
                how="outer",
            )
            df["reverse_repo"] = df["reverse_repo"] / 1_000  # Billions to trillions
        else:
            df["reverse_repo"] = 0
        
        # Merge M2 (M2SL is in BILLIONS, convert to trillions)
        if not df_m2.empty:
            df = df.merge(
                df_m2.rename(columns={"value": "m2"}),
                on="timestamp",
                how="outer",
            )
            df["m2"] = df["m2"] / 1_000  # Billions to trillions
        else:
            df["m2"] = np.nan
        
        # Merge M2 Velocity
        if not df_velocity.empty:
            df = df.merge(
                df_velocity.rename(columns={"value": "m2_velocity"}),
                on="timestamp",
                how="outer",
            )
        else:
            df["m2_velocity"] = np.nan
        
        # Fill missing values and calculate derived metrics
        df = df.sort_values("timestamp").ffill()
        
        # Net Liquidity = Fed BS - TGA - RRP
        df["net_liquidity"] = (
            df["fed_balance_sheet"].fillna(0) 
            - df["tga"].fillna(0) 
            - df["reverse_repo"].fillna(0)
        )
        
        # M2 Year-over-Year % change
        # M2SL is monthly data, calculate YoY using merge_asof for efficiency
        if "m2" in df.columns and df["m2"].notna().any():
            df = df.sort_values("timestamp").reset_index(drop=True)
            
            # Create a clean M2 series with valid values
            m2_clean = df[["timestamp", "m2"]].dropna().copy()
            m2_clean = m2_clean.sort_values("timestamp").reset_index(drop=True)
            
            if len(m2_clean) > 12:  # Need at least a year of data
                # Create a shifted copy: add 365 days to timestamps so we can look "backward"
                # to find values from ~1 year ago
                m2_clean_shifted = m2_clean[["timestamp", "m2"]].copy()
                m2_clean_shifted["timestamp"] = m2_clean_shifted["timestamp"] + pd.Timedelta(days=365)
                m2_clean_shifted = m2_clean_shifted.rename(columns={"m2": "m2_1y_ago"})
                
                # Merge to get 1-year-ago values
                m2_yoy = pd.merge_asof(
                    m2_clean[["timestamp", "m2"]].sort_values("timestamp"),
                    m2_clean_shifted.sort_values("timestamp"),
                    on="timestamp",
                    direction="backward",
                    tolerance=pd.Timedelta(days=45),  # Allow ~6 weeks tolerance
                )
                
                # Calculate YoY %
                m2_yoy["m2_yoy_pct"] = np.where(
                    m2_yoy["m2_1y_ago"] > 0,
                    ((m2_yoy["m2"] - m2_yoy["m2_1y_ago"]) / m2_yoy["m2_1y_ago"]) * 100,
                    np.nan
                )
                
                # Merge YoY back to main dataframe using merge_asof (forward-fills automatically)
                df = pd.merge_asof(
                    df.sort_values("timestamp"),
                    m2_yoy[["timestamp", "m2_yoy_pct"]].dropna().sort_values("timestamp"),
                    on="timestamp",
                    direction="backward",
                )
            else:
                df["m2_yoy_pct"] = np.nan
        else:
            df["m2_yoy_pct"] = np.nan
        
        df = df.dropna(subset=["net_liquidity"])
        
        logger.info(f"Liquidity data: {len(df)} rows, net_liquidity range: {df['net_liquidity'].min():.2f}T to {df['net_liquidity'].max():.2f}T")
        return df

    # =========================================================================
    # INFLATION & EXPECTATIONS (Tier 1 Modern Phillips Curve)
    # =========================================================================

    def get_inflation_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get inflation and inflation expectations data.

        Returns DataFrame with columns:
        - timestamp
        - cpi_headline (index)
        - cpi_core (index)
        - cpi_headline_yoy_pct
        - cpi_core_yoy_pct
        - inflation_expectations_10y (%)
        - inflation_expectations_mich (%)
        - inflation_expectations_5y (%)
        """
        df_cpi = self.get_fred_series(
            FRED_PLUMBING_SERIES["cpi_headline"], start_date, end_date
        )
        df_core = self.get_fred_series(
            FRED_PLUMBING_SERIES["cpi_core"], start_date, end_date
        )
        df_10y = self.get_fred_series(
            FRED_PLUMBING_SERIES["inflation_expectations_10y"], start_date, end_date
        )
        df_mich = self.get_fred_series(
            FRED_PLUMBING_SERIES["inflation_expectations_mich"], start_date, end_date
        )
        df_5y = self.get_fred_series(
            FRED_PLUMBING_SERIES["inflation_expectations_5y"], start_date, end_date
        )

        if df_cpi.empty and df_core.empty:
            logger.warning("No inflation data available")
            return pd.DataFrame()

        # Start with CPI headline
        df = df_cpi.rename(columns={"value": "cpi_headline"})
        if not df_core.empty:
            df = df.merge(
                df_core.rename(columns={"value": "cpi_core"}),
                on="timestamp",
                how="outer",
            )
        else:
            df["cpi_core"] = np.nan

        df = df.sort_values("timestamp").ffill()

        # Ensure one row per month before YoY (handles duplicate timestamps from merge or DB)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.set_index("timestamp").resample("ME").last().dropna(how="all").reset_index()

        # CPI YoY % (monthly data, 12-period lookback)
        for col, yoy_col in [("cpi_headline", "cpi_headline_yoy_pct"), ("cpi_core", "cpi_core_yoy_pct")]:
            if col in df.columns and df[col].notna().any():
                df[yoy_col] = df[col].pct_change(periods=12) * 100
            else:
                df[yoy_col] = np.nan

        # Merge inflation expectations (different frequencies - use merge_asof)
        df = df.sort_values("timestamp").reset_index(drop=True)
        if not df_10y.empty:
            df_10y = df_10y.rename(columns={"value": "inflation_expectations_10y"})
            df = pd.merge_asof(
                df,
                df_10y[["timestamp", "inflation_expectations_10y"]].sort_values("timestamp"),
                on="timestamp",
                direction="backward",
                tolerance=pd.Timedelta(days=7),
            )
        else:
            df["inflation_expectations_10y"] = np.nan

        if not df_mich.empty:
            df_mich = df_mich.rename(columns={"value": "inflation_expectations_mich"})
            df = pd.merge_asof(
                df,
                df_mich[["timestamp", "inflation_expectations_mich"]].sort_values("timestamp"),
                on="timestamp",
                direction="backward",
                tolerance=pd.Timedelta(days=45),
            )
        else:
            df["inflation_expectations_mich"] = np.nan

        if not df_5y.empty:
            df_5y = df_5y.rename(columns={"value": "inflation_expectations_5y"})
            df = pd.merge_asof(
                df,
                df_5y[["timestamp", "inflation_expectations_5y"]].sort_values("timestamp"),
                on="timestamp",
                direction="backward",
                tolerance=pd.Timedelta(days=45),
            )
        else:
            df["inflation_expectations_5y"] = np.nan

        logger.info(f"Inflation data: {len(df)} rows")
        return df

    def get_labor_tightness_data(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Get labor market tightness data (V/U ratio) plus Tier 2: unemployment rate, prime-age LFPR.

        V/U ratio = Job Openings / Unemployed Persons
        Higher ratio = tighter labor market = wage/inflation pressure.

        Returns DataFrame with columns:
        - timestamp
        - job_openings (thousands)
        - unemployed (thousands)
        - vacancy_unemployment_ratio
        - unemployment_rate (%)
        - prime_age_lfpr (%)
        """
        df_jobs = self.get_fred_series(
            FRED_PLUMBING_SERIES["job_openings"], start_date, end_date
        )
        df_unemp = self.get_fred_series(
            FRED_PLUMBING_SERIES["unemployed"], start_date, end_date
        )

        if df_jobs.empty or df_unemp.empty:
            logger.warning("Missing JOLTS or UNEMPLOY data for labor tightness")
            return pd.DataFrame()

        df = df_jobs.rename(columns={"value": "job_openings"})
        df = df.merge(
            df_unemp.rename(columns={"value": "unemployed"}),
            on="timestamp",
            how="outer",
        )
        df = df.sort_values("timestamp").ffill()

        # V/U ratio: Job Openings / Unemployed
        df["vacancy_unemployment_ratio"] = np.where(
            df["unemployed"] > 0,
            df["job_openings"] / df["unemployed"],
            np.nan,
        )

        # Tier 2: Merge unemployment rate (U3) and prime-age LFPR via merge_asof (handles date alignment)
        df = df.sort_values("timestamp").reset_index(drop=True)
        df_unrate = self.get_fred_series(
            FRED_PLUMBING_SERIES["unemployment"], start_date, end_date
        )
        df_lfpr = self.get_fred_series(
            FRED_PLUMBING_SERIES["prime_age_lfpr"], start_date, end_date
        )
        if not df_unrate.empty:
            df_unrate = df_unrate.rename(columns={"value": "unemployment_rate"}).sort_values("timestamp")
            df = pd.merge_asof(
                df, df_unrate[["timestamp", "unemployment_rate"]],
                on="timestamp", direction="nearest", tolerance=pd.Timedelta(days=31)
            )
        else:
            df["unemployment_rate"] = np.nan
        if not df_lfpr.empty:
            df_lfpr = df_lfpr.rename(columns={"value": "prime_age_lfpr"}).sort_values("timestamp")
            df = pd.merge_asof(
                df, df_lfpr[["timestamp", "prime_age_lfpr"]],
                on="timestamp", direction="nearest", tolerance=pd.Timedelta(days=31)
            )
        else:
            df["prime_age_lfpr"] = np.nan

        df = df.dropna(subset=["vacancy_unemployment_ratio"])
        logger.info(f"Labor tightness data: {len(df)} rows, V/U ratio range: {df['vacancy_unemployment_ratio'].min():.2f} to {df['vacancy_unemployment_ratio'].max():.2f}")
        return df

    # =========================================================================
    # DATA FRESHNESS
    # =========================================================================

    def check_data_freshness(self) -> Dict[str, Optional[datetime]]:
        """Check when each key series was last updated."""
        freshness = {}
        key_series = [
            "household_net_worth",
            "household_debt",
            "prime_age_lfpr",
            "real_gdp",
            "potential_gdp",
        ]
        
        for name in key_series:
            series_id = FRED_PLUMBING_SERIES.get(name)
            if series_id:
                result = self.get_latest_fred_value(series_id)
                freshness[name] = result[0] if result else None
        
        return freshness

