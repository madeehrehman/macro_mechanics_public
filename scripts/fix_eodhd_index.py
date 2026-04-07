"""
Fix EODHD table unique constraint to include bar_size.
"""

import sys
sys.path.insert(0, 'src')

from macro_mechanics.config import Config
from macro_mechanics.database.session import get_marketdata_engine
from sqlalchemy import text

def fix_index():
    """Fix the unique index to include bar_size."""
    config = Config()
    engine = get_marketdata_engine(config.database)
    
    with engine.connect() as conn:
        # Drop old index if exists
        print("Dropping old unique index...")
        conn.execute(text("DROP INDEX IF EXISTS capital_mechanics.idx_eodhd_symbol_date"))
        conn.commit()
        
        # Create new unique index with bar_size
        print("Creating new unique index (symbol, date, bar_size)...")
        conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_eodhd_symbol_date_bar_size 
            ON capital_mechanics.eodhd_price_data (symbol, date, bar_size)
        """))
        conn.commit()
        
        print("[OK] Index fixed!")

if __name__ == "__main__":
    fix_index()

