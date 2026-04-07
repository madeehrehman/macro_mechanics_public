"""Unified Data Fetcher for Macro Mechanics Dashboard.

Consolidates all data fetching into a single entry point that:
1. Fetches ALL FRED series required by all three features
2. Fetches Yahoo Finance data (MOVE, VIX, Treasury ETFs, SPY)
3. Fetches Shiller historical P/E data
4. Persists everything to the PostgreSQL database

Usage:
    from macro_mechanics.data_ingestion import UnifiedDataFetcher
    
    fetcher = UnifiedDataFetcher(config)
    result = fetcher.fetch_all()
    print(f"Fetched {result.total_rows} data points")
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any

import pandas as pd
from loguru import logger

from macro_mechanics.config import Config, DatabaseSettings, FREDSettings
from macro_mechanics.context.fred_service import FREDIngestionService
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope


# ============================================================================
# CONSOLIDATED DATA SOURCE DEFINITIONS
# ============================================================================

# All FRED series required by all three features.
# Each entry has: name, category, description, freq (d=daily, w=weekly, m=monthly, q=quarterly).
# The freq field drives smart scheduling — only series whose frequency tier is due get fetched.
ALL_FRED_SERIES = {
    # --- ECONOMIC PLUMBING - Solvency (The Cushion) ---
    "TNWBSHNO":  {"name": "HOUSEHOLD_NET_WORTH",           "category": "solvency",        "freq": "q", "description": "Household Net Worth (Quarterly, Billions)"},
    "TLBSHNO":   {"name": "HOUSEHOLD_TOTAL_LIABILITIES",   "category": "solvency",        "freq": "q", "description": "Household Total Liabilities (Quarterly)"},
    "QFRTCASHINFUSNO": {"name": "CORPORATE_CASH",          "category": "solvency",        "freq": "q", "description": "Corporate Cash Holdings (Quarterly)"},
    # --- ECONOMIC PLUMBING - Productivity (The Engine) ---
    "LNS11300060": {"name": "PRIME_AGE_LFPR",              "category": "productivity",     "freq": "m", "description": "Prime-Age (25-54) Labor Force Participation Rate"},
    "CIVPART":     {"name": "OVERALL_LFPR",                "category": "productivity",     "freq": "m", "description": "Overall Labor Force Participation Rate"},
    "UNRATE":      {"name": "UNEMPLOYMENT_RATE",           "category": "productivity",     "freq": "m", "description": "Unemployment Rate U3"},
    "GDPC1":       {"name": "REAL_GDP",                    "category": "productivity",     "freq": "q", "description": "Real GDP (Quarterly, Billions)"},
    "GDPPOT":      {"name": "POTENTIAL_GDP",               "category": "productivity",     "freq": "q", "description": "Potential GDP (Quarterly, Billions)"},
    "JTSJOL":      {"name": "JOB_OPENINGS_TOTAL",          "category": "productivity",     "freq": "m", "description": "Job Openings Total Nonfarm (JOLTS)"},
    "UNEMPLOY":    {"name": "UNEMPLOYED_PERSONS",          "category": "productivity",     "freq": "m", "description": "Unemployed Persons (thousands)"},
    "MICH":        {"name": "MICHIGAN_INFLATION_EXPECTATION","category": "inflation",       "freq": "m", "description": "Michigan 1-Year Inflation Expectation"},
    "EXPINF5YR":   {"name": "CLEVELAND_FED_5Y_INFLATION_EXPECTATION","category": "inflation","freq": "m", "description": "Cleveland Fed 5-Year Expected Inflation"},
    # --- ECONOMIC PLUMBING - Asset Integrity (The Foundation) ---
    "NCBCEL":      {"name": "CORP_EQUITY_MARKET_VALUE",    "category": "asset_integrity",  "freq": "q", "description": "Nonfinancial Corporate Equities Market Value"},
    "TNWMVBSNNCB": {"name": "CORP_NET_WORTH",             "category": "asset_integrity",  "freq": "q", "description": "Net Worth of Nonfinancial Corporate Business"},
    # --- ECONOMIC PLUMBING - Liquidity (The Pipes) ---
    "WALCL":       {"name": "FED_TOTAL_ASSETS",            "category": "liquidity",        "freq": "w", "description": "Fed Total Assets (Weekly)"},
    "WDTGAL":      {"name": "TREASURY_GENERAL_ACCOUNT",    "category": "liquidity",        "freq": "w", "description": "Treasury General Account TGA (Weekly)"},
    "RRPONTSYD":   {"name": "REVERSE_REPO",                "category": "liquidity",        "freq": "d", "description": "Reverse Repo ON RRP (Daily)"},
    "M2SL":        {"name": "M2_MONEY_STOCK",              "category": "liquidity",        "freq": "m", "description": "M2 Money Supply (Monthly)"},
    "M2V":         {"name": "M2_VELOCITY",                 "category": "liquidity",        "freq": "q", "description": "Velocity of M2 (Quarterly)"},
    "DFF":         {"name": "FED_FUNDS_EFFECTIVE",          "category": "liquidity",        "freq": "d", "description": "Effective Federal Funds Rate (Daily)"},
    # --- ECONOMIC PLUMBING - Stress Indicators ---
    "STLFSI2":     {"name": "FINANCIAL_STRESS_INDEX",       "category": "stress",           "freq": "w", "description": "St. Louis Fed Financial Stress Index"},
    "TEDRATE":     {"name": "TED_SPREAD",                  "category": "stress",           "freq": "d", "description": "TED Spread (3M LIBOR - 3M T-Bill)"},
    "BAMLH0A0HYM2":{"name": "HIGH_YIELD_SPREAD",           "category": "stress",           "freq": "d", "description": "ICE BofA US High Yield OAS"},
    "BAMLC0A0CM":  {"name": "IG_SPREAD",                   "category": "stress",           "freq": "d", "description": "ICE BofA US Corporate IG OAS"},
    "T10YIE":      {"name": "BREAKEVEN_10Y",               "category": "stress",           "freq": "d", "description": "10-Year Breakeven Inflation Rate"},
    # --- WEALTH EFFECT - Household Balance Sheet (Z.1 B.103) ---
    "BOGZ1FL193064005Q": {"name": "HOUSEHOLD_CORPORATE_EQUITIES","category": "wealth_effect","freq": "q", "description": "Household Corporate Equities (Quarterly)"},
    "BOGZ1FL155035013Q": {"name": "HOUSEHOLD_REAL_ESTATE",      "category": "wealth_effect","freq": "q", "description": "Household Real Estate (Quarterly)"},
    "TABSHNO":     {"name": "HOUSEHOLD_TOTAL_ASSETS",      "category": "wealth_effect",    "freq": "q", "description": "Household Total Assets (Quarterly)"},
    "HNOPFAQ027S": {"name": "HOUSEHOLD_PENSION_ENTITLEMENTS","category": "wealth_effect",   "freq": "q", "description": "Household Pension Entitlements"},
    "BOGZ1FL193020005Q": {"name": "HOUSEHOLD_CHECKABLE_DEPOSITS","category": "wealth_effect","freq": "q", "description": "Household Checkable Deposits"},
    "BOGZ1FL193030205Q": {"name": "HOUSEHOLD_TIME_SAVINGS_DEPOSITS","category": "wealth_effect","freq": "q", "description": "Household Time/Savings Deposits"},
    "HCCSDODNS":   {"name": "HOUSEHOLD_CONSUMER_CREDIT",   "category": "wealth_effect",    "freq": "q", "description": "Household Consumer Credit"},
    "HHMSDODNS":   {"name": "HOUSEHOLD_MORTGAGES",         "category": "wealth_effect",    "freq": "q", "description": "Household Residential Mortgages"},
    # --- WEALTH EFFECT - ERP Calculation ---
    "GS10":        {"name": "TREASURY_10Y_CMR",            "category": "erp",              "freq": "m", "description": "10-Year Treasury Constant Maturity Rate"},
    "BAMLHYH0A0HYM2TRIV": {"name": "HY_INDEX_TOTAL_RETURN","category": "erp",             "freq": "d", "description": "ICE BofA US High Yield Index TR"},
    # --- WEALTH EFFECT - Regime Classification ---
    "DGS2":        {"name": "US_2Y_YIELD",                 "category": "regime",           "freq": "d", "description": "2-Year Treasury Yield (Daily)"},
    "DGS3MO":      {"name": "US_3M_YIELD",                 "category": "regime",           "freq": "d", "description": "3-Month Treasury Yield (Daily)"},
    "DGS6MO":      {"name": "US_6M_YIELD",                 "category": "regime",           "freq": "d", "description": "6-Month Treasury Yield (Daily)"},
    "DGS10":       {"name": "US_10Y_YIELD",                "category": "regime",           "freq": "d", "description": "10-Year Treasury Yield (Daily)"},
    "T10Y2Y":      {"name": "YC_SPREAD_10Y2Y",             "category": "regime",           "freq": "d", "description": "Yield Curve Spread 10Y-2Y"},
    "T10Y3M":      {"name": "YC_SPREAD_10Y3M",             "category": "regime",           "freq": "d", "description": "Yield Curve Spread 10Y-3M (Recession Indicator)"},
    "CPIAUCSL":    {"name": "CPI_ALL_ITEMS_SA",            "category": "regime",           "freq": "m", "description": "CPI All Urban Consumers (Monthly)"},
    "CPILFESL":    {"name": "CPI_CORE_LESS_FOOD_ENERGY",   "category": "regime",           "freq": "m", "description": "Core CPI Less Food & Energy"},
    # --- MONEY SUPPLY - Additional Series ---
    "BOGMBASE":    {"name": "MONETARY_BASE",               "category": "money_supply",     "freq": "w", "description": "Monetary Base (Weekly)"},
    "FEDFUNDS":    {"name": "FED_FUNDS_RATE",              "category": "money_supply",     "freq": "m", "description": "Effective Federal Funds Rate"},
    "SOFR":        {"name": "SOFR_RATE",                   "category": "money_supply",     "freq": "d", "description": "SOFR Rate (Daily)"},
    # --- TREASURY YIELD CURVE (Complete) ---
    "DGS1":        {"name": "US_1Y_YIELD",                 "category": "treasury",         "freq": "d", "description": "1-Year Treasury Yield"},
    "DGS5":        {"name": "US_5Y_YIELD",                 "category": "treasury",         "freq": "d", "description": "5-Year Treasury Yield"},
    "DGS20":       {"name": "US_20Y_YIELD",                "category": "treasury",         "freq": "d", "description": "20-Year Treasury Yield"},
    "DGS30":       {"name": "US_30Y_YIELD",                "category": "treasury",         "freq": "d", "description": "30-Year Treasury Yield"},
}

# Minimum hours between fetches for each frequency tier.
# Only series in a tier whose interval has elapsed will be sent to FRED.
FREQ_MIN_HOURS: Dict[str, int] = {
    "d": 6,       # Daily series: every 6 hours
    "w": 72,      # Weekly series: every 3 days
    "m": 24 * 14, # Monthly series: every 2 weeks
    "q": 24 * 45, # Quarterly series: every 45 days
}

# Yahoo Finance tickers for market data
YFINANCE_TICKERS = {
    "^MOVE": {"name": "MOVE_INDEX", "category": "volatility", "description": "Bond Volatility Index"},
    "^VIX": {"name": "VIX_INDEX", "category": "volatility", "description": "Equity Volatility Index"},
    "TLT": {"name": "TLT_ETF", "category": "treasury_etf", "description": "20+ Year Treasury Bond ETF"},
    "IEF": {"name": "IEF_ETF", "category": "treasury_etf", "description": "7-10 Year Treasury Bond ETF"},
    "SHY": {"name": "SHY_ETF", "category": "treasury_etf", "description": "1-3 Year Treasury Bond ETF"},
    "SPY": {"name": "SPY_ETF", "category": "equity", "description": "S&P 500 ETF"},
    # Commodities (Early Warning Sensors)
    "HG=F": {"name": "COPPER_FUTURES", "category": "commodity", "description": "Copper Futures (HG)"},
    "CL=F": {"name": "CRUDE_OIL_FUTURES", "category": "commodity", "description": "Crude Oil Futures (WTI)"},
    "GC=F": {"name": "GOLD_FUTURES", "category": "commodity", "description": "Gold Futures"},
    # Crypto (Liquidity Canary)
    "BTC-USD": {"name": "BITCOIN_USD", "category": "crypto", "description": "Bitcoin USD"},
    # Sector ETFs (Sector Rotation)
    "XLY": {"name": "XLY_ETF", "category": "sector", "description": "Consumer Discretionary ETF"},
    "XLP": {"name": "XLP_ETF", "category": "sector", "description": "Consumer Staples ETF"},
    "XLK": {"name": "XLK_ETF", "category": "sector", "description": "Technology ETF"},
    "XLF": {"name": "XLF_ETF", "category": "sector", "description": "Financials ETF"},
    "XLU": {"name": "XLU_ETF", "category": "sector", "description": "Utilities ETF"},
    "XLI": {"name": "XLI_ETF", "category": "sector", "description": "Industrials ETF"},
    "XME": {"name": "XME_ETF", "category": "sector", "description": "Metals & Mining ETF"},
    "RSP": {"name": "RSP_ETF", "category": "sector", "description": "Equal-Weight S&P 500 ETF"},
}


@dataclass
class DataIngestionResult:
    """Result of a unified data ingestion run."""
    
    started_at: datetime
    completed_at: Optional[datetime] = None
    
    # FRED results
    fred_series_attempted: int = 0
    fred_series_success: int = 0
    fred_rows_fetched: int = 0
    fred_errors: List[str] = field(default_factory=list)
    
    # yfinance results
    yfinance_tickers_attempted: int = 0
    yfinance_tickers_success: int = 0
    yfinance_rows_fetched: int = 0
    yfinance_errors: List[str] = field(default_factory=list)
    
    # Shiller results
    shiller_rows_fetched: int = 0
    shiller_error: Optional[str] = None
    
    @property
    def total_rows(self) -> int:
        return self.fred_rows_fetched + self.yfinance_rows_fetched + self.shiller_rows_fetched
    
    @property
    def success(self) -> bool:
        return len(self.fred_errors) == 0 and len(self.yfinance_errors) == 0 and self.shiller_error is None
    
    @property
    def duration_seconds(self) -> Optional[float]:
        if self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_seconds": self.duration_seconds,
            "total_rows": self.total_rows,
            "success": self.success,
            "fred": {
                "series_attempted": self.fred_series_attempted,
                "series_success": self.fred_series_success,
                "rows_fetched": self.fred_rows_fetched,
                "errors": self.fred_errors,
            },
            "yfinance": {
                "tickers_attempted": self.yfinance_tickers_attempted,
                "tickers_success": self.yfinance_tickers_success,
                "rows_fetched": self.yfinance_rows_fetched,
                "errors": self.yfinance_errors,
            },
            "shiller": {
                "rows_fetched": self.shiller_rows_fetched,
                "error": self.shiller_error,
            },
        }


# In-memory cache: tracks the last time each frequency tier was actually fetched.
# Persists across scheduler runs within the same process.
_tier_last_fetched: Dict[str, datetime] = {}


def _group_fred_by_freq() -> Dict[str, List[str]]:
    """Group FRED series IDs by their publication frequency."""
    groups: Dict[str, List[str]] = {}
    for sid, meta in ALL_FRED_SERIES.items():
        freq = meta.get("freq", "d")
        groups.setdefault(freq, []).append(sid)
    return groups


class UnifiedDataFetcher:
    """
    Unified data fetcher that consolidates all data sources.
    
    This class provides a single entry point to fetch and persist all data
    required by the Macro Mechanics dashboard features.
    """
    
    def __init__(self, config: Config):
        self.config = config
        self.database_settings = config.database
        self.fred_settings = config.fred
        
    def fetch_all(
        self,
        days_back: int = 365 * 10,
        force_refresh: bool = False,
        force_fetch_all: bool = False,
    ) -> DataIngestionResult:
        """
        Fetch all data from all sources and persist to database.
        
        Args:
            days_back: Number of days of historical data to fetch (default: 10 years)
            force_refresh: If True, enables incremental refresh mode:
                - Checks latest timestamp in database for each series
                - Fetches from the day after latest data (incremental)
                - If False, fetches from (now - days_back) regardless of existing data
            force_fetch_all: If True, bypasses smart scheduling for all sources:
                - Fetches all FRED series regardless of frequency
                - Fetches all yfinance tickers regardless of last fetch time
                - Fetches Shiller data regardless of last fetch time
            
        Returns:
            DataIngestionResult with summary of fetched data
        """
        result = DataIngestionResult(started_at=datetime.now(timezone.utc))
        
        logger.info("=" * 60)
        logger.info("UNIFIED DATA INGESTION - Starting")
        if force_fetch_all:
            logger.info("  Mode: FORCE FETCH ALL (smart scheduling disabled)")
        else:
            logger.info("  Mode: SMART SCHEDULING (skipping recently fetched data)")
        logger.info("=" * 60)
        
        # 1. Fetch FRED data
        logger.info("\n[1/3] Fetching FRED data...")
        self._fetch_fred_data(result, days_back, force_refresh, force_fetch_all=force_fetch_all)
        
        # 2. Fetch yfinance data
        logger.info("\n[2/3] Fetching Yahoo Finance data...")
        self._fetch_yfinance_data(result, days_back, force_fetch_all=force_fetch_all)
        
        # 3. Fetch Shiller data
        logger.info("\n[3/3] Fetching Shiller P/E data...")
        self._fetch_shiller_data(result, force_fetch=force_fetch_all)
        
        result.completed_at = datetime.now(timezone.utc)
        
        # Summary
        logger.info("\n" + "=" * 60)
        logger.info("UNIFIED DATA INGESTION - Complete")
        logger.info(f"  Duration: {result.duration_seconds:.1f}s")
        logger.info(f"  Total rows: {result.total_rows:,}")
        logger.info(f"  FRED: {result.fred_rows_fetched:,} rows ({result.fred_series_success}/{result.fred_series_attempted} series)")
        logger.info(f"  yfinance: {result.yfinance_rows_fetched:,} rows ({result.yfinance_tickers_success}/{result.yfinance_tickers_attempted} tickers)")
        logger.info(f"  Shiller: {result.shiller_rows_fetched:,} rows")
        logger.info("=" * 60)
        
        return result
    
    def _fetch_fred_data(
        self,
        result: DataIngestionResult,
        days_back: int,
        force_refresh: bool,
        force_fetch_all: bool = False,
    ) -> None:
        """Fetch FRED series using frequency-tiered scheduling.

        Only tiers whose minimum interval has elapsed are sent to the API.
        This avoids hitting FRED for quarterly data every 15 minutes.
        """
        if not self.fred_settings.api_key:
            logger.warning("FRED API key not configured - skipping FRED data fetch")
            result.fred_errors.append("FRED API key not configured")
            return

        now = datetime.now(timezone.utc)
        groups = _group_fred_by_freq()

        # Determine which frequency tiers are due
        series_to_fetch: List[str] = []
        skipped_tiers: List[str] = []

        for freq, sids in groups.items():
            if force_fetch_all:
                series_to_fetch.extend(sids)
                continue
            min_hours = FREQ_MIN_HOURS.get(freq, 6)
            last = _tier_last_fetched.get(freq)
            if last and (now - last).total_seconds() < min_hours * 3600:
                skipped_tiers.append(f"{freq}({len(sids)} series, next in {min_hours - int((now - last).total_seconds() / 3600)}h)")
                continue
            series_to_fetch.extend(sids)
            _tier_last_fetched[freq] = now

        if skipped_tiers:
            logger.info(f"  FRED tiers skipped (not due): {', '.join(skipped_tiers)}")

        if not series_to_fetch:
            logger.info("  FRED: all tiers recently fetched — nothing to do")
            return

        result.fred_series_attempted = len(series_to_fetch)
        logger.info(f"  Fetching {len(series_to_fetch)}/{len(ALL_FRED_SERIES)} FRED series (tiers due)...")

        try:
            fred_service = FREDIngestionService(self.fred_settings, self.database_settings)
            start_date = now - timedelta(days=days_back)

            total_rows = fred_service.sync(
                series_ids=series_to_fetch,
                start=start_date,
                refresh=force_refresh,
                backfill_days_override=days_back,
                force_fetch=force_fetch_all,
            )

            result.fred_rows_fetched = total_rows
            result.fred_series_success = len(series_to_fetch)
            logger.info(f"  FRED: {total_rows:,} rows fetched")
            fred_service.close()

        except Exception as e:
            logger.error(f"  FRED fetch failed: {e}")
            result.fred_errors.append(str(e))
    
    def _fetch_yfinance_data(
        self,
        result: DataIngestionResult,
        days_back: int,
        force_fetch_all: bool = False,
    ) -> None:
        """Fetch yfinance data using batch download for speed."""
        try:
            import yfinance as yf
        except ImportError:
            logger.warning("yfinance not installed - skipping market data fetch")
            result.yfinance_errors.append("yfinance not installed")
            return

        result.yfinance_tickers_attempted = len(YFINANCE_TICKERS)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)

        # Filter to tickers that are due
        tickers_to_fetch: Dict[str, dict] = {}
        skipped_tickers: List[str] = []

        for ticker, info in YFINANCE_TICKERS.items():
            if not force_fetch_all and not self._should_fetch_yfinance_ticker(ticker):
                skipped_tickers.append(ticker)
                continue
            tickers_to_fetch[ticker] = info

        if skipped_tickers:
            logger.info(
                f"  Skipped {len(skipped_tickers)} yfinance tickers (recently fetched)"
            )

        if not tickers_to_fetch:
            logger.info("  yfinance: all tickers recently fetched — nothing to do")
            return

        ticker_list = list(tickers_to_fetch.keys())
        logger.info(f"  Batch-downloading {len(ticker_list)} yfinance tickers...")

        try:
            batch_df = yf.download(
                ticker_list,
                start=start_date,
                end=end_date,
                group_by="ticker",
                progress=False,
                threads=True,
            )
        except Exception as e:
            logger.error(f"  yfinance batch download failed: {e}")
            result.yfinance_errors.append(f"Batch download: {str(e)}")
            return

        for ticker, info in tickers_to_fetch.items():
            try:
                if len(ticker_list) == 1:
                    df = batch_df
                else:
                    df = batch_df[ticker] if ticker in batch_df.columns.get_level_values(0) else pd.DataFrame()

                if df is None or df.empty or (hasattr(df, "dropna") and df.dropna(how="all").empty):
                    logger.warning(f"  No data for {ticker}")
                    result.yfinance_errors.append(f"No data for {ticker}")
                    continue

                rows_persisted = self._persist_yfinance_data(
                    ticker=ticker,
                    series_name=info["name"],
                    df=df,
                    source="yfinance",
                )
                result.yfinance_rows_fetched += rows_persisted
                result.yfinance_tickers_success += 1
                logger.info(f"  {ticker}: {rows_persisted:,} rows")

            except Exception as e:
                logger.error(f"  Failed to persist {ticker}: {e}")
                result.yfinance_errors.append(f"{ticker}: {str(e)}")
    
    def _persist_yfinance_data(
        self,
        ticker: str,
        series_name: str,
        df: pd.DataFrame,
        source: str = "yfinance",
    ) -> int:
        """
        Persist yfinance data to the macro_series_values table.
        
        We store:
        - Close price as the primary value
        - Volume in a separate series (if available)
        """
        if df.empty:
            logger.warning(f"  Empty dataframe for {ticker}")
            return 0
            
        logger.debug(f"  Persisting {len(df)} rows for {ticker}, columns: {list(df.columns)}")
        
        rows_to_insert = []
        close_series_id = f"{ticker}_CLOSE"
        vol_series_id = f"{ticker}_VOLUME"
        
        for idx, row in df.iterrows():
            timestamp = idx.to_pydatetime()
            if timestamp.tzinfo is not None:
                timestamp = timestamp.replace(tzinfo=None)
            
            # Store Close price
            if 'Close' in row and pd.notna(row['Close']):
                rows_to_insert.append({
                    'series_id': close_series_id,
                    'series_name': f"{series_name}_CLOSE",
                    'timestamp': timestamp,
                    'value': float(row['Close']),
                    'source': source,
                })
            
            # Store Volume (if available)
            if 'Volume' in row and pd.notna(row['Volume']) and row['Volume'] > 0:
                rows_to_insert.append({
                    'series_id': vol_series_id,
                    'series_name': f"{series_name}_VOLUME",
                    'timestamp': timestamp,
                    'value': float(row['Volume']),
                    'source': source,
                })
        
        if not rows_to_insert:
            logger.warning(f"  No valid rows to insert for {ticker}")
            return 0
        
        # Batch upsert using PostgreSQL ON CONFLICT
        from sqlalchemy.dialects.postgresql import insert
        
        with marketdata_session_scope(self.database_settings) as session:
            stmt = insert(MacroSeriesValue).values(rows_to_insert)
            stmt = stmt.on_conflict_do_update(
                index_elements=['series_id', 'timestamp'],
                set_={
                    'value': stmt.excluded.value,
                    'source': stmt.excluded.source,
                }
            )
            session.execute(stmt)
            session.commit()
        
        logger.debug(f"  Upserted {len(rows_to_insert)} rows for {ticker}")
        return len(rows_to_insert)
    
    def _fetch_shiller_data(
        self, 
        result: DataIngestionResult,
        force_fetch: bool = False,
    ) -> None:
        """
        Fetch Shiller P/E data and persist to database.
        
        Args:
            result: DataIngestionResult to update with fetch results
            force_fetch: If True, bypasses smart scheduling (fetches regardless of last fetch time)
        """
        # Smart scheduling: Shiller data is monthly historical data, rarely updated
        # Check if we need to fetch (if > 30 days since last fetch, or never fetched)
        if not force_fetch and not self._should_fetch_shiller_data():
            logger.info("  Skipping Shiller data (recently fetched, updated infrequently)")
            return
        
        try:
            from macro_mechanics.wealth_effect.historical_pe import fetch_shiller_data
            
            df = fetch_shiller_data(force_refresh=True)
            
            if df is None or df.empty:
                logger.warning("  ⚠ No Shiller data returned")
                result.shiller_error = "No data returned from Shiller source"
                return
            
            # Persist to database
            rows_persisted = self._persist_shiller_data(df)
            result.shiller_rows_fetched = rows_persisted
            logger.info(f"  ✓ Shiller: {rows_persisted:,} rows")
            
        except Exception as e:
            logger.error(f"  ✗ Failed to fetch Shiller data: {e}")
            result.shiller_error = str(e)
    
    def _persist_shiller_data(self, df: pd.DataFrame) -> int:
        """Persist Shiller data to the macro_series_values table."""
        if df.empty:
            logger.warning("  Empty Shiller dataframe")
            return 0
            
        logger.debug(f"  Persisting {len(df)} Shiller rows, columns: {list(df.columns)}")
        
        # Map Shiller columns to series IDs (only columns that exist in fetch_shiller_data output)
        column_mapping = {
            "pe10": ("SHILLER_CAPE", "Shiller CAPE (P/E10)"),
            "pe": ("SHILLER_PE", "Shiller Traditional P/E"),
            "price": ("SHILLER_SP500_PRICE", "S&P 500 Price (Shiller)"),
            "earnings": ("SHILLER_SP500_EARNINGS", "S&P 500 Earnings (Shiller)"),
            "rate_gs10": ("SHILLER_GS10", "10Y Treasury Rate (Shiller)"),
            "earnings_yield": ("SHILLER_EARNINGS_YIELD", "Earnings Yield (Shiller)"),
        }
        
        rows_to_insert = []
        
        for _, row in df.iterrows():
            timestamp = row.get('date')
            if timestamp is None:
                continue
            if hasattr(timestamp, 'to_pydatetime'):
                timestamp = timestamp.to_pydatetime()
            if hasattr(timestamp, 'tzinfo') and timestamp.tzinfo is not None:
                timestamp = timestamp.replace(tzinfo=None)
            
            for col, (series_id, series_name) in column_mapping.items():
                if col in df.columns and pd.notna(row.get(col)):
                    rows_to_insert.append({
                        'series_id': series_id,
                        'series_name': series_name,
                        'timestamp': timestamp,
                        'value': float(row[col]),
                        'source': 'shiller',
                    })
        
        if not rows_to_insert:
            logger.warning("  No valid Shiller rows to insert")
            return 0
        
        # Batch upsert using PostgreSQL ON CONFLICT
        from sqlalchemy.dialects.postgresql import insert
        
        with marketdata_session_scope(self.database_settings) as session:
            # Insert in batches of 1000 to avoid memory issues
            batch_size = 1000
            for i in range(0, len(rows_to_insert), batch_size):
                batch = rows_to_insert[i:i + batch_size]
                stmt = insert(MacroSeriesValue).values(batch)
                stmt = stmt.on_conflict_do_update(
                    index_elements=['series_id', 'timestamp'],
                    set_={
                        'value': stmt.excluded.value,
                        'source': stmt.excluded.source,
                    }
                )
                session.execute(stmt)
            session.commit()
        
        logger.debug(f"  Upserted {len(rows_to_insert)} Shiller rows")
        return len(rows_to_insert)
    
    def get_data_freshness(self) -> Dict[str, Dict[str, Any]]:
        """
        Check freshness of all data sources.
        
        Returns:
            Dict with freshness info for each data source
        """
        freshness = {
            "fred": {},
            "yfinance": {},
            "shiller": {},
        }
        
        with marketdata_session_scope(self.database_settings) as session:
            # Check FRED series
            for series_id in list(ALL_FRED_SERIES.keys())[:5]:  # Sample a few
                result = session.query(
                    MacroSeriesValue.timestamp
                ).filter(
                    MacroSeriesValue.series_id == series_id
                ).order_by(
                    MacroSeriesValue.timestamp.desc()
                ).first()
                
                freshness["fred"][series_id] = {
                    "latest": result[0].isoformat() if result else None,
                }
            
            # Check yfinance series
            for ticker in YFINANCE_TICKERS.keys():
                series_id = f"{ticker}_CLOSE"
                result = session.query(
                    MacroSeriesValue.timestamp
                ).filter(
                    MacroSeriesValue.series_id == series_id
                ).order_by(
                    MacroSeriesValue.timestamp.desc()
                ).first()
                
                freshness["yfinance"][ticker] = {
                    "latest": result[0].isoformat() if result else None,
                }
            
            # Check Shiller
            result = session.query(
                MacroSeriesValue.timestamp
            ).filter(
                MacroSeriesValue.series_id == "SHILLER_CAPE"
            ).order_by(
                MacroSeriesValue.timestamp.desc()
            ).first()
            
            freshness["shiller"]["CAPE"] = {
                "latest": result[0].isoformat() if result else None,
            }
        
        return freshness
    
    def _should_fetch_yfinance_ticker(self, ticker: str, min_hours: int = 18) -> bool:
        """
        Check if a yfinance ticker should be fetched based on last fetch time.
        
        Args:
            ticker: Ticker symbol (e.g., "SPY", "^VIX")
            min_hours: Minimum hours since last fetch (default: 18 hours for daily data)
        
        Returns:
            True if should fetch, False if recently fetched
        """
        from macro_mechanics.context.storage import ContextStorage
        
        storage = ContextStorage(self.database_settings)
        close_series_id = f"{ticker}_CLOSE"
        
        last_ts = storage.latest_macro_series_timestamp(close_series_id)
        if not last_ts:
            # No data exists - should fetch
            return True
        
        # Normalize to UTC if timezone-naive
        if last_ts.tzinfo is None:
            last_ts = last_ts.replace(tzinfo=timezone.utc)
        else:
            last_ts = last_ts.astimezone(timezone.utc)
        
        now = datetime.now(timezone.utc)
        hours_since_last_fetch = (now - last_ts).total_seconds() / 3600
        
        should_fetch = hours_since_last_fetch >= min_hours
        
        if not should_fetch:
            logger.debug(
                "  Skipping {} (last fetch {} hours ago, min={} hours)",
                ticker,
                int(hours_since_last_fetch),
                min_hours
            )
        
        return should_fetch
    
    def _should_fetch_shiller_data(self, min_days: int = 30) -> bool:
        """
        Check if Shiller data should be fetched based on last fetch time.
        
        Shiller data is monthly historical data that's updated infrequently,
        so we check less often than daily data.
        
        Args:
            min_days: Minimum days since last fetch (default: 30 days)
        
        Returns:
            True if should fetch, False if recently fetched
        """
        from macro_mechanics.context.storage import ContextStorage
        
        storage = ContextStorage(self.database_settings)
        
        # Check latest timestamp for SHILLER_CAPE (representative of all Shiller series)
        last_ts = storage.latest_macro_series_timestamp("SHILLER_CAPE")
        if not last_ts:
            # No data exists - should fetch
            return True
        
        # Normalize to UTC if timezone-naive
        if last_ts.tzinfo is None:
            last_ts = last_ts.replace(tzinfo=timezone.utc)
        else:
            last_ts = last_ts.astimezone(timezone.utc)
        
        now = datetime.now(timezone.utc)
        days_since_last_fetch = (now - last_ts).days
        
        should_fetch = days_since_last_fetch >= min_days
        
        if not should_fetch:
            logger.debug(
                "  Shiller data recently fetched ({} days ago, min={} days)",
                days_since_last_fetch,
                min_days
            )
        
        return should_fetch


# Convenience function for one-liner usage
def fetch_all_data(config: Config, days_back: int = 365 * 10) -> DataIngestionResult:
    """
    Convenience function to fetch all data in one call.
    
    Args:
        config: Application configuration
        days_back: Days of historical data to fetch
        
    Returns:
        DataIngestionResult
    """
    fetcher = UnifiedDataFetcher(config)
    return fetcher.fetch_all(days_back=days_back)

