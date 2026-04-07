"""Check the macro_mechanics schema table."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()

with marketdata_session_scope(config.database) as session:
    # Check macro_mechanics schema
    try:
        result = session.execute(text("""
            SELECT COUNT(*) as cnt, 
                   MIN(timestamp) as min_ts, 
                   MAX(timestamp) as max_ts,
                   COUNT(DISTINCT series_id) as unique_series
            FROM macro_mechanics.macro_series_values
        """))
        row = result.first()
        print(f"\n📊 macro_mechanics.macro_series_values:")
        print(f"  Total rows: {row[0]:,}")
        print(f"  Unique series: {row[3]}")
        print(f"  Date range: {row[1]} to {row[2]}")
    except Exception as e:
        print(f"\n❌ Error querying macro_mechanics schema: {e}")
    
    # Compare with dabuntu schema
    try:
        result = session.execute(text("""
            SELECT COUNT(*) as cnt, 
                   MIN(timestamp) as min_ts, 
                   MAX(timestamp) as max_ts,
                   COUNT(DISTINCT series_id) as unique_series
            FROM dabuntu.macro_series_values
        """))
        row = result.first()
        print(f"\n📊 dabuntu.macro_series_values (ACTIVE):")
        print(f"  Total rows: {row[0]:,}")
        print(f"  Unique series: {row[3]}")
        print(f"  Date range: {row[1]} to {row[2]}")
    except Exception as e:
        print(f"\n❌ Error querying dabuntu schema: {e}")

