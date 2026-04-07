"""
EODHD API Client

Handles direct API communication with EODHD.
"""

import time
from datetime import datetime, date, timedelta
from typing import Optional, Dict, List
import requests
import pandas as pd
import numpy as np
from loguru import logger


class EODHDDataProvider:
    """Client for EODHD API."""
    
    BASE_URL = "https://eodhistoricaldata.com/api"
    
    def __init__(self, api_key: str):
        """
        Initialize EODHD data provider.
        
        Args:
            api_key: EODHD API key
        """
        self.api_key = api_key
        self.last_request_time = None
        self.request_count = 0
        self.requests_per_minute = 60  # Conservative default, adjust based on your plan
    
    def _make_request(
        self,
        endpoint: str,
        params: Dict,
        max_retries: int = 3,
        retry_delay: int = 5,
    ) -> Optional[Dict]:
        """
        Make API request with rate limiting and error handling.
        
        Args:
            endpoint: API endpoint (e.g., '/intraday/SPY.US')
            params: Request parameters
            max_retries: Maximum retry attempts
            retry_delay: Delay between retries (seconds)
        
        Returns:
            JSON response as dict, or None if failed
        """
        url = f"{self.BASE_URL}{endpoint}"
        params['api_token'] = self.api_key
        params['fmt'] = 'json'
        
        # Rate limiting
        self._wait_for_rate_limit()
        
        for attempt in range(max_retries):
            try:
                response = requests.get(url, params=params, timeout=30)
                
                if response.status_code == 200:
                    data = response.json()
                    self.request_count += 1
                    self.last_request_time = datetime.now()
                    return data
                
                elif response.status_code == 429:
                    # Rate limit exceeded
                    logger.warning(f"Rate limit exceeded, waiting {retry_delay * 2} seconds...")
                    time.sleep(retry_delay * 2)
                    continue
                
                elif response.status_code == 404:
                    logger.warning(f"Symbol not found: {endpoint}")
                    return None
                
                else:
                    logger.error(f"API error {response.status_code}: {response.text[:200]}")
                    if attempt < max_retries - 1:
                        time.sleep(retry_delay)
                        continue
                    return None
                    
            except requests.exceptions.Timeout:
                logger.warning(f"Request timeout (attempt {attempt + 1}/{max_retries})")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    continue
                return None
                
            except Exception as e:
                logger.error(f"Request error: {e}")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    continue
                return None
        
        return None
    
    def _wait_for_rate_limit(self):
        """Wait if needed to respect rate limits."""
        if self.last_request_time is None:
            return
        
        elapsed = (datetime.now() - self.last_request_time).total_seconds()
        min_interval = 60.0 / self.requests_per_minute
        
        if elapsed < min_interval:
            sleep_time = min_interval - elapsed
            time.sleep(sleep_time)
    
    def get_intraday_data(
        self,
        symbol: str,
        start_datetime: datetime,
        end_datetime: datetime,
        interval: str = '5m',
    ) -> Optional[pd.DataFrame]:
        """
        Fetch intraday data from EODHD API.
        
        Args:
            symbol: Symbol in EODHD format (e.g., 'SPY.US')
            start_datetime: Start datetime (e.g., datetime(1990, 1, 1, 9, 30))
            end_datetime: End datetime (e.g., datetime(1990, 1, 1, 16, 0))
            interval: Bar interval ('1m', '5m', '15m', '30m', '1h', '4h')
        
        Returns:
            DataFrame with columns: timestamp, open, high, low, close, volume
            Returns None if error or no data
        """
        endpoint = f"/intraday/{symbol}"
        
        # EODHD API expects Unix timestamps (numbers)
        from_timestamp = int(start_datetime.timestamp())
        to_timestamp = int(end_datetime.timestamp())
        
        params = {
            'interval': interval,
            'from': from_timestamp,
            'to': to_timestamp,
        }
        
        logger.debug(f"Fetching intraday: {symbol} from {start_datetime} to {end_datetime} (interval={interval}, timestamps={from_timestamp}-{to_timestamp})")
        
        data = self._make_request(endpoint, params)
        
        if data is None or len(data) == 0:
            return None
        
        # Parse response
        df = pd.DataFrame(data)
        
        if len(df) == 0:
            return None
        
        # Parse timestamp
        if 'datetime' in df.columns:
            df['timestamp'] = pd.to_datetime(df['datetime'])
        elif 'timestamp' in df.columns:
            # Handle timezone offset if present
            if 'gmtoffset' in df.columns:
                df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s') + pd.to_timedelta(df['gmtoffset'], unit='s')
            else:
                df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
        else:
            logger.error(f"No timestamp column found in response: {df.columns.tolist()}")
            return None
        
        # Rename columns to standard format
        column_map = {
            'open': 'open',
            'high': 'high',
            'low': 'low',
            'close': 'close',
            'volume': 'volume',
        }
        
        # Select and rename columns
        df = df[['timestamp'] + [c for c in column_map.keys() if c in df.columns]].copy()
        df = df.rename(columns={'timestamp': 'date'})
        
        # Ensure numeric types
        for col in ['open', 'high', 'low', 'close', 'volume']:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # Sort by timestamp
        df = df.sort_values('date').reset_index(drop=True)
        
        logger.info(f"Fetched {len(df)} bars for {symbol} ({start_datetime} to {end_datetime})")
        
        return df
    
    def test_api_access(self) -> bool:
        """Test API access with a simple request."""
        logger.info("Testing EODHD API access...")
        
        # Test with SPY, single day
        test_date = datetime(2024, 1, 2, 9, 30)  # Market open
        end_date = datetime(2024, 1, 2, 16, 0)    # Market close
        
        df = self.get_intraday_data('SPY.US', test_date, end_date, interval='5m')
        
        if df is not None and len(df) > 0:
            logger.info(f"✅ API access successful! Fetched {len(df)} bars")
            logger.info(f"   Date range: {df['date'].min()} to {df['date'].max()}")
            return True
        else:
            logger.error("❌ API access failed - no data returned")
            return False

