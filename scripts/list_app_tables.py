"""List all tables used by the application."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope, get_session
from sqlalchemy import text, inspect
from macro_mechanics.database.models import Base

config = Config()

print("\n📊 Tables Used by the Application\n")
print("=" * 80)

# 1. Tables in capital_mechanics schema (marketdata schema)
print("\n1️⃣  CAPITAL_MECHANICS SCHEMA (Marketdata Schema - Active)")
print("-" * 80)

with marketdata_session_scope(config.database) as session:
    result = session.execute(text("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'capital_mechanics'
        ORDER BY table_name
    """))
    tables = [row[0] for row in result]
    
    for i, table in enumerate(tables, 1):
        # Get row count
        try:
            count_result = session.execute(text(f"SELECT COUNT(*) FROM capital_mechanics.{table}"))
            count = count_result.scalar()
            print(f"  {i:2d}. {table:40s} ({count:,} rows)")
        except Exception as e:
            print(f"  {i:2d}. {table:40s} (error: {str(e)[:30]})")

# 2. SQLAlchemy models (check which ones have schema set)
print("\n2️⃣  SQLALCHEMY MODELS WITH SCHEMA")
print("-" * 80)

schema_models = []
no_schema_models = []

for table_name, table in Base.metadata.tables.items():
    schema = getattr(table, 'schema', None)
    if schema:
        schema_models.append((table_name, schema))
    else:
        no_schema_models.append((table_name, None))

print("\n  Models with capital_mechanics schema:")
for table_name, schema in schema_models:
    print(f"    - {table_name} (schema: {schema})")

print("\n  Models without schema (default/public schema):")
for table_name, _ in no_schema_models:
    print(f"    - {table_name}")

# 3. Check other schemas
print("\n3️⃣  OTHER SCHEMAS IN DATABASE")
print("-" * 80)

with marketdata_session_scope(config.database) as session:
    result = session.execute(text("""
        SELECT schema_name, 
               (SELECT COUNT(*) 
                FROM information_schema.tables 
                WHERE table_schema = s.schema_name) as table_count
        FROM information_schema.schemata s
        WHERE schema_name NOT IN ('information_schema', 'pg_catalog', 'pg_toast', 'pg_temp_1', 'pg_toast_temp_1')
        ORDER BY schema_name
    """))
    
    for row in result:
        schema_name, table_count = row
        print(f"  📁 {schema_name:30s} ({table_count} tables)")

# 4. Summary
print("\n" + "=" * 80)
print("📋 SUMMARY")
print("=" * 80)
print(f"  ✅ Active Schema: capital_mechanics ({len(tables)} tables)")
print(f"  ✅ SQLAlchemy Models with schema: {len(schema_models)}")
print(f"  ✅ SQLAlchemy Models without schema: {len(no_schema_models)}")
print("\n")

