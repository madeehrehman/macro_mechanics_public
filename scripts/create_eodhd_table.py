"""
Create EODHD price data table in database.

Run this script to create the eodhd_price_data table in the capital_mechanics schema.
"""

import sys
sys.path.insert(0, 'src')

from macro_mechanics.config import Config
from macro_mechanics.database.session import get_marketdata_engine
from macro_mechanics.database.models import EODHDPriceData, Base, MARKETDATA_SCHEMA
from sqlalchemy import inspect

def create_table():
    """Create EODHD price data table."""
    config = Config()
    engine = get_marketdata_engine(config.database)
    
    # Check if table exists
    inspector = inspect(engine)
    tables = inspector.get_table_names(schema=MARKETDATA_SCHEMA)
    
    if 'eodhd_price_data' in tables:
        print(f"[INFO] Table {MARKETDATA_SCHEMA}.eodhd_price_data already exists.")
        return
    
    print(f"Creating table {MARKETDATA_SCHEMA}.eodhd_price_data...")
    
    # Create table
    EODHDPriceData.__table__.create(engine, checkfirst=True)
    
    print(f"[OK] Table {MARKETDATA_SCHEMA}.eodhd_price_data created successfully!")

if __name__ == "__main__":
    create_table()

