"""Configuration management for the screener."""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# NOTE: Context feeds originally used IBKR for real-time data.
# The macro_mechanics dashboard now uses free public data sources exclusively.
# This config is kept for potential future private screener use.
DEFAULT_CONTEXT_FEEDS: List[Dict[str, Any]] = []

DEFAULT_FRED_SERIES: List[Dict[str, Any]] = [
    {
        "series_id": "DGS2",
        "name": "US_2Y_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
    },
    {
        "series_id": "DGS10",
        "name": "US_10Y_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
    },
    {
        "series_id": "T10Y2Y",
        "name": "YC_SPREAD_10Y2Y",
        "frequency": "d",
        "units": "lin",
        "transform": None,
    },
    {
        "series_id": "DFF",
        "name": "FED_FUNDS_EFFECTIVE",
        "frequency": "d",
        "units": "lin",
        "transform": None,
    },
    {
        "series_id": "SOFR",
        "name": "SOFR_RATE",
        "frequency": "d",
        "units": "lin",
        "transform": None,
    },
    {
        "series_id": "CPIAUCSL",
        "name": "CPI_ALL_ITEMS_SA",
        "frequency": "m",
        "units": "lin",
        "transform": None,
    },
    # Core CPI (Monthly, for regime classification)
    {
        "series_id": "CPILFESL",
        "name": "CPI_CORE_LESS_FOOD_ENERGY",
        "frequency": "m",
        "units": "lin",
        "transform": None,
        "metadata": {"category": "regime", "description": "Core CPI (Less Food & Energy)"},
    },
    # Short-term Treasury Yields (Daily, for yield curve spreads)
    {
        "series_id": "DGS6MO",
        "name": "US_6M_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
        "metadata": {"category": "regime", "description": "6-Month Treasury Yield"},
    },
    {
        "series_id": "DGS3MO",
        "name": "US_3M_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
        "metadata": {"category": "regime", "description": "3-Month Treasury Yield"},
    },
    # Wealth Effect Module - Household Balance Sheet Data (Quarterly, Fed Flow of Funds)
    # Note: Flow of Funds series don't support frequency transformation - use native frequency
    # IMPORTANT: Use "Q" suffix for quarterly data (not "A" which is annual)
    {
        "series_id": "BOGZ1FL193064005Q",
        "name": "HOUSEHOLD_CORPORATE_EQUITIES",
        "frequency": None,  # Native quarterly, no transformation
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Corporate Equities and Mutual Fund Shares"},
    },
    {
        "series_id": "BOGZ1FL155035013Q",
        "name": "HOUSEHOLD_REAL_ESTATE",
        "frequency": None,  # Native quarterly, no transformation
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Real Estate Market Value"},
    },
    {
        "series_id": "TNWBSHNO",
        "name": "HOUSEHOLD_NET_WORTH",
        "frequency": None,  # Native quarterly, no transformation
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Net Worth"},
    },
    # NEW Z.1 B.103 Series - Expanded Household Balance Sheet
    {
        "series_id": "TABSHNO",
        "name": "HOUSEHOLD_TOTAL_ASSETS",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Total Assets (B.103 Line 1)"},
    },
    {
        "series_id": "TLBSHNO",
        "name": "HOUSEHOLD_TOTAL_LIABILITIES",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Total Liabilities (B.103 Line 41)"},
    },
    # Pension Entitlements - CORRECTED series ID (old BOGZ1FL153050005Q was invalid)
    {
        "series_id": "HNOPFAQ027S",
        "name": "HOUSEHOLD_PENSION_ENTITLEMENTS",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Pension Entitlements (Millions)"},
    },
    # Checkable Deposits - CORRECTED series ID (old BOGZ1FL153030005Q was invalid)
    {
        "series_id": "BOGZ1FL193020005Q",
        "name": "HOUSEHOLD_CHECKABLE_DEPOSITS",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Checkable Deposits and Currency (Millions)"},
    },
    # Time/Savings Deposits
    {
        "series_id": "BOGZ1FL193030205Q",
        "name": "HOUSEHOLD_TIME_SAVINGS_DEPOSITS",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Time and Savings Deposits (Millions)"},
    },
    # Consumer Credit - CORRECTED series ID (old BOGZ1FL153166005Q was invalid)
    {
        "series_id": "HCCSDODNS",
        "name": "HOUSEHOLD_CONSUMER_CREDIT",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Consumer Credit (Billions)"},
    },
    # Mortgages - CORRECTED series ID (old BOGZ1FL153165105Q was invalid)
    {
        "series_id": "HHMSDODNS",
        "name": "HOUSEHOLD_MORTGAGES",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "Household Residential Mortgages (Billions)"},
    },
    # 10Y Constant Maturity Rate (monthly average, for ERP calculation)
    {
        "series_id": "GS10",
        "name": "TREASURY_10Y_CMR",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "10-Year Treasury Constant Maturity Rate"},
    },
    # High Yield Index (daily, as bond volatility proxy when MOVE unavailable)
    {
        "series_id": "BAMLHYH0A0HYM2TRIV",
        "name": "HY_INDEX_TOTAL_RETURN",
        "frequency": None,  # Native daily
        "units": None,
        "transform": None,
        "metadata": {"category": "wealth_effect", "description": "ICE BofA US High Yield Index Total Return"},
    },
    # Money Supply Module - Money Supply and Liquidity Indicators
    {
        "series_id": "M2SL",
        "name": "M2_MONEY_STOCK",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "M2 Money Stock (Billions of Dollars)"},
    },
    {
        "series_id": "M2V",
        "name": "M2_VELOCITY",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "Velocity of M2 Money Stock"},
    },
    {
        "series_id": "BOGMBASE",
        "name": "MONETARY_BASE",
        "frequency": None,  # Native weekly
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "Monetary Base (Millions of Dollars)"},
    },
    {
        "series_id": "WALCL",
        "name": "FED_TOTAL_ASSETS",
        "frequency": None,  # Native weekly
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "Fed Total Assets (Millions of Dollars)"},
    },
    {
        "series_id": "WDTGAL",
        "name": "TREASURY_GENERAL_ACCOUNT",
        "frequency": None,  # Native weekly (Wednesday level)
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "Treasury General Account (TGA) - Weekly Wednesday Level (Millions)"},
    },
    {
        "series_id": "RRPONTSYD",
        "name": "REVERSE_REPO",
        "frequency": None,  # Native daily
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "Reverse Repurchase Agreements (Daily, Millions)"},
    },
    {
        "series_id": "FEDFUNDS",
        "name": "FED_FUNDS_EFFECTIVE",
        "frequency": None,  # Native daily
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "Effective Federal Funds Rate (Daily, Percent)"},
    },
    {
        "series_id": "GDPC1",
        "name": "REAL_GDP",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "money_supply", "description": "Real Gross Domestic Product (Quarterly, Billions of Chained 2017 Dollars)"},
    },
    # Economic Plumbing Module - Solvency (The Cushion)
    # Note: TNWBSHNO and TLBSHNO already exist from Wealth Effect module
    # Economic Plumbing Module - Productivity (The Engine)
    {
        "series_id": "LNS11300060",
        "name": "PRIME_AGE_LFPR",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Prime-Age (25-54) Labor Force Participation Rate"},
    },
    {
        "series_id": "CIVPART",
        "name": "OVERALL_LFPR",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Overall Labor Force Participation Rate"},
    },
    {
        "series_id": "UNRATE",
        "name": "UNEMPLOYMENT_RATE",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Unemployment Rate (U3)"},
    },
    # Economic Plumbing - Inflation & Labor Tightness (Tier 1 Modern Phillips Curve)
    {
        "series_id": "JTSJOL",
        "name": "JOB_OPENINGS_TOTAL",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Job Openings Total Nonfarm (JOLTS, thousands)"},
    },
    {
        "series_id": "UNEMPLOY",
        "name": "UNEMPLOYED_PERSONS",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Unemployed Persons (thousands)"},
    },
    {
        "series_id": "MICH",
        "name": "MICHIGAN_INFLATION_EXPECTATION",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Michigan 1-Year Inflation Expectation (%)"},
    },
    {
        "series_id": "EXPINF5YR",
        "name": "CLEVELAND_FED_5Y_INFLATION_EXPECTATION",
        "frequency": None,  # Native monthly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Cleveland Fed 5-Year Expected Inflation (%)"},
    },
    {
        "series_id": "GDPPOT",
        "name": "POTENTIAL_GDP",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Potential Gross Domestic Product (Billions)"},
    },
    # Economic Plumbing Module - Asset Integrity (The Foundation)
    {
        "series_id": "NCBCEL",
        "name": "CORP_EQUITY_MARKET_VALUE",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Nonfinancial Corporate Equities; Market Value (Billions)"},
    },
    {
        "series_id": "TNWMVBSNNCB",
        "name": "CORP_NET_WORTH",
        "frequency": None,  # Native quarterly
        "units": None,
        "transform": None,
        "metadata": {"category": "economic_plumbing", "description": "Net Worth of Nonfinancial Corporate Business (Billions)"},
    },
    # ===== LIQUIDITY & STRESS INDICATORS (for public dashboard) =====
    # St. Louis Fed Financial Stress Index
    {
        "series_id": "STLFSI2",
        "name": "FINANCIAL_STRESS_INDEX",
        "frequency": None,  # Native weekly
        "units": None,
        "transform": None,
        "metadata": {"category": "liquidity", "description": "St. Louis Fed Financial Stress Index (0 = normal)"},
    },
    # TED Spread (LIBOR - T-Bill, measure of credit risk)
    {
        "series_id": "TEDRATE",
        "name": "TED_SPREAD",
        "frequency": None,  # Native daily
        "units": None,
        "transform": None,
        "metadata": {"category": "liquidity", "description": "TED Spread (3-Month LIBOR - 3-Month T-Bill)"},
    },
    # High Yield Spread (credit stress indicator)
    {
        "series_id": "BAMLH0A0HYM2",
        "name": "HIGH_YIELD_SPREAD",
        "frequency": None,  # Native daily
        "units": None,
        "transform": None,
        "metadata": {"category": "liquidity", "description": "ICE BofA US High Yield Option-Adjusted Spread"},
    },
    # Investment Grade Spread
    {
        "series_id": "BAMLC0A0CM",
        "name": "IG_SPREAD",
        "frequency": None,  # Native daily
        "units": None,
        "transform": None,
        "metadata": {"category": "liquidity", "description": "ICE BofA US Corporate Investment Grade OAS"},
    },
    # 10Y Breakeven Inflation
    {
        "series_id": "T10YIE",
        "name": "BREAKEVEN_10Y",
        "frequency": None,  # Native daily
        "units": None,
        "transform": None,
        "metadata": {"category": "liquidity", "description": "10-Year Breakeven Inflation Rate"},
    },
    # Additional Treasury Yields for complete curve
    {
        "series_id": "DGS1",
        "name": "US_1Y_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
        "metadata": {"category": "treasury", "description": "1-Year Treasury Constant Maturity Rate"},
    },
    {
        "series_id": "DGS5",
        "name": "US_5Y_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
        "metadata": {"category": "treasury", "description": "5-Year Treasury Constant Maturity Rate"},
    },
    {
        "series_id": "DGS20",
        "name": "US_20Y_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
        "metadata": {"category": "treasury", "description": "20-Year Treasury Constant Maturity Rate"},
    },
    {
        "series_id": "DGS30",
        "name": "US_30Y_YIELD",
        "frequency": "d",
        "units": "lin",
        "transform": None,
        "metadata": {"category": "treasury", "description": "30-Year Treasury Constant Maturity Rate"},
    },
]

CBOE_DEFAULT_SERIES: List[Dict[str, Any]] = [
    {
        "name": "VIX_INDEX",
        "instrument": "vix",
        "category": "index",
        "history_url": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
    },
    {
        "name": "VVIX_INDEX",
        "instrument": "vvix",
        "category": "index",
        "history_url": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VVIX_History.csv",
    },
    {
        "name": "VIX9D_INDEX",
        "instrument": "vix9d",
        "category": "index",
        "history_url": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX9D_History.csv",
    },
    {
        "name": "VIX3M_INDEX",
        "instrument": "vix3m",
        "category": "index",
        "history_url": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv",
    },
    {
        "name": "SKU_INDEX",
        "instrument": "svi",
        "category": "index",
        "history_url": "https://cdn.cboe.com/api/global/us_indices/daily_prices/SKEW_History.csv",
    },
]


class IBKRSettings(BaseSettings):
    """Interactive Brokers API settings."""

    host: str = Field(default="127.0.0.1", description="IBKR TWS/Gateway host")
    port: int = Field(default=7496, description="IBKR TWS/Gateway port")
    client_id: int = Field(default=1, description="Client ID for API connection")
    account: Optional[str] = Field(default=None, description="IBKR account number")
    timeout: int = Field(default=60, description="Connection timeout in seconds")
    readonly: bool = Field(default=True, description="Connect in read-only mode")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="IBKR_",
        case_sensitive=False,
        extra="ignore",  # Ignore extra env vars
    )


class ContextSettings(BaseSettings):
    """Settings for live context tape + signal scaffolding."""

    enabled: bool = Field(default=True, description="Enable context tape service")
    refresh_seconds: float = Field(default=1.0, description="Global poll cadence when evaluating feeds")
    snapshot_wait_seconds: float = Field(
        default=0.6,
        description="Base delay between polling IBKR snapshot ticks",
    )
    snapshot_timeout_seconds: float = Field(
        default=5.0,
        description="Maximum time to wait for a snapshot before giving up",
    )
    feeds: List[Dict[str, Any]] = Field(
        default_factory=lambda: DEFAULT_CONTEXT_FEEDS,
        description="Feed definitions ingested into the context tape",
    )
    target_ticker: str = Field(default="UNG", description="Primary instrument for live options/signal evaluation")
    pseudo_forward_minutes: int = Field(default=10, description="Forward horizon for pseudo-PnL calculations")
    storage_batch_size: int = Field(default=128, description="Max snapshots to upsert per DB batch")
    min_price_move_bps: float = Field(
        default=5.0,
        description="Minimum price move (basis points) before persisting another snapshot for the same feed",
    )
    min_volume_change: float = Field(
        default=1_000.0,
        description="Minimum absolute change in reported volume required to persist again (per feed)",
    )
    idle_snapshot_seconds: float = Field(
        default=300.0,
        description="Persist at least once per feed after this many seconds even if nothing changed",
    )
    macro_feature_series: List[str] = Field(
        default_factory=lambda: [
            "VIX_INDEX",
            "VVIX_INDEX",
            "VIX9D_INDEX",
            "VIX3M_INDEX",
        ],
        description="Macro series IDs from macro_series_values to merge into regime features",
    )
    macro_forward_fill_minutes: int = Field(
        default=24 * 60,
        description="Maximum minutes to forward-fill macro features when aligning to context bars",
    )
    macro_enable_derivatives: bool = Field(
        default=True,
        description="Enable derived macro metrics (spreads, ROC, etc.) in regime features",
    )
    vix_risk_off_level: float = Field(
        default=22.0,
        description="Absolute VIX level that triggers risk-off",
    )
    vix_risk_on_level: float = Field(
        default=16.0,
        description="Absolute VIX level that supports risk-on",
    )
    vix_pct_spike_threshold: float = Field(
        default=0.1,
        description="Daily VIX percentage change that triggers risk-off (e.g., 0.1 = +10%)",
    )
    skew_extreme_threshold: float = Field(
        default=140.0,
        description="CBOE skew index level considered extreme",
    )
    vx_backwardation_threshold: float = Field(
        default=-0.02,
        description="VX2/VX1 - 1 threshold indicating backwardation",
    )
    vx_spread_threshold: float = Field(
        default=2.0,
        description="VX1 - VIX spread (points) considered elevated",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="CONTEXT_",
        case_sensitive=False,
        extra="ignore",
    )


class PolygonSettings(BaseSettings):
    """Polygon.io API access settings."""

    api_key: Optional[str] = Field(default=None, description="Polygon API key")
    rest_base_url: str = Field(
        default="https://api.polygon.io",
        description="Base URL for Polygon REST endpoints",
    )
    websocket_base_url: str = Field(
        default="wss://socket.polygon.io",
        description="Base WebSocket URL",
    )
    enable_backfill: bool = Field(default=True, description="Allow Polygon to be used for historical backfills")
    timeout_seconds: int = Field(default=10, description="HTTP timeout when calling Polygon APIs")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="POLYGON_",
        case_sensitive=False,
        extra="ignore",
    )


class CBOESettings(BaseSettings):
    """CBOE public data ingestion settings."""

    base_dir: str = Field(
        default="https://cdn.cboe.com/api",
        description="Base URL for CBOE historical CSV endpoints",
    )
    series: List[Dict[str, Any]] = Field(
        default_factory=lambda: CBOE_DEFAULT_SERIES,
        description="List of CBOE series definitions to ingest",
    )
    timeout_seconds: int = Field(default=15, description="HTTP timeout")
    backfill_days: int = Field(default=365 * 3, description="Default lookback period")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="CBOE_",
        case_sensitive=False,
        extra="ignore",
    )


class EODHDSettings(BaseSettings):
    """EODHD (End-Of-Day Historical Data) API settings."""

    api_key: Optional[str] = Field(
        default="6955dd1f6655f0.98131939",
        description="EODHD API key",
    )
    base_url: str = Field(
        default="https://eodhistoricaldata.com/api",
        description="Base URL for EODHD API",
    )
    timeout_seconds: int = Field(default=30, description="HTTP timeout for EODHD requests")
    requests_per_minute: int = Field(
        default=60,
        description="Rate limit: requests per minute (adjust based on your plan)",
    )
    default_interval: str = Field(
        default="5m",
        description="Default intraday interval (5m, 1m, 15m, etc.)",
    )
    chunk_days: int = Field(
        default=30,
        description="Days per API request chunk (for large date ranges)",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="EODHD_",
        case_sensitive=False,
        extra="ignore",
    )


class FREDSettings(BaseSettings):
    """Federal Reserve Economic Data (FRED) API settings."""

    api_key: Optional[str] = Field(default=None, description="FRED API key")
    base_url: str = Field(
        default="https://api.stlouisfed.org/fred",
        description="Base URL for FRED API requests",
    )
    timeout_seconds: int = Field(default=10, description="HTTP timeout for FRED requests")
    refresh_minutes: int = Field(
        default=60,
        description="Default cadence (minutes) for refreshing high-frequency series",
    )
    backfill_days: int = Field(
        default=365 * 5,
        description="Number of trailing days to backfill per series on first run",
    )
    series: List[Dict[str, Any]] = Field(
        default_factory=lambda: DEFAULT_FRED_SERIES,
        description="List of FRED series definitions to ingest",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="FRED_",
        case_sensitive=False,
        extra="ignore",
    )


class SECSettings(BaseSettings):
    """SEC EDGAR API settings."""

    user_agent: str = Field(
        default="microcap-screener/2.0 (contact@example.com)",
        description="User agent for SEC requests",
    )
    timeout: int = Field(default=15, description="Request timeout")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="SEC_",
        case_sensitive=False,
        extra="ignore",
    )


class DatabaseSettings(BaseSettings):
    """Database configuration."""

    url: str = Field(
        default="sqlite:///./data/db/screener.db",
        description="Database connection URL",
    )
    echo: bool = Field(default=False, description="Echo SQL queries")
    pool_size: int = Field(default=5, description="Connection pool size")
    max_overflow: int = Field(default=10, description="Max overflow connections")
    
    # Backtesting database (PostgreSQL)
    backtest_url: str = Field(
        default="postgresql://postgres:changeme@localhost:5432/dabuntu",
        description="Backtesting database connection URL (PostgreSQL)",
    )
    backtest_echo: bool = Field(default=False, description="Echo SQL queries for backtest DB")
    backtest_pool_size: int = Field(default=10, description="Connection pool size for backtest DB")
    backtest_max_overflow: int = Field(default=20, description="Max overflow connections for backtest DB")
    
    # Market data database (PostgreSQL) - new schema with stock/options data
    marketdata_url: str = Field(
        default="postgresql://postgres:changeme@localhost:5432/dabuntu",
        description="Market data database connection URL (PostgreSQL, dabuntu schema)",
    )
    marketdata_schema: str = Field(
        default="capital_mechanics",
        description="Schema name for market data tables",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="DATABASE_",
        case_sensitive=False,
        extra="ignore",
    )


class PriceDiscoverySettings(BaseSettings):
    """Settings for price discovery analysis."""
    
    # Data fetching
    daily_duration: str = Field(default="60 D", description="Duration for daily bars")
    intraday_duration: str = Field(default="5 D", description="Duration for intraday bars")
    intraday_bar_size: str = Field(default="5 mins", description="Intraday bar size")
    
    # Volume profile
    volume_profile_bins: int = Field(default=20, description="Number of bins for volume profile")
    value_area_pct: float = Field(default=0.70, description="Percentage of volume for value area")
    
    # Thresholds
    inefficiency_threshold_pct: float = Field(default=1.0, description="Price deviation threshold for inefficiency")
    spread_threshold_pct: float = Field(default=1.0, description="Maximum spread % for order flow adjustment")
    
    # Order flow thresholds
    strong_pressure_threshold: float = Field(default=0.2, description="Order imbalance threshold for strong pressure")
    moderate_pressure_threshold: float = Field(default=0.1, description="Order imbalance threshold for moderate pressure")
    
    # Fair value weights
    poc_weight_excellent: float = Field(default=0.35)
    poc_weight_good: float = Field(default=0.25)
    poc_weight_fair: float = Field(default=0.15)
    poc_weight_poor: float = Field(default=0.05)
    value_area_weight: float = Field(default=0.20)
    vwap_weight_converged: float = Field(default=0.30)
    vwap_weight_diverged: float = Field(default=0.20)
    order_flow_weight: float = Field(default=0.15)
    
    # Confidence scoring
    confidence_volume_profile_excellent: float = Field(default=30)
    confidence_volume_profile_good: float = Field(default=22)
    confidence_volume_profile_fair: float = Field(default=15)
    confidence_volume_profile_poor: float = Field(default=8)
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="PRICE_DISCOVERY_",
        case_sensitive=False,
        extra="ignore",
    )


class GammaFractalSettings(BaseSettings):
    """Settings for the 0DTE Gamma-Fractal indicator (historical ticks only)."""

    intraday_duration: str = Field(default="1 D", description="Duration for 1-min bars")
    intraday_bar_size: str = Field(default="1 min", description="Intraday bar size")
    tick_what_to_show: str = Field(default="BidAsk", description="Tick type for OFI calc")
    tick_history_minutes: int = Field(
        default=10, description="Minutes of historical ticks to fetch per request"
    )
    hurst_lookback: int = Field(default=60, description="1-min bars for Hurst calculation (need ~60 for reliable DFA)")
    hurst_threshold: float = Field(default=0.4, description="Maximum H before enabling fades")
    ofi_lookback: int = Field(default=5, description="Window (minutes) for OFI divergence")
    divergence_tolerance: float = Field(default=0.0, description="Min price HH delta for divergence")
    bollinger_period: int = Field(default=20, description="VWAP/Bollinger period")
    bollinger_sigma: float = Field(default=2.0, description="VWAP band sigma multiplier")
    gamma_tolerance_pct: float = Field(
        default=1.0,
        description="Allowed % distance to nearest gamma strike",
    )
    dte_filter_days: int = Field(default=0, description="Max DTE to include (0 = same-day)")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="GAMMA_FRACTAL_",
        case_sensitive=False,
        extra="ignore",
    )


class ScreenerSettings(BaseSettings):
    """Main screener configuration."""

    # Price filters
    min_price: float = Field(default=0.10, description="Minimum stock price")
    max_price: float = Field(default=2.00, description="Maximum stock price")

    # Float filters
    max_float_millions: float = Field(default=50.0, description="Max float in millions")

    # Volume filters
    vol_x_avg_min: float = Field(default=5.0, description="Min volume multiplier")
    vol_x_avg_max: float = Field(default=50.0, description="Max volume multiplier")
    volume_lookback_days: int = Field(default=30, description="Volume average lookback")

    # Technical indicators
    rsi_max: float = Field(default=60.0, description="Maximum RSI value")
    rsi_period: int = Field(default=14, description="RSI calculation period")

    # SEC filings
    recent_filings_days: int = Field(default=7, description="Recent filings lookback")
    dilution_forms: List[str] = Field(
        default=["S-3", "S-1", "424B5", "8-K"],
        description="Form types indicating potential dilution",
    )
    dilution_keywords: List[str] = Field(
        default=[
            "at-the-market",
            "ATM",
            "registered direct",
            "equity distribution",
            "securities purchase agreement",
            "warrant",
            "convertible",
        ],
        description="Keywords indicating dilution risk",
    )

    # Universe filters
    exchanges: List[str] = Field(
        default=["NASDAQ", "NYSE", "AMEX"],
        description="Exchanges to scan",
    )
    exclude_etfs: bool = Field(default=True, description="Exclude ETFs")
    min_market_cap: float = Field(default=1_000_000, description="Minimum market cap")
    max_market_cap: float = Field(default=500_000_000, description="Maximum market cap")

    # Scanning behavior
    scan_interval_minutes: int = Field(default=60, description="Scan interval")
    max_symbols: Optional[int] = Field(default=3000, description="Maximum symbols to scan per run")
    enable_premarket_scan: bool = Field(default=True, description="Scan pre-market")
    enable_afterhours_scan: bool = Field(default=True, description="Scan after hours")
    enable_auto_scan: bool = Field(default=True, description="Enable automated scanning every minute during market hours")
    enable_sec_enrichment: bool = Field(
        default=False,
        description="Fetch SEC filings/dilution/reverse split data during scans",
    )
    
    # Dilution Watch settings
    enable_dilution_watch: bool = Field(default=True, description="Enable dilution watch analysis")
    dilution_days: int = Field(default=14, description="Days to look back for offerings")
    dilution_threshold: float = Field(default=0.5, description="Premium threshold (0.5 = 50%)")
    
    # Liquidity/Spread filters
    enable_liquidity_filter: bool = Field(default=True, description="Enable liquidity quality filter")
    min_liquidity_score: float = Field(default=50.0, description="Minimum liquidity score (0-100)")
    max_spread_pct: float = Field(default=5.0, description="Maximum spread percentage (hard filter)")
    
    # Drawdown filter (pain threshold)
    enable_drawdown_filter: bool = Field(default=True, description="Enable minimum drawdown filter")
    min_drawdown_pct: float = Field(default=80.0, description="Minimum drawdown percentage from high (80 = 80%)")
    drawdown_lookback_days: int = Field(default=180, description="Days to look back for drawdown calculation")
    
    # Breakout setup filter (high-conviction setups)
    enable_breakout_filter: bool = Field(default=False, description="Enable breakout setup filter (high conviction only)")
    min_breakout_score: float = Field(default=60.0, description="Minimum breakout score (0-100) to pass filter")
    breakout_consolidation_days: int = Field(default=5, description="Days to measure price consolidation")
    only_high_conviction: bool = Field(default=False, description="Only return high-conviction breakout setups")


class AppSettings(BaseSettings):
    """Application-level settings."""

    log_level: str = Field(default="INFO", description="Logging level")
    debug: bool = Field(default=False, description="Debug mode")
    requests_timeout: int = Field(default=15, description="Default request timeout")

    model_config = SettingsConfigDict(
        case_sensitive=False,
        extra="ignore",  # Ignore extra env vars not in this class
    )


class EmailSettings(BaseSettings):
    """Email/SMTP configuration for sending emails."""

    smtp_host: str = Field(
        default="smtp.ionos.com",
        description="SMTP server hostname (Ionos uses smtp.ionos.com)",
    )
    smtp_port: int = Field(
        default=587,
        description="SMTP server port (587 for TLS, 465 for SSL)",
    )
    smtp_use_tls: bool = Field(
        default=True,
        description="Use TLS encryption (True for port 587)",
    )
    smtp_use_ssl: bool = Field(
        default=False,
        description="Use SSL encryption (True for port 465)",
    )
    smtp_username: str = Field(
        default="contact@asanee.ai",
        description="SMTP username (email address)",
    )
    smtp_password: str = Field(
        default="",
        description="SMTP password",
    )
    from_email: str = Field(
        default="contact@asanee.ai",
        description="From email address",
    )
    from_name: str = Field(
        default="dabuntu",
        description="From name (display name)",
    )
    frontend_url: str = Field(
        default="http://localhost:5173",
        description="Frontend base URL for email links",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="EMAIL_",
        case_sensitive=False,
        extra="ignore",
    )


class ChartAgentLLMSettings(BaseSettings):
    """LLM settings for the chart agent (OpenAI-compatible API)."""

    api_key: Optional[str] = Field(default=None, description="OpenAI API key (or compatible)")
    model: str = Field(
        default="gpt-4o-mini",
        description="Model name (e.g. gpt-4o-mini, gpt-4o)",
    )
    base_url: Optional[str] = Field(
        default=None,
        description="Override API base URL (e.g. for Azure or proxy)",
    )
    timeout_seconds: float = Field(default=60.0, description="Request timeout")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="CHART_AGENT_LLM_",
        case_sensitive=False,
        extra="ignore",
    )


class Config:
    """Main configuration container."""

    def __init__(self) -> None:
        self.app = AppSettings()
        self.ibkr = IBKRSettings()
        self.sec = SECSettings()
        self.database = DatabaseSettings()
        self.screener = ScreenerSettings()
        self.price_discovery = PriceDiscoverySettings()
        self.gamma_fractal = GammaFractalSettings()
        self.context = ContextSettings()
        self.polygon = PolygonSettings()
        self.fred = FREDSettings()
        self.cboe = CBOESettings()
        self.eodhd = EODHDSettings()
        self.email = EmailSettings()
        self.chart_agent_llm = ChartAgentLLMSettings()
        # Ensure chart agent picks up OPENAI_API_KEY if CHART_AGENT_LLM_API_KEY wasn't set
        if not self.chart_agent_llm.api_key:
            self.chart_agent_llm.api_key = os.getenv("OPENAI_API_KEY")
        _key = self.chart_agent_llm.api_key
        import sys
        print(
            f"[Config] Chart agent LLM key: {'set (' + _key[:8] + '...' + _key[-4:] + ')' if _key else 'MISSING'}  "
            f"(CHART_AGENT_LLM_API_KEY={'set' if os.getenv('CHART_AGENT_LLM_API_KEY') else 'unset'}, "
            f"OPENAI_API_KEY={'set' if os.getenv('OPENAI_API_KEY') else 'unset'})",
            file=sys.stderr,
            flush=True,
        )

    def load_yaml_config(self, path: str | Path) -> None:
        """Load and merge YAML configuration file."""
        path = Path(path)
        if not path.exists():
            return

        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        # Update screener settings from YAML
        if "screener" in data:
            for key, value in data["screener"].items():
                if hasattr(self.screener, key):
                    setattr(self.screener, key, value)
        
        # Update price discovery settings from YAML
        if "price_discovery" in data:
            for key, value in data["price_discovery"].items():
                if hasattr(self.price_discovery, key):
                    setattr(self.price_discovery, key, value)
        if "gamma_fractal" in data:
            for key, value in data["gamma_fractal"].items():
                if hasattr(self.gamma_fractal, key):
                    setattr(self.gamma_fractal, key, value)

    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary."""
        return {
            "app": self.app.model_dump(),
            "ibkr": self.ibkr.model_dump(),
            "sec": self.sec.model_dump(),
            "database": self.database.model_dump(),
            "screener": self.screener.model_dump(),
            "price_discovery": self.price_discovery.model_dump(),
            "gamma_fractal": self.gamma_fractal.model_dump(),
            "context": self.context.model_dump(),
            "polygon": self.polygon.model_dump(),
            "fred": self.fred.model_dump(),
            "cboe": self.cboe.model_dump(),
        }


def load_config(yaml_path: Optional[str | Path] = None) -> Config:
    """Load configuration from environment and optional YAML file."""
    config = Config()

    # Try default config file if not specified
    if yaml_path is None:
        default_path = Path("config/screener.yaml")
        if default_path.exists():
            yaml_path = default_path

    # Load YAML config if provided
    if yaml_path:
        config.load_yaml_config(yaml_path)

    return config
