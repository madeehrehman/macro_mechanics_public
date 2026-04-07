"""List all schemas in the database and their tables."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()

with marketdata_session_scope(config.database) as session:
    # Get all schemas
    result = session.execute(
        text("""
            SELECT schema_name 
            FROM information_schema.schemata 
            WHERE schema_name NOT IN ('information_schema', 'pg_catalog', 'pg_toast', 'pg_temp_1', 'pg_toast_temp_1')
            ORDER BY schema_name
        """)
    )
    schemas = [row[0] for row in result]
    
    print(f"\n📊 All Schemas in Database:\n")
    for schema in schemas:
        # Get tables in each schema
        result = session.execute(
            text(f"""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = '{schema}' 
                ORDER BY table_name
            """)
        )
        tables = [row[0] for row in result]
        print(f"  📁 Schema: {schema} ({len(tables)} tables)")
        if tables:
            for table in tables:
                print(f"      - {table}")
        print()

