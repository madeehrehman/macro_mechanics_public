"""
Analyze and optimize EODHD table for performance.

For 2.6M+ rows per ticker, we'll optimize with:
1. Composite indexes for common query patterns
2. Partial indexes for specific bar_sizes
3. Table statistics updates
4. Consider partitioning if needed (future)
"""

import sys
sys.path.insert(0, 'src')

from macro_mechanics.config import Config
from macro_mechanics.database.session import get_marketdata_engine
from macro_mechanics.database.models import MARKETDATA_SCHEMA
from sqlalchemy import text
import pandas as pd

def analyze_current_indexes():
    """Analyze current indexes on eodhd_price_data table."""
    config = Config()
    engine = get_marketdata_engine(config.database)
    
    print("="*70)
    print("CURRENT INDEX ANALYSIS")
    print("="*70)
    print()
    
    # Get current indexes
    query = f"""
        SELECT 
            indexname,
            indexdef
        FROM pg_indexes
        WHERE schemaname = '{MARKETDATA_SCHEMA}'
        AND tablename = 'eodhd_price_data'
        ORDER BY indexname
    """
    
    indexes = pd.read_sql(text(query), engine)
    print("Current Indexes:")
    print(indexes.to_string(index=False))
    print()
    
    # Get table stats
    query = f"""
        SELECT 
            schemaname,
            relname as tablename,
            pg_size_pretty(pg_total_relation_size(schemaname||'.'||relname)) as total_size,
            pg_size_pretty(pg_relation_size(schemaname||'.'||relname)) as table_size,
            pg_size_pretty(pg_indexes_size(schemaname||'.'||relname)) as indexes_size,
            n_live_tup as row_count
        FROM pg_stat_user_tables
        WHERE schemaname = '{MARKETDATA_SCHEMA}'
        AND relname = 'eodhd_price_data'
    """
    
    stats = pd.read_sql(text(query), engine)
    print("Table Statistics:")
    print(stats.to_string(index=False))
    print()
    
    # Get symbol distribution
    query = f"""
        SELECT 
            symbol,
            bar_size,
            COUNT(*) as row_count,
            MIN(date) as first_date,
            MAX(date) as last_date
        FROM {MARKETDATA_SCHEMA}.eodhd_price_data
        GROUP BY symbol, bar_size
        ORDER BY row_count DESC
    """
    
    distribution = pd.read_sql(text(query), engine)
    print("Data Distribution by Symbol/Bar Size:")
    print(distribution.to_string(index=False))
    print()
    
    return engine

def create_optimized_indexes(engine):
    """Create optimized indexes for common query patterns."""
    print("="*70)
    print("CREATING OPTIMIZED INDEXES")
    print("="*70)
    print()
    
    indexes_to_create = [
        # 1. Composite index for symbol + date range queries (most common)
        # This is already covered by idx_eodhd_symbol_date_bar_size, but let's add a symbol+date only for faster lookups
        {
            'name': 'idx_eodhd_symbol_date_covering',
            'sql': f"""
                CREATE INDEX IF NOT EXISTS idx_eodhd_symbol_date_covering
                ON {MARKETDATA_SCHEMA}.eodhd_price_data (symbol, date)
                INCLUDE (open, high, low, close, adjusted_close, volume, bar_size)
            """,
            'description': 'Covering index for symbol+date queries (includes all columns)'
        },
        
        # 2. Partial index for 1-minute bars (most common for intraday)
        {
            'name': 'idx_eodhd_1min_symbol_date',
            'sql': f"""
                CREATE INDEX IF NOT EXISTS idx_eodhd_1min_symbol_date
                ON {MARKETDATA_SCHEMA}.eodhd_price_data (symbol, date)
                WHERE bar_size = '1 min'
            """,
            'description': 'Partial index for 1-minute bars (smaller, faster)'
        },
        
        # 3. Index for date-only queries (cross-symbol analysis)
        {
            'name': 'idx_eodhd_date_symbol',
            'sql': f"""
                CREATE INDEX IF NOT EXISTS idx_eodhd_date_symbol
                ON {MARKETDATA_SCHEMA}.eodhd_price_data (date, symbol)
            """,
            'description': 'Index for date-first queries (cross-symbol analysis)'
        },
        
        # 4. Index for aggregation queries (daily aggregation from 1-min)
        {
            'name': 'idx_eodhd_symbol_date_date_trunc',
            'sql': f"""
                CREATE INDEX IF NOT EXISTS idx_eodhd_symbol_date_date_trunc
                ON {MARKETDATA_SCHEMA}.eodhd_price_data (symbol, date_trunc('day', date))
                WHERE bar_size = '1 min'
            """,
            'description': 'Index for daily aggregation from 1-minute bars'
        },
    ]
    
    with engine.connect() as conn:
        for idx in indexes_to_create:
            print(f"Creating: {idx['name']}")
            print(f"  Purpose: {idx['description']}")
            try:
                conn.execute(text(idx['sql']))
                conn.commit()
                print(f"  [OK] Created successfully")
            except Exception as e:
                print(f"  [WARNING] {e}")
            print()
    
    print("Index creation complete!")
    print()

def update_table_statistics(engine):
    """Update table statistics for query planner."""
    print("="*70)
    print("UPDATING TABLE STATISTICS")
    print("="*70)
    print()
    
    with engine.connect() as conn:
        print("Running ANALYZE on eodhd_price_data...")
        conn.execute(text(f"ANALYZE {MARKETDATA_SCHEMA}.eodhd_price_data"))
        conn.commit()
        print("[OK] Statistics updated")
        print()

def test_query_performance(engine):
    """Test query performance with different patterns."""
    print("="*70)
    print("QUERY PERFORMANCE TEST")
    print("="*70)
    print()
    
    test_queries = [
        {
            'name': 'Single symbol, date range (most common)',
            'sql': f"""
                SELECT * FROM {MARKETDATA_SCHEMA}.eodhd_price_data
                WHERE symbol = 'TLT' AND bar_size = '1 min'
                AND date >= '2020-01-01' AND date < '2021-01-01'
                ORDER BY date
                LIMIT 1000
            """
        },
        {
            'name': 'Daily aggregation from 1-min bars',
            'sql': f"""
                SELECT 
                    symbol,
                    date_trunc('day', date) as day,
                    MIN(low) as daily_low,
                    MAX(high) as daily_high,
                    (array_agg(close ORDER BY date DESC))[1] as daily_close,
                    SUM(volume) as daily_volume
                FROM {MARKETDATA_SCHEMA}.eodhd_price_data
                WHERE symbol = 'TLT' AND bar_size = '1 min'
                AND date >= '2020-01-01' AND date < '2020-01-10'
                GROUP BY symbol, date_trunc('day', date)
                ORDER BY day
            """
        },
    ]
    
    with engine.connect() as conn:
        for test in test_queries:
            print(f"Test: {test['name']}")
            try:
                # Use EXPLAIN ANALYZE to get execution plan
                explain_sql = f"EXPLAIN ANALYZE {test['sql']}"
                result = conn.execute(text(explain_sql))
                plan = '\n'.join([row[0] for row in result])
                print(plan)
                print()
            except Exception as e:
                print(f"Error: {e}")
                print()

def main():
    """Main optimization routine."""
    print("="*70)
    print("EODHD TABLE OPTIMIZATION")
    print("="*70)
    print()
    print("Strategy: Single table with optimized indexes")
    print("  - Composite indexes for common query patterns")
    print("  - Partial indexes for specific bar_sizes")
    print("  - Covering indexes to avoid table lookups")
    print("  - Updated statistics for query planner")
    print()
    
    engine = analyze_current_indexes()
    
    print("Creating optimized indexes automatically...")
    create_optimized_indexes(engine)
    update_table_statistics(engine)
    test_query_performance(engine)
    
    print("="*70)
    print("OPTIMIZATION COMPLETE")
    print("="*70)
    print()
    print("Recommendation: Keep single table with optimized indexes.")
    print("  - PostgreSQL handles large tables efficiently with proper indexes")
    print("  - Single table simplifies cross-symbol queries")
    print("  - Indexes will scale to 10M+ rows per ticker")
    print("  - Consider partitioning only if table exceeds 100M+ total rows")

if __name__ == "__main__":
    main()

