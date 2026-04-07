"""Historical P/E data provider using Robert Shiller's dataset.

Fetches actual historical P/E ratios from Shiller's publicly available data,
which contains monthly S&P 500 data since 1871 including:
- Price
- Dividends
- Earnings
- CPI
- 10-Year Interest Rate
- Real Price/Earnings (P/E10 or CAPE)
- Traditional P/E ratio

Data source: http://www.econ.yale.edu/~shiller/data/ie_data.xls
Now hosted at: https://shillerdata.com/
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import pandas as pd
from loguru import logger

# Shiller data URL (Yale University)
SHILLER_DATA_URL = "http://www.econ.yale.edu/~shiller/data/ie_data.xls"

# Cache for the data
_shiller_data_cache: Optional[pd.DataFrame] = None
_cache_timestamp: Optional[datetime] = None
CACHE_TTL_HOURS = 24  # Refresh data daily


def fetch_shiller_data(force_refresh: bool = False) -> Optional[pd.DataFrame]:
    """
    Fetch and parse Shiller's historical stock market data.
    
    Returns DataFrame with columns:
    - date: Monthly date
    - price: S&P 500 price (nominal)
    - dividend: 12-month trailing dividend
    - earnings: 12-month trailing earnings
    - cpi: Consumer Price Index
    - rate_gs10: 10-Year Treasury Rate (GS10)
    - real_price: Real (inflation-adjusted) price
    - real_dividend: Real dividend
    - real_earnings: Real earnings
    - pe10: CAPE (Cyclically Adjusted P/E - 10 year)
    - pe: Traditional P/E ratio (price / trailing 12m earnings)
    - earnings_yield: 1 / PE (as percentage)
    """
    global _shiller_data_cache, _cache_timestamp
    
    # Check cache
    if not force_refresh and _shiller_data_cache is not None and _cache_timestamp is not None:
        cache_age = (datetime.now(timezone.utc) - _cache_timestamp).total_seconds() / 3600
        if cache_age < CACHE_TTL_HOURS:
            logger.debug(f"Using cached Shiller data (age: {cache_age:.1f} hours)")
            return _shiller_data_cache.copy()
    
    logger.info("Fetching Shiller historical P/E data...")
    
    try:
        df = _download_and_parse_shiller(SHILLER_DATA_URL)
        
        if df is not None and not df.empty:
            _shiller_data_cache = df
            _cache_timestamp = datetime.now(timezone.utc)
            logger.info(f"Loaded {len(df)} months of Shiller data from {df['date'].min()} to {df['date'].max()}")
            return df.copy()
        
        logger.error("Failed to fetch Shiller data from Yale")
        return None
        
    except Exception as e:
        logger.error(f"Error fetching Shiller data: {e}")
        return None


def _download_and_parse_shiller(url: str) -> Optional[pd.DataFrame]:
    """Download and parse the Shiller Excel file."""
    try:
        import requests
        
        logger.debug(f"Downloading from {url}")
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        
        # Read Excel file
        xls = pd.ExcelFile(io.BytesIO(response.content))
        
        # Find the data sheet (usually "Data")
        sheet_name = None
        for name in xls.sheet_names:
            if "data" in name.lower():
                sheet_name = name
                break
        if sheet_name is None:
            sheet_name = xls.sheet_names[0]
        
        logger.debug(f"Reading sheet: {sheet_name}")
        
        # Shiller's format has:
        # Row 7 (0-indexed): Header row with column names
        # Row 8+: Data
        # Columns: Date, P (price), D (dividend), E (earnings), CPI, Date Fraction,
        #          Rate GS10, Real Price, Real Dividend, Real Total Return Price,
        #          Real Earnings, Real TR Scaled Earnings, CAPE (P/E10), etc.
        
        # Read with header at row 7
        df = pd.read_excel(xls, sheet_name=sheet_name, header=7)
        
        # The column names might have multi-line issues, so let's be explicit
        # First, let's clean up column names
        df.columns = [str(c).strip().lower().replace('\n', ' ') for c in df.columns]
        
        logger.debug(f"Columns found: {list(df.columns)}")
        
        # Identify columns by position (more reliable for Shiller's format)
        # Col 0: Date (YYYY.MM)
        # Col 1: P (S&P Comp Price)
        # Col 2: D (Dividend)
        # Col 3: E (Earnings)
        # Col 4: CPI
        # Col 5: Date Fraction
        # Col 6: Rate GS10 (10Y Treasury)
        # Col 7: Real Price
        # Col 8: Real Dividend
        # Col 9: Real Total Return Price  
        # Col 10: Real Earnings
        # Col 11: Real TR Scaled Earnings
        # Col 12: CAPE (P/E10)
        
        # Create a clean dataframe with just what we need
        df_clean = pd.DataFrame()
        
        # Date column (first column)
        date_col = df.iloc[:, 0]
        df_clean['date_raw'] = date_col
        
        # Price (column 1)
        if df.shape[1] > 1:
            df_clean['price'] = pd.to_numeric(df.iloc[:, 1], errors='coerce')
        
        # Earnings (column 3)
        if df.shape[1] > 3:
            df_clean['earnings'] = pd.to_numeric(df.iloc[:, 3], errors='coerce')
        
        # Rate GS10 (column 6)
        if df.shape[1] > 6:
            df_clean['rate_gs10'] = pd.to_numeric(df.iloc[:, 6], errors='coerce')
        
        # CAPE / P/E10 (column 12)
        if df.shape[1] > 12:
            df_clean['pe10'] = pd.to_numeric(df.iloc[:, 12], errors='coerce')
        
        # Filter out non-data rows (header fragments, empty rows)
        df_clean = df_clean[df_clean['date_raw'].notna()].copy()
        df_clean = df_clean[pd.to_numeric(df_clean['date_raw'], errors='coerce').notna()].copy()
        
        # Parse date (YYYY.MM format, e.g., 2024.12)
        def parse_shiller_date(val):
            try:
                val = float(val)
                year = int(val)
                # Month is the decimal part * 100, but handle edge cases
                month_decimal = round((val % 1) * 100)
                if month_decimal == 0:
                    month = 1
                elif month_decimal > 12:
                    # Handle cases like 1871.1 which means January (0.1 * 100 = 10? No, 0.01 = Jan)
                    # Shiller uses .01 = Jan, .02 = Feb, etc.
                    month_decimal = int(str(val).split('.')[1][:2]) if '.' in str(val) else 1
                    month = min(max(month_decimal, 1), 12)
                else:
                    month = int(month_decimal)
                    month = min(max(month, 1), 12)
                return datetime(year, month, 1, tzinfo=timezone.utc)
            except Exception:
                return None
        
        df_clean['date'] = df_clean['date_raw'].apply(parse_shiller_date)
        df_clean = df_clean[df_clean['date'].notna()].copy()
        
        # Calculate traditional P/E = Price / Earnings
        df_clean['pe'] = df_clean['price'] / df_clean['earnings']
        df_clean['pe'] = df_clean['pe'].clip(lower=5, upper=150)  # Allow higher during bubbles
        
        # Calculate earnings yield (as percentage)
        df_clean['earnings_yield'] = (1 / df_clean['pe']) * 100
        
        # Select final columns
        df_final = df_clean[['date', 'price', 'earnings', 'rate_gs10', 'pe', 'pe10', 'earnings_yield']].copy()
        
        # Sort by date
        df_final = df_final.sort_values('date').reset_index(drop=True)
        
        # Filter to post-1900 for cleaner data
        df_final = df_final[df_final['date'] >= datetime(1900, 1, 1, tzinfo=timezone.utc)]
        
        # Log some stats
        logger.info(f"Loaded {len(df_final)} months of Shiller data from {df_final['date'].min()} to {df_final['date'].max()}")
        
        return df_final
        
    except Exception as e:
        logger.error(f"Error parsing Shiller data from {url}: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return None


def get_historical_pe(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> pd.DataFrame:
    """
    Get historical P/E ratio data for a date range.
    
    Args:
        start_date: Start of range (default: 1990-01-01)
        end_date: End of range (default: now)
    
    Returns:
        DataFrame with columns: date, pe, pe10 (CAPE), earnings_yield, rate_gs10
    """
    if start_date is None:
        start_date = datetime(1990, 1, 1, tzinfo=timezone.utc)
    if end_date is None:
        end_date = datetime.now(timezone.utc)
    
    df = fetch_shiller_data()
    if df is None or df.empty:
        return pd.DataFrame()
    
    # Filter by date range
    mask = (df['date'] >= start_date) & (df['date'] <= end_date)
    df = df[mask].copy()
    
    # Select relevant columns
    cols = ['date']
    for col in ['pe', 'pe10', 'earnings_yield', 'rate_gs10', 'price']:
        if col in df.columns:
            cols.append(col)
    
    return df[cols].reset_index(drop=True)


def get_pe_at_date(target_date: datetime) -> Optional[Dict[str, float]]:
    """
    Get P/E data for a specific date (or nearest available).
    
    Returns dict with pe, pe10, earnings_yield, or None if not available.
    """
    df = fetch_shiller_data()
    if df is None or df.empty:
        return None
    
    # Find nearest date
    df = df.copy()
    df['date_diff'] = abs(df['date'] - target_date)
    nearest = df.loc[df['date_diff'].idxmin()]
    
    result = {
        'date': nearest['date'],
        'pe': nearest.get('pe'),
        'pe10': nearest.get('pe10'),
        'earnings_yield': nearest.get('earnings_yield'),
        'rate_gs10': nearest.get('rate_gs10'),
    }
    
    return {k: v for k, v in result.items() if v is not None and pd.notna(v)}


def fetch_multpl_cape() -> Optional[pd.DataFrame]:
    """
    Fetch current CAPE data from multpl.com to extend Shiller data.
    
    Multpl.com provides more up-to-date CAPE values than Shiller's Excel.
    Returns DataFrame with columns: date, pe10 (CAPE)
    """
    import requests
    from bs4 import BeautifulSoup
    
    url = 'https://www.multpl.com/shiller-pe/table/by-month'
    
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        
        soup = BeautifulSoup(r.text, 'html.parser')
        table = soup.find('table', {'id': 'datatable'})
        
        if not table:
            logger.warning("Could not find CAPE table on multpl.com")
            return None
        
        rows = []
        for row in table.find_all('tr')[1:]:  # Skip header
            cols = row.find_all('td')
            if len(cols) >= 2:
                date_str = cols[0].text.strip()
                value_str = cols[1].text.strip()
                
                try:
                    # Parse date like "Dec 16, 2024" or "Dec 1, 2024"
                    date = pd.to_datetime(date_str)
                    cape = float(value_str)
                    rows.append({'date': date, 'pe10': cape})
                except (ValueError, TypeError):
                    continue
        
        if not rows:
            return None
        
        df = pd.DataFrame(rows)
        df['date'] = pd.to_datetime(df['date']).dt.tz_localize(timezone.utc)
        df = df.sort_values('date').reset_index(drop=True)
        
        logger.info(f"Fetched {len(df)} CAPE values from multpl.com (latest: {df['date'].max()})")
        return df
        
    except Exception as e:
        logger.warning(f"Could not fetch CAPE from multpl.com: {e}")
        return None


def get_extended_cape_data(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> pd.DataFrame:
    """
    Get CAPE data combining Shiller (historical) and multpl.com (current).
    
    This provides the most complete CAPE dataset:
    - Shiller data for 1900-2023 (detailed with earnings, GS10, etc.)
    - multpl.com for 2023+ (CAPE only, but up-to-date)
    
    Returns DataFrame with: date, pe10 (CAPE), rate_gs10 (where available)
    """
    # Get base Shiller data
    df_shiller = get_historical_pe(start_date, end_date)
    
    if df_shiller.empty:
        logger.warning("No Shiller data available, trying multpl.com only")
        df_multpl = fetch_multpl_cape()
        if df_multpl is not None:
            if start_date:
                df_multpl = df_multpl[df_multpl['date'] >= start_date]
            if end_date:
                df_multpl = df_multpl[df_multpl['date'] <= end_date]
        return df_multpl if df_multpl is not None else pd.DataFrame()
    
    # Get latest Shiller date
    last_shiller = df_shiller['date'].max()
    logger.info(f"Shiller data ends at: {last_shiller.strftime('%Y-%m')}")
    
    # Fetch multpl.com data to extend
    df_multpl = fetch_multpl_cape()
    
    if df_multpl is not None and not df_multpl.empty:
        # Filter to dates after Shiller data
        df_multpl_new = df_multpl[df_multpl['date'] > last_shiller].copy()
        
        if not df_multpl_new.empty:
            logger.info(f"Extending with {len(df_multpl_new)} months from multpl.com")
            
            # Resample to monthly (first of month) to match Shiller format
            df_multpl_new = df_multpl_new.set_index('date')
            df_multpl_monthly = df_multpl_new.resample('MS').last().dropna()
            df_multpl_monthly = df_multpl_monthly.reset_index()
            
            # Add empty columns to match Shiller schema
            for col in df_shiller.columns:
                if col not in df_multpl_monthly.columns:
                    df_multpl_monthly[col] = None
            
            # Calculate earnings yield from CAPE
            df_multpl_monthly['earnings_yield'] = (1 / df_multpl_monthly['pe10']) * 100
            
            # Combine datasets
            df_combined = pd.concat([df_shiller, df_multpl_monthly[df_shiller.columns]], ignore_index=True)
            df_combined = df_combined.sort_values('date').reset_index(drop=True)
            
            logger.info(f"Combined dataset: {df_combined['date'].min()} to {df_combined['date'].max()}")
            return df_combined
    
    return df_shiller


def calculate_historical_erp(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> pd.DataFrame:
    """
    Calculate historical Equity Risk Premium using actual data.
    
    Uses extended CAPE data (Shiller + multpl.com) for complete coverage.
    ERP = Earnings Yield - 10Y Treasury Yield
    
    Returns DataFrame with: date, pe, pe10 (CAPE), earnings_yield, rate_gs10, erp
    """
    # Use extended data to get current CAPE values
    df = get_extended_cape_data(start_date, end_date)
    if df.empty:
        return pd.DataFrame()
    
    # Ensure rate_gs10 column exists (multpl.com fallback doesn't have it)
    if 'rate_gs10' not in df.columns:
        df['rate_gs10'] = None
    
    # For recent data where we don't have GS10 from Shiller,
    # we need to get it from FRED directly
    if df['rate_gs10'].isna().any():
        try:
            import requests
            from io import StringIO
            
            # Fetch 10Y yield directly from FRED API
            fred_url = "https://fred.stlouisfed.org/graph/fredgraph.csv"
            params = {
                'id': 'DGS10',  # 10-Year Treasury Constant Maturity Rate
                'cosd': '2023-01-01',  # Start date
                'coed': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
            }
            
            response = requests.get(fred_url, params=params, timeout=15)
            response.raise_for_status()
            
            df_yield = pd.read_csv(StringIO(response.text))
            df_yield.columns = ['date', 'rate']
            df_yield['date'] = pd.to_datetime(df_yield['date']).dt.tz_localize(timezone.utc)
            df_yield['rate'] = pd.to_numeric(df_yield['rate'], errors='coerce')
            df_yield = df_yield.dropna()
            
            # Resample to monthly
            df_yield = df_yield.set_index('date')
            df_yield_monthly = df_yield.resample('MS').last()
            
            logger.info(f"Fetched {len(df_yield_monthly)} months of FRED yield data")
            
            # Fill missing rate_gs10 values
            for idx, row in df.iterrows():
                if pd.isna(row['rate_gs10']):
                    date = row['date']
                    # Find nearest yield
                    if date in df_yield_monthly.index:
                        df.at[idx, 'rate_gs10'] = df_yield_monthly.loc[date, 'rate']
                    else:
                        # Find closest date
                        nearest_idx = df_yield_monthly.index.get_indexer([date], method='nearest')[0]
                        if nearest_idx >= 0 and nearest_idx < len(df_yield_monthly):
                            df.at[idx, 'rate_gs10'] = df_yield_monthly.iloc[nearest_idx]['rate']
        except Exception as e:
            logger.warning(f"Could not fetch FRED yield data: {e}")
    
    # Calculate ERP where we have both values
    if 'earnings_yield' in df.columns and 'rate_gs10' in df.columns:
        df['erp'] = df['earnings_yield'] - df['rate_gs10']
    
    return df


# Pre-compute key historical ERP levels for reference
HISTORICAL_ERP_MARKERS = {
    'dot_com_peak': {
        'date': datetime(2000, 3, 1, tzinfo=timezone.utc),
        'pe': 44.2,
        'erp': -3.8,  # Deeply negative - stocks way overvalued vs bonds
        'description': 'Dot-Com bubble peak - worst ERP in modern history'
    },
    'gfc_trough': {
        'date': datetime(2009, 3, 1, tzinfo=timezone.utc),
        'pe': 13.3,
        'erp': 7.2,  # Very high - stocks extremely cheap vs bonds
        'description': 'GFC bottom - generational buying opportunity'
    },
    'covid_crash': {
        'date': datetime(2020, 3, 1, tzinfo=timezone.utc),
        'pe': 18.5,
        'erp': 5.1,  # High - stocks attractive vs near-zero yields
        'description': 'COVID crash - significant buying opportunity'
    },
    'long_term_avg': {
        'pe': 16.5,
        'erp': 3.5,
        'description': 'Long-term historical average (1950-2020)'
    }
}


def get_erp_context(current_erp: float) -> Dict:
    """
    Get context for current ERP level relative to historical markers.
    """
    context = {
        'current_erp': current_erp,
        'vs_dot_com': current_erp - HISTORICAL_ERP_MARKERS['dot_com_peak']['erp'],
        'vs_gfc': current_erp - HISTORICAL_ERP_MARKERS['gfc_trough']['erp'],
        'vs_long_term_avg': current_erp - HISTORICAL_ERP_MARKERS['long_term_avg']['erp'],
    }
    
    # Determine regime
    if current_erp < 0:
        context['regime'] = 'extreme_bubble'
        context['regime_description'] = 'Negative ERP - stocks worse than bonds'
    elif current_erp < 1.5:
        context['regime'] = 'bubble'
        context['regime_description'] = 'Bubble territory - similar to late 1990s'
    elif current_erp < 3:
        context['regime'] = 'expensive'
        context['regime_description'] = 'Below average - stretched valuations'
    elif current_erp < 5:
        context['regime'] = 'fair_value'
        context['regime_description'] = 'Fair value - reasonable risk/reward'
    elif current_erp < 7:
        context['regime'] = 'attractive'
        context['regime_description'] = 'Above average - favorable for equities'
    else:
        context['regime'] = 'generational'
        context['regime_description'] = 'Generational opportunity - rare extreme'
    
    return context

