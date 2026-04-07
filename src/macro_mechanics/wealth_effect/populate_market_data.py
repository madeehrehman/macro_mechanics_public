"""Populate database with MOVE, VIX, and other market data.

This script fetches historical MOVE, VIX, SPY, and TLT data and stores
it in the database for use in regime classification and model training.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import time

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from loguru import logger
import pandas as pd

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider


# Series IDs for market data (not FRED series)
MARKET_DATA_SERIES = {
    "MOVE": "^MOVE",  # MOVE Index
    "VIX": "^VIX",    # VIX Index
    "SPY": "SPY",     # SPY ETF
    "TLT": "TLT",     # TLT ETF
}


def populate_market_data_to_db(
    database_settings: DatabaseSettings,
    period: str = "5y",
    force_refresh: bool = False,
):
    """
    Populate database with MOVE, VIX, SPY, and TLT data.
    
    Args:
        database_settings: Database configuration
        period: Period to fetch (default: "5y" for 5 years)
        force_refresh: If True, refresh existing data (default: False)
    """
    print("=" * 80)
    print("Populating Market Data to Database")
    print("=" * 80)
    print()
    print("Note: Yahoo Finance rate limit: ~2 requests per 5 seconds")
    print("      This script uses 3-second delays between series to stay within limits.")
    print("      If rate limited, will retry with exponential backoff (30s, 60s, 120s, ...)")
    print()
    
    data_provider = WealthEffectDataProvider(database_settings)
    
    if not data_provider.yf_available:
        logger.error("yfinance not available. Cannot fetch market data.")
        return
    
    import yfinance as yf
    
    for series_name, ticker in MARKET_DATA_SERIES.items():
        print(f"Processing {series_name} ({ticker})...")
        print("-" * 80)
        
        # Add delay between series to avoid rate limiting
        # Yahoo Finance recommendation: 2 requests per 5 seconds
        # Each ticker.history() may make multiple internal requests (cookie, crumb, data)
        # So we use 3 seconds between series to be safe (stays under 2 requests per 5 seconds)
        if series_name != list(MARKET_DATA_SERIES.keys())[0]:  # Skip delay for first series
            delay_seconds = 3  # 3 second delay between series (conservative)
            logger.info(f"Waiting {delay_seconds} seconds before fetching {series_name} (Yahoo limit: 2 req/5s)...")
            time.sleep(delay_seconds)
        
        max_retries = 5  # More retries since rate limits can be persistent
        retry_delay = 30  # Start with 30 seconds (rate limits often last 30-60 seconds)
        
        for attempt in range(max_retries):
            try:
                # Fetch data
                logger.info(f"Fetching {series_name} data for period {period} (attempt {attempt + 1}/{max_retries})...")
                ticker_obj = yf.Ticker(ticker)
                df = ticker_obj.history(period=period)
            
                if df.empty:
                    logger.warning(f"No data available for {ticker}")
                    break  # Exit retry loop, move to next series
                
                # Prepare data
                df = df.reset_index()
                df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
                
                # Use Close price for all series
                df = df.rename(columns={"Close": "value"})
                df = df[["Date", "value"]]
                df = df.rename(columns={"Date": "timestamp"})
                
                # Remove NaN values
                df = df.dropna(subset=["value"])
                
                logger.info(f"Fetched {len(df)} data points for {series_name}")
                logger.info(f"Date range: {df['timestamp'].min()} to {df['timestamp'].max()}")
                
                # Store in database
                with marketdata_session_scope(database_settings) as session:
                    # Check existing data
                    existing_count = (
                        session.query(MacroSeriesValue)
                        .filter(MacroSeriesValue.series_id == series_name)
                        .count()
                    )
                    
                    if existing_count > 0 and not force_refresh:
                        logger.info(f"{series_name}: {existing_count} existing records. Skipping (use force_refresh=True to update).")
                        break  # Exit retry loop, move to next series
                
                    if force_refresh and existing_count > 0:
                        # Delete existing data
                        session.query(MacroSeriesValue).filter(
                            MacroSeriesValue.series_id == series_name
                        ).delete()
                        logger.info(f"Deleted {existing_count} existing records for {series_name}")
                    
                    # Insert new data
                    inserted = 0
                    for _, row in df.iterrows():
                        # Check if record already exists
                        existing = (
                            session.query(MacroSeriesValue)
                            .filter(MacroSeriesValue.series_id == series_name)
                            .filter(MacroSeriesValue.timestamp == row["timestamp"])
                            .first()
                        )
                        
                        if existing:
                            if force_refresh:
                                existing.value = float(row["value"])
                                inserted += 1
                            continue
                        
                        # Create new record
                        record = MacroSeriesValue(
                            series_id=series_name,
                            series_name=series_name,  # Add series_name field
                            timestamp=row["timestamp"],
                            value=float(row["value"]),
                            source="yfinance",  # Mark source
                            units="index",  # Units for index values
                        )
                        session.add(record)
                        inserted += 1
                    
                    session.commit()
                    logger.info(f"Inserted/updated {inserted} records for {series_name}")
                    print(f"[SUCCESS] {series_name}: {inserted} records stored in database")
                    print()
                    break  # Success, exit retry loop
                    
            except Exception as e:
                # Check if it's a rate limit error
                error_str = str(e)
                is_rate_limit = (
                    "Rate limit" in error_str or 
                    "YFRateLimitError" in error_str or
                    "Too Many Requests" in error_str
                )
                
                if is_rate_limit and attempt < max_retries - 1:
                    # Exponential backoff: 30s, 60s, 120s, 240s
                    # Rate limits typically last 30-60 seconds, so we start with 30s
                    wait_time = retry_delay * (2 ** attempt)
                    logger.warning(
                        f"Rate limited for {series_name}. "
                        f"Yahoo Finance rate limit detected. "
                        f"Waiting {wait_time} seconds before retry {attempt + 2}/{max_retries}..."
                    )
                    print(f"[WAIT] Rate limited by Yahoo Finance. Waiting {wait_time} seconds before retry...")
                    time.sleep(wait_time)
                    continue  # Retry
                else:
                    # Final attempt failed or non-rate-limit error
                    if is_rate_limit:
                        logger.error(
                            f"Rate limit persists for {series_name} after {max_retries} attempts. "
                            f"Yahoo Finance may have temporarily blocked this IP. "
                            f"Wait 5-10 minutes and try again, or use database data if available."
                        )
                        print(
                            f"[ERROR] {series_name}: Rate limit persists after {max_retries} attempts. "
                            f"Yahoo Finance may have temporarily blocked this IP."
                        )
                        print(f"       Recommendation: Wait 5-10 minutes and retry, or use existing database data.")
                    else:
                        logger.error(f"Failed to process {series_name} after {attempt + 1} attempts: {e}")
                        print(f"[ERROR] {series_name}: Failed after {attempt + 1} attempts - {e}")
                    print()
                    break  # Exit retry loop, move to next series
    
    print("=" * 80)
    print("[COMPLETE] Market data population finished")
    print("=" * 80)
    print()
    print("Next Steps:")
    print("  1. Run training script: python -m macro_mechanics.wealth_effect.train_and_validate_model")
    print("  2. Data will be used from database (no rate limiting)")


if __name__ == "__main__":
    database_settings = DatabaseSettings()
    
    # Check command line arguments
    import sys
    force_refresh = "--force" in sys.argv or "--refresh" in sys.argv
    
    if force_refresh:
        print("⚠️  Force refresh enabled - will update existing data")
        print()
    
    populate_market_data_to_db(
        database_settings=database_settings,
        period="5y",  # 5 years of data
        force_refresh=force_refresh,
    )

