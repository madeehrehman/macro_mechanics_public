"""Test that data provider can read the new yfinance data."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider

config = Config()
provider = WealthEffectDataProvider(config.database)

print("Testing data provider...")
print("=" * 60)

# Test MOVE
df_move = provider.get_move_index()
if df_move is not None and not df_move.empty:
    print(f"MOVE: Latest = {df_move['Date'].max()}, Rows = {len(df_move)}")
else:
    print("MOVE: No data")

# Test TLT
df_tlt = provider.get_tlt_data()
if df_tlt is not None and not df_tlt.empty:
    print(f"TLT: Latest = {df_tlt['Date'].max()}, Rows = {len(df_tlt)}")
else:
    print("TLT: No data")

# Test SPY
df_spy = provider.get_spy_data()
if df_spy is not None and not df_spy.empty:
    print(f"SPY: Latest = {df_spy['Date'].max()}, Rows = {len(df_spy)}")
else:
    print("SPY: No data")

# Test VIX
df_vix = provider.get_vix_index()
if df_vix is not None and not df_vix.empty:
    print(f"VIX: Latest = {df_vix['Date'].max()}, Rows = {len(df_vix)}")
else:
    print("VIX: No data")

# Test merged data
print("\nTesting merged data (get_move_tlt_merged):")
df_merged = provider.get_move_tlt_merged()
if df_merged is not None and not df_merged.empty:
    print(f"Merged: Latest = {df_merged['Date'].max()}, Rows = {len(df_merged)}")
    print("\nLast 5 dates:")
    last_5 = df_merged.sort_values("Date", ascending=False).head(5)
    for _, row in last_5.iterrows():
        move = row.get("move_index", "N/A")
        tlt = row.get("tlt_close", "N/A")
        spy = row.get("spy_close", "N/A")
        print(f"  {row['Date']}: MOVE={move}, TLT={tlt}, SPY={spy}")
else:
    print("Merged: No data")

