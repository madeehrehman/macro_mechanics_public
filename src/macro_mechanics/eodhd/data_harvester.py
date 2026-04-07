"""
EODHD Data Harvester

Harvests intraday 5-minute bars from EODHD API and stores in database.
Primary method: Intraday endpoint for all symbols (1990-2024).
"""

import sys
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Tuple
from pathlib import Path
import json
import pandas as pd
from loguru import logger

from macro_mechanics.eodhd.data_provider import EODHDDataProvider
from macro_mechanics.config import Config
from macro_mechanics.database.session import get_marketdata_engine, marketdata_session_scope
from macro_mechanics.database.models import MARKETDATA_SCHEMA
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert


class EODHDDataHarvester:
    """Harvests EODHD data and stores in database."""
    
    # Ticker mapping: Internal symbol -> EODHD format
    TICKER_MAP = {
        'SPY': 'SPY.US',
        'QQQ': 'QQQ.US',
        'IWM': 'IWM.US',
        'RSP': 'RSP.US',
        'TLT': 'TLT.US',
        'IEF': 'IEF.US',
        'SHY': 'SHY.US',
        'LQD': 'LQD.US',
        'HYG': 'HYG.US',
        'XLK': 'XLK.US',
        'XLY': 'XLY.US',
        'XLP': 'XLP.US',
        'XLU': 'XLU.US',
        'XLI': 'XLI.US',
        'XLF': 'XLF.US',
        'XLE': 'XLE.US',
        'XLV': 'XLV.US',
        'XLB': 'XLB.US',
        'XME': 'XME.US',
        'GLD': 'GLD.US',
        'USO': 'USO.US',
        'CPER': 'CPER.US',
        'DBA': 'DBA.US',
        # VIX might need special handling - test first
        # VIX might need special handling - test first
        # 'VIX': 'VIX.INDX',  # Verify this format - commented out until tested
    }
    
    def __init__(self, api_key: Optional[str] = None, config: Optional[Config] = None):
        """
        Initialize harvester.
        
        Args:
            api_key: EODHD API key (if None, uses config)
            config: Config instance (if None, creates new)
        """
        if config is None:
            config = Config()
        
        if api_key is None:
            api_key = config.eodhd.api_key
        
        self.config = config
        self.provider = EODHDDataProvider(api_key)
        self.progress_file = Path("data/eodhd_harvest_progress.json")
        self.progress_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Load progress
        self.progress = self._load_progress()
    
    def _load_progress(self) -> Dict:
        """Load harvest progress from file."""
        if self.progress_file.exists():
            try:
                with open(self.progress_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load progress: {e}")
        return {}
    
    def _save_progress(self):
        """Save harvest progress to file."""
        try:
            with open(self.progress_file, 'w') as f:
                json.dump(self.progress, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save progress: {e}")
    
    def _chunk_date_range(
        self,
        start_date: date,
        end_date: date,
        chunk_days: int = 30,
        interval: str = '5m',
    ) -> List[Tuple[datetime, datetime]]:
        """
        Split date range into chunks for API requests.
        
        Uses optimal chunk sizes based on interval:
        - 1-minute: 120 days max (API limit)
        - 5-minute: 600 days max (API limit)
        - Other: Use provided chunk_days
        
        Args:
            start_date: Start date
            end_date: End date
            chunk_days: Days per chunk (default, may be overridden)
            interval: Bar interval ('1m', '5m', etc.)
        
        Returns:
            List of (start_datetime, end_datetime) tuples
        """
        # Determine optimal chunk size based on interval
        if interval == '1m':
            max_chunk_days = 120  # API limit for 1-minute data
        elif interval == '5m':
            max_chunk_days = 600  # API limit for 5-minute data
        else:
            max_chunk_days = chunk_days
        
        # Use the smaller of provided chunk_days or max_chunk_days
        actual_chunk_days = min(chunk_days, max_chunk_days)
        
        chunks = []
        current = start_date
        
        while current <= end_date:
            chunk_end = min(current + timedelta(days=actual_chunk_days - 1), end_date)
            
            # Market hours: 09:30 - 16:00 ET
            start_dt = datetime.combine(current, datetime.min.time().replace(hour=9, minute=30))
            end_dt = datetime.combine(chunk_end, datetime.min.time().replace(hour=16, minute=0))
            
            chunks.append((start_dt, end_dt))
            current = chunk_end + timedelta(days=1)
        
        return chunks
    
    def _get_last_harvested_date(self, symbol: str, interval: str = '1m') -> Optional[date]:
        """Get last harvested date for symbol from database."""
        try:
            engine = get_marketdata_engine(self.config.database)
            
            query = f"""
                SELECT MAX(date::date) as last_date
                FROM {MARKETDATA_SCHEMA}.eodhd_price_data
                WHERE symbol = :symbol AND bar_size = :bar_size
            """
            
            # Map interval to bar_size
            bar_size_map = {
                '1m': '1 min',
                '5m': '5 mins',
            }
            bar_size = bar_size_map.get(interval, f"{interval.replace('m', ' mins')}")
            
            result = pd.read_sql(text(query), engine, params={'symbol': symbol, 'bar_size': bar_size})
            
            
            if len(result) > 0 and result.iloc[0]['last_date'] is not None:
                return result.iloc[0]['last_date']
            
            return None
        except Exception as e:
            logger.debug(f"Could not get last harvested date for {symbol}: {e}")
            return None
    
    def _save_bars_to_database(self, df: pd.DataFrame, symbol: str, bar_size: str = '5 mins'):
        """
        Save bars to database using bulk insert.
        
        Args:
            df: DataFrame with columns: date, open, high, low, close, volume
            symbol: Symbol name (internal format, e.g., 'SPY')
            bar_size: Bar size (e.g., '5 mins')
        """
        if df is None or len(df) == 0:
            return
        
        try:
            with marketdata_session_scope(self.config.database) as session:
                from macro_mechanics.database.models import EODHDPriceData
                
                # Process in batches to avoid SQL statement size limits
                batch_size = 100  # Small batches to avoid SQL statement size limits
                total_rows = len(df)
                total_saved = 0
                
                for batch_start in range(0, total_rows, batch_size):
                    batch_end = min(batch_start + batch_size, total_rows)
                    batch_df = df.iloc[batch_start:batch_end]
                    
                    # Prepare records for this batch
                    records = []
                    for _, row in batch_df.iterrows():
                        records.append({
                            'symbol': symbol,
                            'date': row['date'],
                            'bar_size': bar_size,
                            'open': float(row['open']),
                            'high': float(row['high']),
                            'low': float(row['low']),
                            'close': float(row['close']),
                            'adjusted_close': float(row.get('adjusted_close', row['close'])),
                            'volume': int(row['volume']) if pd.notna(row['volume']) else None,
                        })
                    
                    # Bulk upsert for this batch
                    stmt = insert(EODHDPriceData).values(records)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=['symbol', 'date', 'bar_size'],
                        set_={
                            'open': stmt.excluded.open,
                            'high': stmt.excluded.high,
                            'low': stmt.excluded.low,
                            'close': stmt.excluded.close,
                            'adjusted_close': stmt.excluded.adjusted_close,
                            'volume': stmt.excluded.volume,
                            'updated_at': text('NOW()'),
                        }
                    )
                    
                    session.execute(stmt)
                    session.commit()
                    
                    total_saved += len(records)
                
                logger.info(f"Saved {total_saved} bars for {symbol} to database ({len(df)} total, {batch_size} per batch)")
                
        except Exception as e:
            logger.error(f"Failed to save bars for {symbol}: {e}")
            raise
    
    def harvest_intraday_data(
        self,
        symbols: List[str],
        start_date: date = date(2004, 1, 1),  # Default: 2004 (1-minute data starts here)
        end_date: date = date(2025, 12, 31),  # End date (Dec 31, 2025)
        interval: str = '1m',  # Default: 1-minute (available from 2004)
        chunk_days: int = 120,  # Default: 120 days (max for 1-minute, minimizes API calls)
        resume: bool = True,
    ):
        """
        Harvest intraday data for symbols.
        
        Args:
            symbols: List of symbols (internal format, e.g., ['SPY', 'TLT'])
            start_date: Start date (default: 1990-01-01)
            end_date: End date (default: 2024-12-31)
            interval: Bar interval (default: '5m')
            chunk_days: Days per API request chunk
            resume: If True, skip already-harvested date ranges
        """
        logger.info("="*70)
        logger.info("EODHD DATA HARVEST")
        logger.info("="*70)
        logger.info(f"Symbols: {symbols}")
        logger.info(f"Date range: {start_date} to {end_date}")
        logger.info(f"Interval: {interval}")
        logger.info(f"Chunk size: {chunk_days} days")
        logger.info("")
        
        total_symbols = len(symbols)
        
        for symbol_idx, symbol in enumerate(symbols, 1):
            logger.info(f"[{symbol_idx}/{total_symbols}] Processing {symbol}...")
            
            # Map to EODHD format
            eodhd_symbol = self.TICKER_MAP.get(symbol, f"{symbol}.US")
            logger.info(f"   EODHD format: {eodhd_symbol}")
            
            # Check resume
            actual_start = start_date
            if resume:
                last_date = self._get_last_harvested_date(symbol, interval)
                if last_date and last_date >= start_date:
                    actual_start = last_date + timedelta(days=1)
                    logger.info(f"   Resuming from {actual_start} (last harvested: {last_date})")
            
            if actual_start > end_date:
                logger.info(f"   ✅ Already complete (last date: {last_date} >= end: {end_date})")
                continue
            
            # Chunk date range (uses optimal size based on interval)
            chunks = self._chunk_date_range(actual_start, end_date, chunk_days, interval)
            logger.info(f"   Chunks: {len(chunks)} (chunk size: {chunk_days} days, interval: {interval})")
            
            total_bars = 0
            
            for chunk_idx, (chunk_start, chunk_end) in enumerate(chunks, 1):
                logger.info(f"   Chunk {chunk_idx}/{len(chunks)}: {chunk_start.date()} to {chunk_end.date()}")
                
                # Fetch data
                df = self.provider.get_intraday_data(
                    eodhd_symbol,
                    chunk_start,
                    chunk_end,
                    interval=interval,
                )
                
                if df is not None and len(df) > 0:
                    # Map interval to bar_size for database
                    bar_size_map = {
                        '1m': '1 min',
                        '5m': '5 mins',
                    }
                    bar_size = bar_size_map.get(interval, f"{interval.replace('m', ' mins')}")
                    
                    # Save to database
                    self._save_bars_to_database(df, symbol, bar_size=bar_size)
                    total_bars += len(df)
                    logger.info(f"      [OK] Saved {len(df)} bars (total: {total_bars})")
                else:
                    logger.warning(f"      [NO DATA] No data for chunk {chunk_start.date()} to {chunk_end.date()}")
                
                # Update progress
                self.progress[symbol] = {
                    'last_harvested_date': chunk_end.date().isoformat(),
                    'total_bars': total_bars,
                    'status': 'in_progress' if chunk_idx < len(chunks) else 'complete',
                }
                self._save_progress()
            
            logger.info(f"   [OK] {symbol} complete: {total_bars} bars harvested")
            logger.info("")
        
        logger.info("="*70)
        logger.info("HARVEST COMPLETE")
        logger.info("="*70)


def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Harvest EODHD intraday data")
    parser.add_argument("--symbols", nargs="+", help="Symbols to harvest (e.g., SPY TLT)")
    parser.add_argument("--all", action="store_true", help="Harvest all symbols")
    parser.add_argument("--start-date", type=str, default="1990-01-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", type=str, default="2024-12-31", help="End date (YYYY-MM-DD)")
    parser.add_argument("--interval", type=str, default="5m", help="Bar interval (5m, 1m, etc.)")
    parser.add_argument("--chunk-days", type=int, default=30, help="Days per API request chunk")
    parser.add_argument("--no-resume", action="store_true", help="Don't resume from last date")
    
    args = parser.parse_args()
    
    # Parse dates
    start_date = datetime.strptime(args.start_date, "%Y-%m-%d").date()
    end_date = datetime.strptime(args.end_date, "%Y-%m-%d").date()
    
    # Get symbols
    if args.all:
        symbols = list(EODHDDataHarvester.TICKER_MAP.keys())
    elif args.symbols:
        symbols = args.symbols
    else:
        # Default: Critical symbols
        symbols = ['TLT', 'SPY']  # Start with critical ones
    
    harvester = EODHDDataHarvester()
    
    harvester.harvest_intraday_data(
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        interval=args.interval,
        chunk_days=args.chunk_days,
        resume=not args.no_resume,
    )


if __name__ == "__main__":
    main()

