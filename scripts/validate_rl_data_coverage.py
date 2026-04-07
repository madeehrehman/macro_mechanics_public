"""
Comprehensive Data Coverage Validation for RL Agent

Checks that all required data series exist and have sufficient coverage
for the Monster Growth-enhanced RL agent.
"""

import sys
sys.path.insert(0, 'src')

import pandas as pd
import numpy as np
from datetime import date, datetime, timezone
from pathlib import Path
from collections import defaultdict

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from sqlalchemy import func, and_

config = Config()

print("=" * 70)
print("RL AGENT DATA COVERAGE VALIDATION")
print("=" * 70)

# Define all required series by category
REQUIRED_SERIES = {
    "Core Market Data": {
        "move_index": "MOVE Index (from market data)",
        "vix": "VIX Index (from market data)",
        "spy_return": "SPY returns (from market data)",
        "tlt_return": "TLT returns (from market data)",
    },
    "FRED Series": {
        "DGS10": "10-Year Treasury Yield",
        "DGS2": "2-Year Treasury Yield",
        "FEDFUNDS": "Fed Funds Rate",
        "CPIAUCSL": "CPI Headline",
        "GDPC1": "Real GDP (for Monster Growth)",
        "FYFSD": "Federal Surplus/Deficit (for Fiscal Impulse)",
    },
    "CBOE Indices": {
        "VIX_INDEX": "VIX",
        "VIX3M_INDEX": "VIX3M (VXV)",
        "SKU_INDEX": "Skew Index",
    },
    "Strategic Features": {
        "CAPE": "Shiller CAPE Ratio (from historical_pe)",
        "Net Liquidity": "Fed BS - TGA - RRP (from EconomicPlumbingDataProvider)",
    },
    "Monster Growth Features": {
        "TDSP": "Household Debt Service Ratio (may use proxy)",
        "Corporate Interest Coverage": "May use proxy",
        "Real Yield": "Calculated: Nominal Yield - CPI",
        "Fiscal Impulse": "Calculated: Change in FYFSD",
    }
}

# Training date range (approximate)
TRAIN_START = date(2016, 1, 1)
TRAIN_END = date(2024, 12, 31)

print(f"\nTraining date range: {TRAIN_START} to {TRAIN_END}")
print("\n" + "=" * 70)
print("1. CHECKING FRED SERIES AVAILABILITY")
print("=" * 70)

with marketdata_session_scope(config.database) as session:
    # Get all FRED series
    fred_series = session.query(
        MacroSeriesValue.series_id,
        func.count(MacroSeriesValue.id).label('count'),
        func.min(MacroSeriesValue.timestamp).label('min_date'),
        func.max(MacroSeriesValue.timestamp).label('max_date')
    ).filter(
        MacroSeriesValue.source == 'fred'
    ).group_by(MacroSeriesValue.series_id).all()
    
    # Count nulls separately (simpler approach)
    fred_null_counts = {}
    for series_id in [s.series_id for s in fred_series]:
        null_count = session.query(func.count(MacroSeriesValue.id)).filter(
            and_(
                MacroSeriesValue.source == 'fred',
                MacroSeriesValue.series_id == series_id,
                MacroSeriesValue.value.is_(None)
            )
        ).scalar() or 0
        fred_null_counts[series_id] = null_count
    
    fred_dict = {s.series_id: s for s in fred_series}
    
    missing_fred = []
    low_coverage_fred = []
    
    for series_id, description in REQUIRED_SERIES["FRED Series"].items():
        if series_id in fred_dict:
            s = fred_dict[series_id]
            coverage_start = s.min_date.date() if s.min_date else None
            coverage_end = s.max_date.date() if s.max_date else None
            
            # Check if coverage overlaps with training range
            has_coverage = (
                coverage_start and coverage_end and
                coverage_start <= TRAIN_END and coverage_end >= TRAIN_START
            )
            
            null_count = fred_null_counts.get(series_id, 0)
            null_pct = (null_count / s.count * 100) if s.count > 0 else 100
            
            if not has_coverage:
                print(f"  [WARNING] {series_id}: {s.count:,} values, but date range ({coverage_start} to {coverage_end}) doesn't cover training period")
                low_coverage_fred.append(series_id)
            elif null_pct > 10:
                print(f"  [WARNING] {series_id}: {s.count:,} values, but {null_pct:.1f}% are null")
                low_coverage_fred.append(series_id)
            else:
                print(f"  [OK] {series_id}: {s.count:,} values, {coverage_start} to {coverage_end}, {null_pct:.1f}% null")
        else:
            print(f"  [MISSING] {series_id}: {description}")
            missing_fred.append(series_id)

print("\n" + "=" * 70)
print("2. CHECKING CBOE INDICES AVAILABILITY")
print("=" * 70)

with marketdata_session_scope(config.database) as session:
    cboe_series = session.query(
        MacroSeriesValue.series_id,
        func.count(MacroSeriesValue.id).label('count'),
        func.min(MacroSeriesValue.timestamp).label('min_date'),
        func.max(MacroSeriesValue.timestamp).label('max_date')
    ).filter(
        MacroSeriesValue.source == 'cboe'
    ).group_by(MacroSeriesValue.series_id).all()
    
    cboe_dict = {s.series_id: s for s in cboe_series}
    
    missing_cboe = []
    low_coverage_cboe = []
    
    for series_id, description in REQUIRED_SERIES["CBOE Indices"].items():
        if series_id in cboe_dict:
            s = cboe_dict[series_id]
            coverage_start = s.min_date.date() if s.min_date else None
            coverage_end = s.max_date.date() if s.max_date else None
            
            has_coverage = (
                coverage_start and coverage_end and
                coverage_start <= TRAIN_END and coverage_end >= TRAIN_START
            )
            
            if not has_coverage:
                print(f"  [WARNING] {series_id}: {s.count:,} values, but date range ({coverage_start} to {coverage_end}) doesn't cover training period")
                low_coverage_cboe.append(series_id)
            else:
                print(f"  [OK] {series_id}: {s.count:,} values, {coverage_start} to {coverage_end}")
        else:
            print(f"  [MISSING] {series_id}: {description}")
            missing_cboe.append(series_id)

print("\n" + "=" * 70)
print("3. TESTING FEATURE PIPELINE")
print("=" * 70)

try:
    pipeline = RegimeFeaturePipeline(
        database_settings=config.database,
        include_fed_sentiment=True,
        include_strategic_features=True,
    )
    
    print("  Building feature matrix for sample period...")
    # Test with a small date range first
    test_start = date(2020, 1, 1)
    test_end = date(2020, 12, 31)
    
    df = pipeline.build_feature_matrix(
        start_date=test_start,
        end_date=test_end,
        include_labels=False,
    )
    
    if df.empty:
        print("  [ERROR] Feature pipeline returned empty DataFrame!")
    else:
        print(f"  [OK] Feature pipeline built {len(df)} rows")
        
        # Check for required columns
        required_cols = [
            # Core
            'move_percentile', 'vix_percentile', 'fed_funds', 'curve_10y2y',
            'cpi_yoy', 'spy_tlt_corr',
            # Strategic
            'cape_ratio', 'fed_model_spread',
            'net_liquidity', 'net_liquidity_4w_roc',
            'vxv_vix_ratio', 'skew_index',
            # Monster Growth
            'household_debt_service_ratio', 'corporate_interest_coverage',
            'real_gdp_momentum', 'real_yield_10y', 'fiscal_impulse',
        ]
        
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            print(f"  [WARNING] Missing columns: {missing_cols}")
        else:
            print(f"  [OK] All required columns present")
        
        # Check null coverage
        print("\n  Column null coverage:")
        for col in required_cols:
            if col in df.columns:
                null_pct = (df[col].isna().sum() / len(df)) * 100
                if null_pct > 50:
                    print(f"    [WARNING] {col}: {null_pct:.1f}% null")
                elif null_pct > 10:
                    print(f"    [CAUTION] {col}: {null_pct:.1f}% null")
                else:
                    print(f"    [OK] {col}: {null_pct:.1f}% null")
        
except Exception as e:
    print(f"  [ERROR] Feature pipeline test failed: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 70)
print("4. SUMMARY")
print("=" * 70)

issues = []

if missing_fred:
    issues.append(f"Missing FRED series: {', '.join(missing_fred)}")
if low_coverage_fred:
    issues.append(f"Low coverage FRED series: {', '.join(low_coverage_fred)}")
if missing_cboe:
    issues.append(f"Missing CBOE indices: {', '.join(missing_cboe)}")
if low_coverage_cboe:
    issues.append(f"Low coverage CBOE indices: {', '.join(low_coverage_cboe)}")

if issues:
    print("\n[ISSUES FOUND]:")
    for issue in issues:
        print(f"  - {issue}")
    print("\n[RECOMMENDATION]:")
    print("  Some data series may be missing or have low coverage.")
    print("  The feature pipeline uses defaults for missing data, but")
    print("  this may impact model performance. Consider:")
    print("  1. Fetching missing FRED series")
    print("  2. Verifying date alignment for CBOE indices")
    print("  3. Checking if proxies are acceptable for Monster Growth features")
else:
    print("\n[OK] All required data series appear to be available!")
    print("  The model should have sufficient data coverage for training.")

print("\n" + "=" * 70)

