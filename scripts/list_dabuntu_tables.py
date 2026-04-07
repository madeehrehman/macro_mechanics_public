"""List all tables in the dabuntu schema."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()
schema = config.database.marketdata_schema

with marketdata_session_scope(config.database) as session:
    result = session.execute(
        text(f"SELECT table_name FROM information_schema.tables WHERE table_schema = '{schema}' ORDER BY table_name")
    )
    tables = [row[0] for row in result]
    
    print(f"\n📊 Tables in '{schema}' schema ({len(tables)} total):\n")
    for i, table in enumerate(tables, 1):
        print(f"  {i:2d}. {table}")

