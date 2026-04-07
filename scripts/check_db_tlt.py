"""Check TLT data in database."""
import sys
sys.path.insert(0, 'src')

from macro_mechanics.config import Config
from macro_mechanics.database.session import get_marketdata_engine
from macro_mechanics.database.models import MARKETDATA_SCHEMA
from sqlalchemy import text
import pandas as pd

engine = get_marketdata_engine(Config().database)
result = pd.read_sql(
    text(f"SELECT COUNT(*) as count, MIN(date) as first, MAX(date) as last FROM {MARKETDATA_SCHEMA}.eodhd_price_data WHERE symbol = 'TLT' AND bar_size = '1 min'"),
    engine
)
print(result.to_string())

