"""
IBKR Data Harvester for RL Training Data Expansion

Connects to TWS/Gateway and harvests historical data for all instruments
needed by the Money Rotation RL agent.

INSTRUMENTS HARVESTED:
- Equity ETFs: SPY, QQQ, IWM, RSP
- Sector ETFs: XLK, XLY, XLP, XLU, XLI, XME, XLF, XLE, XLV, XLB
- Bond ETFs: TLT, IEF, SHY, LQD, HYG
- Commodity: GLD (Gold), USO (Oil), CPER (Copper)
- Volatility: VIX (index), VIXY (ETF)
- Crypto: via separate API (IBKR doesn't support crypto directly)

STORAGE:
- PostgreSQL: Primary storage for fast retrieval and incremental updates
- CSV: Backup/export for portability

USAGE:
    python -m macro_mechanics.ibkr.data_harvester --years 10 --bar-size "1 day"
    python -m macro_mechanics.ibkr.data_harvester --update  # Incremental update

REQUIREMENTS:
    pip install ib_insync
    TWS or IB Gateway must be running with API enabled
"""

import asyncio
import argparse
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import pandas as pd
import numpy as np
from pathlib import Path

try:
    from ib_insync import IB, Stock, Index, Future, Contract, util
    IB_AVAILABLE = True
except ImportError:
    IB_AVAILABLE = False
    print("WARNING: ib_insync not installed. Run: pip install ib_insync")

try:
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    DB_AVAILABLE = True
except ImportError:
    DB_AVAILABLE = False
    print("WARNING: sqlalchemy not installed for database persistence")


@dataclass
class InstrumentConfig:
    """Configuration for an instrument to harvest."""
    symbol: str
    sec_type: str  # STK, IND, FUT
    exchange: str
    currency: str = "USD"
    primary_exchange: str = ""
    description: str = ""


# Bar sizes for different use cases
BAR_SIZES = {
    'daily': '1 day',
    'hourly': '1 hour',
    'intraday': '5 mins',
    'detailed': '1 min',
}

# Intraday instruments (subset - most important for rotation signals)
INTRADAY_INSTRUMENTS = [
    'SPY', 'QQQ', 'IWM',           # Core indices
    'XLK', 'XLY', 'XLP', 'XLU',    # Key sectors
    'TLT', 'HYG',                   # Bonds
    'GLD', 'USO',                   # Commodities
    'VIX',                          # Volatility
]

# All instruments we need for the Money Rotation RL agent
INSTRUMENTS = {
    # Core equity indices
    "SPY": InstrumentConfig("SPY", "STK", "SMART", "USD", "ARCA", "S&P 500 ETF"),
    "QQQ": InstrumentConfig("QQQ", "STK", "SMART", "USD", "NASDAQ", "Nasdaq 100 ETF"),
    "IWM": InstrumentConfig("IWM", "STK", "SMART", "USD", "ARCA", "Russell 2000 ETF"),
    "RSP": InstrumentConfig("RSP", "STK", "SMART", "USD", "ARCA", "Equal Weight S&P 500"),
    
    # Sector ETFs (critical for rotation signals)
    "XLK": InstrumentConfig("XLK", "STK", "SMART", "USD", "ARCA", "Technology"),
    "XLY": InstrumentConfig("XLY", "STK", "SMART", "USD", "ARCA", "Consumer Discretionary"),
    "XLP": InstrumentConfig("XLP", "STK", "SMART", "USD", "ARCA", "Consumer Staples"),
    "XLU": InstrumentConfig("XLU", "STK", "SMART", "USD", "ARCA", "Utilities"),
    "XLI": InstrumentConfig("XLI", "STK", "SMART", "USD", "ARCA", "Industrials"),
    "XLF": InstrumentConfig("XLF", "STK", "SMART", "USD", "ARCA", "Financials"),
    "XLE": InstrumentConfig("XLE", "STK", "SMART", "USD", "ARCA", "Energy"),
    "XLV": InstrumentConfig("XLV", "STK", "SMART", "USD", "ARCA", "Healthcare"),
    "XLB": InstrumentConfig("XLB", "STK", "SMART", "USD", "ARCA", "Materials"),
    "XME": InstrumentConfig("XME", "STK", "SMART", "USD", "ARCA", "Metals & Mining"),
    
    # Bond ETFs
    "TLT": InstrumentConfig("TLT", "STK", "SMART", "USD", "ARCA", "20+ Year Treasury"),
    "IEF": InstrumentConfig("IEF", "STK", "SMART", "USD", "ARCA", "7-10 Year Treasury"),
    "SHY": InstrumentConfig("SHY", "STK", "SMART", "USD", "ARCA", "1-3 Year Treasury"),
    "LQD": InstrumentConfig("LQD", "STK", "SMART", "USD", "ARCA", "Investment Grade Corp"),
    "HYG": InstrumentConfig("HYG", "STK", "SMART", "USD", "ARCA", "High Yield Corp"),
    
    # Commodities
    "GLD": InstrumentConfig("GLD", "STK", "SMART", "USD", "ARCA", "Gold"),
    "USO": InstrumentConfig("USO", "STK", "SMART", "USD", "ARCA", "Oil"),
    "CPER": InstrumentConfig("CPER", "STK", "SMART", "USD", "ARCA", "Copper"),
    "DBA": InstrumentConfig("DBA", "STK", "SMART", "USD", "ARCA", "Agriculture"),
    
    # Volatility (VIX as index)
    "VIX": InstrumentConfig("VIX", "IND", "CBOE", "USD", "", "Volatility Index"),
    
    # International (for global rotation)
    "EFA": InstrumentConfig("EFA", "STK", "SMART", "USD", "ARCA", "EAFE Developed"),
    "EEM": InstrumentConfig("EEM", "STK", "SMART", "USD", "ARCA", "Emerging Markets"),
    "FXI": InstrumentConfig("FXI", "STK", "SMART", "USD", "ARCA", "China"),
}


class IBKRDataHarvester:
    """
    Harvests historical data from IBKR TWS/Gateway.
    
    Connects to TWS, fetches historical bars for all configured instruments,
    and saves to CSV/database.
    """
    
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 7496,  # TWS live trading. Use 7497 for paper
        client_id: int = 1,
    ):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.ib: Optional[IB] = None
        self.data_dir = Path("data/ibkr")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
    def connect(self) -> bool:
        """Connect to TWS/Gateway."""
        if not IB_AVAILABLE:
            print("ERROR: ib_insync not installed")
            return False
            
        try:
            self.ib = IB()
            self.ib.connect(self.host, self.port, clientId=self.client_id)
            print(f"Connected to IBKR at {self.host}:{self.port}")
            return True
        except Exception as e:
            print(f"Failed to connect: {e}")
            print("Make sure TWS/Gateway is running with API enabled")
            return False
    
    def disconnect(self):
        """Disconnect from TWS/Gateway."""
        if self.ib and self.ib.isConnected():
            self.ib.disconnect()
            print("Disconnected from IBKR")
    
    def _create_contract(self, config: InstrumentConfig) -> Contract:
        """Create an IB contract from config."""
        if config.sec_type == "STK":
            contract = Stock(config.symbol, config.exchange, config.currency)
            if config.primary_exchange:
                contract.primaryExchange = config.primary_exchange
        elif config.sec_type == "IND":
            contract = Index(config.symbol, config.exchange, config.currency)
        else:
            raise ValueError(f"Unsupported security type: {config.sec_type}")
        return contract
    
    def fetch_historical_data(
        self,
        symbol: str,
        duration: str = "10 Y",  # 10 years
        bar_size: str = "1 day",
        what_to_show: str = "TRADES",
    ) -> Optional[pd.DataFrame]:
        """
        Fetch historical data for a single instrument.
        
        Args:
            symbol: Instrument symbol (must be in INSTRUMENTS)
            duration: How far back to fetch (e.g., "10 Y", "5 Y", "1 Y")
            bar_size: Bar size (e.g., "1 day", "1 hour", "5 mins")
            what_to_show: Data type (TRADES, MIDPOINT, BID, ASK)
        
        Returns:
            DataFrame with OHLCV data or None if failed
        """
        if symbol not in INSTRUMENTS:
            print(f"Unknown symbol: {symbol}")
            return None
        
        config = INSTRUMENTS[symbol]
        contract = self._create_contract(config)
        
        # VIX uses different data type
        if config.sec_type == "IND":
            what_to_show = "TRADES"  # For indices
        
        print(f"Fetching {symbol} ({config.description})...")
        
        try:
            # Request historical data
            bars = self.ib.reqHistoricalData(
                contract,
                endDateTime="",  # Up to now
                durationStr=duration,
                barSizeSetting=bar_size,
                whatToShow=what_to_show,
                useRTH=True,  # Regular trading hours only
                formatDate=1,
            )
            
            if not bars:
                print(f"  No data returned for {symbol}")
                return None
            
            # Convert to DataFrame
            df = util.df(bars)
            df['symbol'] = symbol
            
            print(f"  Got {len(df)} bars from {df['date'].min()} to {df['date'].max()}")
            return df
            
        except Exception as e:
            print(f"  Error fetching {symbol}: {e}")
            return None
    
    def harvest_all(
        self,
        duration: str = "10 Y",
        bar_size: str = "1 day",
        symbols: Optional[List[str]] = None,
        save_to_csv: bool = True,
        save_to_db: bool = True,  # Default: save to database
    ) -> Dict[str, pd.DataFrame]:
        """
        Harvest historical data for all (or specified) instruments.
        
        Args:
            duration: How far back to fetch
            bar_size: Bar size
            symbols: List of symbols to fetch, or None for all
            save_to_csv: Save each instrument to CSV
            save_to_db: Save to PostgreSQL database
        
        Returns:
            Dict of symbol -> DataFrame
        """
        if symbols is None:
            symbols = list(INSTRUMENTS.keys())
        
        results = {}
        failed = []
        
        print(f"\n{'='*60}")
        print(f"IBKR Data Harvest")
        print(f"{'='*60}")
        print(f"Duration: {duration}")
        print(f"Bar Size: {bar_size}")
        print(f"Instruments: {len(symbols)}")
        print(f"{'='*60}\n")
        
        for i, symbol in enumerate(symbols, 1):
            print(f"[{i}/{len(symbols)}] ", end="")
            
            df = self.fetch_historical_data(symbol, duration, bar_size)
            
            if df is not None and len(df) > 0:
                results[symbol] = df
                
                if save_to_csv:
                    csv_path = self.data_dir / f"{symbol}_{bar_size.replace(' ', '')}.csv"
                    df.to_csv(csv_path, index=False)
                    print(f"  Saved to {csv_path}")
            else:
                failed.append(symbol)
            
            # Rate limiting - IBKR has limits on historical data requests
            self.ib.sleep(1)
        
        # Summary
        print(f"\n{'='*60}")
        print(f"HARVEST COMPLETE")
        print(f"{'='*60}")
        print(f"Success: {len(results)}/{len(symbols)}")
        if failed:
            print(f"Failed: {failed}")
        
        # Combine all data into single file for easy loading
        if results:
            combined = pd.concat(results.values(), ignore_index=True)
            combined_path = self.data_dir / f"all_instruments_{bar_size.replace(' ', '')}.csv"
            combined.to_csv(combined_path, index=False)
            print(f"\nCombined data saved to: {combined_path}")
            print(f"Total rows: {len(combined):,}")
            print(f"Date range: {combined['date'].min()} to {combined['date'].max()}")
            
            # Save to database for fast retrieval
            if save_to_db:
                print(f"\nSaving to PostgreSQL database...")
                rows = self.save_to_database(combined, bar_size)
                print(f"Database: {rows:,} rows upserted")
        
        return results
    
    def harvest_intraday(
        self,
        duration: str = "5 D",  # 5 days of intraday data (IBKR limit for 5-min bars)
        bar_size: str = "5 mins",
        symbols: Optional[List[str]] = None,
        save_to_csv: bool = True,
        save_to_db: bool = True,
    ) -> Dict[str, pd.DataFrame]:
        """
        Harvest intraday data for key rotation signals.
        
        IBKR limits:
        - 5-min bars: up to 60 days
        - 1-min bars: up to 30 days
        
        For RL training, we want to capture:
        - Opening dynamics (gap, first 30 min range)
        - Cross-asset rotation throughout day
        - Closing dynamics (last hour)
        
        Args:
            duration: How far back (default 5D for dense data)
            bar_size: Bar size (5 mins recommended for rotation signals)
            symbols: Symbols to fetch (defaults to INTRADAY_INSTRUMENTS)
            save_to_csv: Save to CSV files
            save_to_db: Save to database
        
        Returns:
            Dict of symbol -> DataFrame
        """
        if symbols is None:
            symbols = INTRADAY_INSTRUMENTS
        
        results = {}
        failed = []
        
        print(f"\n{'='*60}")
        print(f"IBKR Intraday Data Harvest")
        print(f"{'='*60}")
        print(f"Duration: {duration}")
        print(f"Bar Size: {bar_size}")
        print(f"Instruments: {len(symbols)}")
        print(f"{'='*60}\n")
        
        for i, symbol in enumerate(symbols, 1):
            print(f"[{i}/{len(symbols)}] ", end="")
            
            df = self.fetch_historical_data(symbol, duration, bar_size)
            
            if df is not None and len(df) > 0:
                results[symbol] = df
                
                if save_to_csv:
                    # Use separate directory for intraday
                    intraday_dir = self.data_dir / "intraday"
                    intraday_dir.mkdir(parents=True, exist_ok=True)
                    csv_path = intraday_dir / f"{symbol}_{bar_size.replace(' ', '')}.csv"
                    df.to_csv(csv_path, index=False)
                    print(f"  Saved to {csv_path}")
            else:
                failed.append(symbol)
            
            # Rate limiting
            self.ib.sleep(1)
        
        # Summary
        print(f"\n{'='*60}")
        print(f"INTRADAY HARVEST COMPLETE")
        print(f"{'='*60}")
        print(f"Success: {len(results)}/{len(symbols)}")
        if failed:
            print(f"Failed: {failed}")
        
        # Combine and save
        if results:
            combined = pd.concat(results.values(), ignore_index=True)
            intraday_dir = self.data_dir / "intraday"
            combined_path = intraday_dir / f"all_intraday_{bar_size.replace(' ', '')}.csv"
            combined.to_csv(combined_path, index=False)
            print(f"\nCombined intraday data saved to: {combined_path}")
            print(f"Total rows: {len(combined):,}")
            print(f"Date range: {combined['date'].min()} to {combined['date'].max()}")
            
            # Save to database
            if save_to_db:
                print(f"\nSaving intraday data to database...")
                rows = self.save_to_database(combined, bar_size)
                print(f"Database: {rows:,} rows upserted")
        
        return results
    
    def get_data_stats(self) -> pd.DataFrame:
        """Get statistics on available local data."""
        stats = []
        
        for csv_file in self.data_dir.glob("*.csv"):
            if csv_file.name.startswith("all_"):
                continue
            try:
                df = pd.read_csv(csv_file)
                symbol = csv_file.stem.split("_")[0]
                stats.append({
                    'symbol': symbol,
                    'rows': len(df),
                    'start_date': df['date'].min(),
                    'end_date': df['date'].max(),
                    'file': csv_file.name,
                })
            except Exception as e:
                print(f"Error reading {csv_file}: {e}")
        
        return pd.DataFrame(stats)
    
    def save_to_database(
        self,
        df: pd.DataFrame,
        bar_size: str = "1 day",
    ) -> int:
        """
        Save DataFrame to PostgreSQL database.
        
        Uses upsert to handle incremental updates (new data overwrites old).
        
        Args:
            df: DataFrame with columns: date, symbol, open, high, low, close, volume, average, barCount
            bar_size: Bar size string for metadata
        
        Returns:
            Number of rows upserted
        """
        if not DB_AVAILABLE:
            print("Database not available (sqlalchemy not installed)")
            return 0
        
        try:
            from macro_mechanics.config import Config
            from macro_mechanics.database.models import IBKRPriceData, Base, MARKETDATA_SCHEMA
            
            config = Config()
            engine = create_engine(config.database.marketdata_url)
            
            # Ensure schema and table exist
            with engine.connect() as conn:
                conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {MARKETDATA_SCHEMA}"))
                conn.commit()
            
            Base.metadata.create_all(engine, tables=[IBKRPriceData.__table__])
            
            Session = sessionmaker(bind=engine)
            session = Session()
            
            rows_upserted = 0
            batch_size = 1000
            
            # Process in batches
            for i in range(0, len(df), batch_size):
                batch = df.iloc[i:i+batch_size]
                
                for _, row in batch.iterrows():
                    stmt = pg_insert(IBKRPriceData).values(
                        symbol=row['symbol'],
                        date=pd.to_datetime(row['date']),
                        open=float(row['open']),
                        high=float(row['high']),
                        low=float(row['low']),
                        close=float(row['close']),
                        volume=int(row['volume']) if pd.notna(row.get('volume')) else None,
                        average=float(row['average']) if pd.notna(row.get('average')) else None,
                        bar_count=int(row['barCount']) if pd.notna(row.get('barCount')) else None,
                        bar_size=bar_size,
                        source="ibkr",
                    ).on_conflict_do_update(
                        index_elements=['symbol', 'date'],
                        set_={
                            'open': float(row['open']),
                            'high': float(row['high']),
                            'low': float(row['low']),
                            'close': float(row['close']),
                            'volume': int(row['volume']) if pd.notna(row.get('volume')) else None,
                            'average': float(row['average']) if pd.notna(row.get('average')) else None,
                            'bar_count': int(row['barCount']) if pd.notna(row.get('barCount')) else None,
                            'updated_at': datetime.now(timezone.utc),
                        }
                    )
                    session.execute(stmt)
                    rows_upserted += 1
                
                session.commit()
                print(f"  Upserted {min(i + batch_size, len(df)):,}/{len(df):,} rows...")
            
            session.close()
            return rows_upserted
            
        except Exception as e:
            print(f"Database error: {e}")
            return 0
    
    def load_from_database(
        self,
        symbols: Optional[List[str]] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Optional[pd.DataFrame]:
        """
        Load IBKR price data from PostgreSQL database.
        
        Args:
            symbols: List of symbols to load (None = all)
            start_date: Start date filter
            end_date: End date filter
        
        Returns:
            DataFrame with OHLCV data or None if failed
        """
        if not DB_AVAILABLE:
            print("Database not available")
            return None
        
        try:
            from macro_mechanics.config import Config
            from macro_mechanics.database.models import IBKRPriceData, MARKETDATA_SCHEMA
            
            config = Config()
            engine = create_engine(config.database.marketdata_url)
            
            query = f"SELECT * FROM {MARKETDATA_SCHEMA}.ibkr_price_data WHERE 1=1"
            params = {}
            
            if symbols:
                query += " AND symbol IN :symbols"
                params['symbols'] = tuple(symbols)
            
            if start_date:
                query += " AND date >= :start_date"
                params['start_date'] = start_date
            
            if end_date:
                query += " AND date <= :end_date"
                params['end_date'] = end_date
            
            query += " ORDER BY symbol, date"
            
            df = pd.read_sql(text(query), engine, params=params)
            
            if len(df) > 0:
                print(f"Loaded {len(df):,} rows from database")
                print(f"Symbols: {df['symbol'].nunique()}")
                print(f"Date range: {df['date'].min()} to {df['date'].max()}")
            
            return df
            
        except Exception as e:
            print(f"Database error: {e}")
            return None
    
    def get_db_stats(self) -> Optional[pd.DataFrame]:
        """Get statistics on data stored in database."""
        if not DB_AVAILABLE:
            return None
        
        try:
            from macro_mechanics.config import Config
            from macro_mechanics.database.models import MARKETDATA_SCHEMA
            
            config = Config()
            engine = create_engine(config.database.marketdata_url)
            
            query = f"""
                SELECT 
                    symbol,
                    COUNT(*) as rows,
                    MIN(date) as start_date,
                    MAX(date) as end_date,
                    MAX(updated_at) as last_updated
                FROM {MARKETDATA_SCHEMA}.ibkr_price_data
                GROUP BY symbol
                ORDER BY symbol
            """
            
            df = pd.read_sql(text(query), engine)
            return df
            
        except Exception as e:
            print(f"Database error: {e}")
            return None


def main():
    """CLI entry point for data harvesting."""
    parser = argparse.ArgumentParser(description="Harvest IBKR historical data")
    parser.add_argument("--host", default="127.0.0.1", help="TWS/Gateway host")
    parser.add_argument("--port", type=int, default=7496, help="TWS port (7496=live, 7497=paper)")
    parser.add_argument("--years", type=int, default=10, help="Years of history to fetch")
    parser.add_argument("--bar-size", default="1 day", help="Bar size (1 day, 1 hour, etc)")
    parser.add_argument("--symbols", nargs="+", help="Specific symbols to fetch")
    parser.add_argument("--list-instruments", action="store_true", help="List available instruments")
    parser.add_argument("--stats", action="store_true", help="Show local CSV data statistics")
    parser.add_argument("--db-stats", action="store_true", help="Show database statistics")
    parser.add_argument("--no-db", action="store_true", help="Skip database save (CSV only)")
    parser.add_argument("--update", action="store_true", help="Incremental update (last 30 days)")
    parser.add_argument("--persist-csv", action="store_true", help="Persist CSV data to database")
    parser.add_argument("--intraday", action="store_true", help="Harvest 5-min intraday data")
    parser.add_argument("--intraday-days", type=int, default=5, help="Days of intraday data to fetch")
    
    args = parser.parse_args()
    
    if args.list_instruments:
        print("\nAvailable Instruments:")
        print("-" * 60)
        for symbol, config in sorted(INSTRUMENTS.items()):
            print(f"  {symbol:6s} - {config.description} ({config.sec_type})")
        return
    
    harvester = IBKRDataHarvester(host=args.host, port=args.port)
    
    if args.stats:
        stats = harvester.get_data_stats()
        if len(stats) > 0:
            print("\nLocal CSV Data Statistics:")
            print(stats.to_string(index=False))
        else:
            print("No local CSV data found")
        return
    
    if args.db_stats:
        stats = harvester.get_db_stats()
        if stats is not None and len(stats) > 0:
            print("\nDatabase Statistics:")
            print(stats.to_string(index=False))
            print(f"\nTotal symbols: {len(stats)}")
            print(f"Total rows: {stats['rows'].sum():,}")
        else:
            print("No database data found or database not available")
        return
    
    if args.persist_csv:
        # Load CSV data and save to database
        combined_file = harvester.data_dir / "all_instruments_1day.csv"
        if combined_file.exists():
            print(f"Loading CSV data from {combined_file}...")
            df = pd.read_csv(combined_file)
            print(f"Persisting {len(df):,} rows to database...")
            rows = harvester.save_to_database(df, "1 day")
            print(f"Done! {rows:,} rows upserted")
        else:
            print(f"CSV file not found: {combined_file}")
        return
    
    # Connect and harvest
    if not harvester.connect():
        return
    
    try:
        if args.intraday:
            # Intraday harvest for rotation signals
            duration = f"{args.intraday_days} D"
            print(f"Intraday mode: fetching {args.intraday_days} days of 5-min bars")
            harvester.harvest_intraday(
                duration=duration,
                bar_size="5 mins",
                save_to_db=not args.no_db,
            )
        elif args.update:
            # Incremental update: last 30 days
            duration = "30 D"
            print("Incremental update mode: fetching last 30 days")
            harvester.harvest_all(
                duration=duration,
                bar_size=args.bar_size,
                symbols=args.symbols,
                save_to_db=not args.no_db,
            )
        else:
            duration = f"{args.years} Y"
            harvester.harvest_all(
                duration=duration,
                bar_size=args.bar_size,
                symbols=args.symbols,
                save_to_db=not args.no_db,
            )
    finally:
        harvester.disconnect()


if __name__ == "__main__":
    main()

