"""Verify the capital_mechanics schema migration."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()

with marketdata_session_scope(config.database) as session:
    # Check table count
    result = session.execute(text("""
        SELECT COUNT(*) FROM information_schema.tables 
        WHERE table_schema = 'capital_mechanics'
    """))
    table_count = result.scalar()
    print(f"\n✅ capital_mechanics schema has {table_count} tables")
    
    # Check macro_series_values
    result = session.execute(text("SELECT COUNT(*) FROM capital_mechanics.macro_series_values"))
    macro_rows = result.scalar()
    print(f"✅ macro_series_values: {macro_rows:,} rows")
    
    # Compare with source
    result = session.execute(text("SELECT COUNT(*) FROM dabuntu.macro_series_values"))
    source_rows = result.scalar()
    print(f"✅ dabuntu.macro_series_values: {source_rows:,} rows")
    
    if macro_rows == source_rows:
        print(f"\n✅ Migration verified: Row counts match!")
    else:
        print(f"\n⚠️ Warning: Row counts don't match!")

