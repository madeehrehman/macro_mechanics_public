"""Check what series_ids are stored in the database."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text

config = Config()

with marketdata_session_scope(config.database) as session:
    session.execute(text(f"SET search_path TO {config.database.marketdata_schema}"))
    
    # Check for MOVE, TLT, SPY, VIX series
    result = session.execute(text("""
        SELECT DISTINCT series_id 
        FROM macro_series_values 
        WHERE series_id LIKE '%MOVE%' 
           OR series_id LIKE '%TLT%' 
           OR series_id LIKE '%SPY%' 
           OR series_id LIKE '%VIX%'
        ORDER BY series_id
    """))
    
    print("Series IDs found in database:")
    for row in result.fetchall():
        print(f"  {row[0]}")
    
    # Check latest dates for each
    print("\nLatest dates for key series:")
    for series in ["^MOVE_CLOSE", "TLT_CLOSE", "SPY_CLOSE", "^VIX_CLOSE", "MOVE", "TLT", "SPY", "VIX"]:
        result = session.execute(text("""
            SELECT MAX(timestamp) as latest_date, COUNT(*) as count
            FROM macro_series_values
            WHERE series_id = :series_id
        """), {"series_id": series})
        row = result.fetchone()
        if row and row[0]:
            print(f"  {series}: Latest = {row[0]}, Count = {row[1]}")

