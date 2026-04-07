"""
Check availability of data for Monster Growth regime detection.
"""

import sys
sys.path.insert(0, 'src')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import MacroSeriesValue
from sqlalchemy import func
from macro_mechanics.economic_plumbing.data_provider import EconomicPlumbingDataProvider

config = Config()
data_provider = EconomicPlumbingDataProvider(config.database)

print("=" * 70)
print("MONSTER GROWTH DATA AVAILABILITY CHECK")
print("=" * 70)

# Required series for Monster Growth regime
required_series = {
    # Solvency metrics
    "TDSP": "Household Debt Service Ratio",
    "BOGZ1FL104005005Q": "Corporate Interest Coverage (may need alternative)",
    # GDP & Growth
    "GDPC1": "Real GDP (Quarterly)",
    # Real Yield
    "DFII10": "10-Year TIPS Real Yield",
    # Fiscal Impulse
    "FYFSD": "Federal Surplus/Deficit",
}

print("\n1. SOLVENCY & STRENGTH METRICS:")
print("   Required: Household Debt Service Ratio, Corporate Interest Coverage")

with marketdata_session_scope(config.database) as session:
    series_info = session.query(
        MacroSeriesValue.series_id,
        func.count(MacroSeriesValue.id).label('count'),
        func.min(MacroSeriesValue.timestamp).label('min_date'),
        func.max(MacroSeriesValue.timestamp).label('max_date')
    ).filter(MacroSeriesValue.source == 'fred').group_by(MacroSeriesValue.series_id).all()
    
    found_series = {s.series_id: (s.count, s.min_date, s.max_date) for s in series_info}
    
    for series_id, description in required_series.items():
        if series_id in found_series:
            count, min_date, max_date = found_series[series_id]
            print(f"   [OK] {series_id} ({description}): {count:,} values, {min_date} to {max_date}")
        else:
            print(f"   [MISSING] {series_id} ({description}): NOT FOUND")

print("\n2. REAL GDP MOMENTUM:")
print("   Required: Real GDP (GDPC1) for momentum calculation")
if "GDPC1" in found_series:
    print(f"   [OK] GDPC1 available: {found_series['GDPC1'][0]:,} values")
else:
    print("   [MISSING] GDPC1: NOT FOUND")

print("\n3. REAL YIELD (10Y TIPS):")
print("   Required: DFII10 (10-Year TIPS Real Yield)")
if "DFII10" in found_series:
    print(f"   [OK] DFII10 available: {found_series['DFII10'][0]:,} values")
else:
    print("   [MISSING] DFII10: NOT FOUND")

print("\n4. FISCAL IMPULSE:")
print("   Required: FYFSD (Federal Surplus/Deficit)")
if "FYFSD" in found_series:
    print(f"   [OK] FYFSD available: {found_series['FYFSD'][0]:,} values")
else:
    print("   [MISSING] FYFSD: NOT FOUND")

print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)
print("Checking alternative series for missing data...")

# Check for alternative series
alternatives = {
    "TDSP": ["TDSP", "TDSPBSHNO"],  # Debt Service Ratio
    "Corporate Interest Coverage": ["BOGZ1FL104005005Q", "NCBDBIQ027S"],  # Corporate debt/interest
    "DFII10": ["DFII10", "TP10Y2M"],  # Real yield alternatives
}

for key, alt_list in alternatives.items():
    found_alt = None
    for alt in alt_list:
        if alt in found_series:
            found_alt = alt
            break
    if found_alt:
        print(f"  [OK] Alternative found for {key}: {found_alt}")

print("\n" + "=" * 70)

