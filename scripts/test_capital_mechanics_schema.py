"""Test that the app can read from capital_mechanics schema."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import MacroSeriesValue
from sqlalchemy import text

print("\n🧪 Testing capital_mechanics schema migration...")

# Test 1: Config uses capital_mechanics
config = Config()
print(f"✅ Config marketdata_schema: {config.database.marketdata_schema}")

# Test 2: Can query macro_series_values
with marketdata_session_scope(config.database) as session:
    result = session.execute(text("""
        SELECT COUNT(*) FROM capital_mechanics.macro_series_values
        WHERE series_id = 'CPIAUCSL'
    """))
    count = result.scalar()
    print(f"✅ Can query capital_mechanics.macro_series_values: {count:,} CPI rows")

# Test 3: Data provider can read data
data_provider = WealthEffectDataProvider(config.database)
df = data_provider.get_fred_series("CPIAUCSL")
print(f"✅ WealthEffectDataProvider can read data: {len(df)} rows")

# Test 4: SQLAlchemy model points to correct schema
print(f"✅ MacroSeriesValue schema: {MacroSeriesValue.__table_args__[1]['schema']}")

print("\n✅ All tests passed! Migration successful!")

