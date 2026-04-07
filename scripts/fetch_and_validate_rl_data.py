"""
Fetch Missing FRED Data and Validate All RL Agent Data Series

This script:
1. Fetches FYFSD (Federal Surplus/Deficit) from FRED
2. Validates all required data series for the RL agent
3. Checks completeness, date coverage, null values, and data integrity
"""

import sys
sys.path.insert(0, 'src')

import pandas as pd
import numpy as np
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional

from macro_mechanics.config import Config
from macro_mechanics.context.fred_service import FREDIngestionService
from macro_mechanics.context.models import FREDSeriesConfig
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import MacroSeriesValue
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from sqlalchemy import func, and_

config = Config()

# Training date range
TRAIN_START = date(2016, 1, 1)
TRAIN_END = date(2024, 12, 31)

# All required series for RL agent
REQUIRED_SERIES = {
    "Core FRED Series": {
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
    "Market Data": {
        "MOVE": "MOVE Index",
        "SPY": "SPY Returns",
        "TLT": "TLT Returns",
    },
    "Strategic Features": {
        "CAPE": "Shiller CAPE Ratio",
        "Net Liquidity": "Fed BS - TGA - RRP",
    },
    "Monster Growth Features": {
        "TDSP": "Household Debt Service Ratio (optional, uses default)",
        "Corporate Interest Coverage": "Optional, uses default",
    }
}

print("=" * 70)
print("RL AGENT DATA FETCH & VALIDATION")
print("=" * 70)

# ============================================================================
# STEP 1: Fetch Missing FRED Series (FYFSD)
# ============================================================================

print("\n" + "=" * 70)
print("STEP 1: Fetching Missing FRED Series")
print("=" * 70)

# Check if FYFSD exists
with marketdata_session_scope(config.database) as session:
    fyfsd_count = session.query(func.count(MacroSeriesValue.id)).filter(
        and_(
            MacroSeriesValue.series_id == 'FYFSD',
            MacroSeriesValue.source == 'fred'
        )
    ).scalar() or 0

if fyfsd_count == 0:
    print("\n[FETCHING] FYFSD (Federal Surplus/Deficit) from FRED...")
    try:
        # Create FRED series config for FYFSD
        # Note: FYFSD is an annual series (fiscal year), not monthly
        # FRED API units must be one of: cap, cca, cch, ch1, chg, lin, log, pc1, pca, pch
        # "lin" = linear (no transformation), which is appropriate for deficit data
        fyfsd_config = FREDSeriesConfig(
            series_id="FYFSD",
            name="Federal Surplus or Deficit [-]",
            frequency=None,  # Use native frequency (annual)
            units="lin",  # Linear units (no transformation)
        )
        
        # Use FREDClient directly to fetch
        from macro_mechanics.context.fred_client import FREDClient
        fred_client = FREDClient(config.fred)
        
        # Fetch from 2016 to now
        start_dt = datetime.combine(TRAIN_START, datetime.min.time()).replace(tzinfo=timezone.utc)
        end_dt = datetime.combine(TRAIN_END, datetime.max.time()).replace(tzinfo=timezone.utc)
        
        # Fetch observations
        payloads = fred_client.fetch_observations(fyfsd_config, start_dt, end_dt)
        
        # Persist to database
        from macro_mechanics.context.storage import ContextStorage
        storage = ContextStorage(config.database)
        inserted = storage.persist_macro_series(payloads)
        
        print(f"  [OK] Fetched and stored {inserted} FYFSD observations")
        fred_client.close()
        
    except Exception as e:
        print(f"  [ERROR] Failed to fetch FYFSD: {e}")
        import traceback
        traceback.print_exc()
else:
    print(f"\n[SKIP] FYFSD already exists in database ({fyfsd_count} observations)")

# ============================================================================
# STEP 2: Validate All Required Series
# ============================================================================

print("\n" + "=" * 70)
print("STEP 2: Validating All Required Series")
print("=" * 70)

validation_results = {
    "available": [],
    "missing": [],
    "low_coverage": [],
    "high_null": [],
}

with marketdata_session_scope(config.database) as session:
    # Check FRED series
    print("\n2.1 FRED Series:")
    for series_id, description in REQUIRED_SERIES["Core FRED Series"].items():
        result = session.query(
            func.count(MacroSeriesValue.id).label('count'),
            func.min(MacroSeriesValue.timestamp).label('min_date'),
            func.max(MacroSeriesValue.timestamp).label('max_date')
        ).filter(
            and_(
                MacroSeriesValue.series_id == series_id,
                MacroSeriesValue.source == 'fred'
            )
        ).first()
        
        if result and result.count > 0:
            coverage_start = result.min_date.date() if result.min_date else None
            coverage_end = result.max_date.date() if result.max_date else None
            
            # Check date coverage
            has_coverage = (
                coverage_start and coverage_end and
                coverage_start <= TRAIN_END and coverage_end >= TRAIN_START
            )
            
            # Check null percentage
            null_count = session.query(func.count(MacroSeriesValue.id)).filter(
                and_(
                    MacroSeriesValue.series_id == series_id,
                    MacroSeriesValue.source == 'fred',
                    MacroSeriesValue.value.is_(None)
                )
            ).scalar() or 0
            null_pct = (null_count / result.count * 100) if result.count > 0 else 100
            
            if not has_coverage:
                print(f"  [LOW COVERAGE] {series_id}: {result.count:,} values, but date range ({coverage_start} to {coverage_end}) doesn't fully cover training period")
                validation_results["low_coverage"].append((series_id, "Date coverage issue"))
            elif null_pct > 10:
                print(f"  [HIGH NULL] {series_id}: {result.count:,} values, but {null_pct:.1f}% are null")
                validation_results["high_null"].append((series_id, f"{null_pct:.1f}% null"))
            else:
                print(f"  [OK] {series_id}: {result.count:,} values, {coverage_start} to {coverage_end}, {null_pct:.1f}% null")
                validation_results["available"].append(series_id)
        else:
            print(f"  [MISSING] {series_id}: {description}")
            validation_results["missing"].append(series_id)
    
    # Check CBOE indices
    print("\n2.2 CBOE Indices:")
    for series_id, description in REQUIRED_SERIES["CBOE Indices"].items():
        result = session.query(
            func.count(MacroSeriesValue.id).label('count'),
            func.min(MacroSeriesValue.timestamp).label('min_date'),
            func.max(MacroSeriesValue.timestamp).label('max_date')
        ).filter(
            and_(
                MacroSeriesValue.series_id == series_id,
                MacroSeriesValue.source == 'cboe'
            )
        ).first()
        
        if result and result.count > 0:
            coverage_start = result.min_date.date() if result.min_date else None
            coverage_end = result.max_date.date() if result.max_date else None
            
            # CBOE indices only available from 2022-11-27, so partial coverage is expected
            print(f"  [OK] {series_id}: {result.count:,} values, {coverage_start} to {coverage_end}")
            validation_results["available"].append(series_id)
        else:
            print(f"  [MISSING] {series_id}: {description}")
            validation_results["missing"].append(series_id)

# ============================================================================
# STEP 3: Test Feature Pipeline
# ============================================================================

print("\n" + "=" * 70)
print("STEP 3: Testing Feature Pipeline")
print("=" * 70)

try:
    pipeline = RegimeFeaturePipeline(
        database_settings=config.database,
        include_fed_sentiment=True,
        include_strategic_features=True,
    )
    
    # Test with multiple date ranges
    test_periods = [
        (date(2020, 1, 1), date(2020, 12, 31), "2020 (pre-CBOE)"),
        (date(2023, 1, 1), date(2023, 12, 31), "2023 (post-CBOE)"),
    ]
    
    for test_start, test_end, period_name in test_periods:
        print(f"\n3.{test_periods.index((test_start, test_end, period_name)) + 1} Testing {period_name}...")
        
        df = pipeline.build_feature_matrix(
            start_date=test_start,
            end_date=test_end,
            include_labels=False,
        )
        
        if df.empty:
            print(f"  [ERROR] Feature pipeline returned empty DataFrame for {period_name}!")
            continue
        
        print(f"  [OK] Built {len(df)} rows")
        
        # Check required columns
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
        print(f"  Null coverage analysis:")
        critical_cols = ['move_percentile', 'vix_percentile', 'fed_funds', 'cpi_yoy', 'cape_ratio', 'net_liquidity']
        for col in critical_cols:
            if col in df.columns:
                null_pct = (df[col].isna().sum() / len(df)) * 100
                if null_pct > 50:
                    print(f"    [CRITICAL] {col}: {null_pct:.1f}% null")
                elif null_pct > 10:
                    print(f"    [WARNING] {col}: {null_pct:.1f}% null")
                else:
                    print(f"    [OK] {col}: {null_pct:.1f}% null")
        
        # Check Monster Growth features specifically
        print(f"  Monster Growth features:")
        mg_cols = ['real_gdp_momentum', 'fiscal_impulse', 'household_debt_service_ratio']
        for col in mg_cols:
            if col in df.columns:
                null_pct = (df[col].isna().sum() / len(df)) * 100
                non_zero = (df[col] != 0.0).sum() if col in df.columns else 0
                non_zero_pct = (non_zero / len(df)) * 100 if len(df) > 0 else 0
                
                if null_pct > 50:
                    print(f"    [CRITICAL] {col}: {null_pct:.1f}% null")
                elif non_zero_pct < 10 and col in ['fiscal_impulse', 'real_gdp_momentum']:
                    print(f"    [WARNING] {col}: {non_zero_pct:.1f}% non-zero (may be using defaults)")
                else:
                    print(f"    [OK] {col}: {null_pct:.1f}% null, {non_zero_pct:.1f}% non-zero")

except Exception as e:
    print(f"  [ERROR] Feature pipeline test failed: {e}")
    import traceback
    traceback.print_exc()

# ============================================================================
# STEP 4: Data Integrity Checks
# ============================================================================

print("\n" + "=" * 70)
print("STEP 4: Data Integrity Checks")
print("=" * 70)

with marketdata_session_scope(config.database) as session:
    # Check for duplicate timestamps
    print("\n4.1 Checking for duplicate timestamps...")
    duplicates = session.query(
        MacroSeriesValue.series_id,
        MacroSeriesValue.timestamp,
        func.count(MacroSeriesValue.id).label('count')
    ).filter(
        MacroSeriesValue.timestamp >= datetime.combine(TRAIN_START, datetime.min.time()).replace(tzinfo=timezone.utc),
        MacroSeriesValue.timestamp <= datetime.combine(TRAIN_END, datetime.max.time()).replace(tzinfo=timezone.utc)
    ).group_by(
        MacroSeriesValue.series_id,
        MacroSeriesValue.timestamp
    ).having(
        func.count(MacroSeriesValue.id) > 1
    ).all()
    
    if duplicates:
        print(f"  [WARNING] Found {len(duplicates)} series with duplicate timestamps")
        for dup in duplicates[:5]:  # Show first 5
            print(f"    - {dup.series_id} at {dup.timestamp}: {dup.count} duplicates")
    else:
        print("  [OK] No duplicate timestamps found")
    
    # Check for extreme outliers
    print("\n4.2 Checking for extreme outliers...")
    critical_series = ['DGS10', 'FEDFUNDS', 'CPIAUCSL']
    for series_id in critical_series:
        result = session.query(
            func.min(MacroSeriesValue.value).label('min_val'),
            func.max(MacroSeriesValue.value).label('max_val'),
            func.avg(MacroSeriesValue.value).label('avg_val'),
            func.stddev(MacroSeriesValue.value).label('std_val')
        ).filter(
            and_(
                MacroSeriesValue.series_id == series_id,
                MacroSeriesValue.source == 'fred',
                MacroSeriesValue.timestamp >= datetime.combine(TRAIN_START, datetime.min.time()).replace(tzinfo=timezone.utc),
                MacroSeriesValue.value.isnot(None)
            )
        ).first()
        
        if result and result.std_val:
            # Check for values > 5 standard deviations from mean
            outliers = session.query(func.count(MacroSeriesValue.id)).filter(
                and_(
                    MacroSeriesValue.series_id == series_id,
                    MacroSeriesValue.source == 'fred',
                    MacroSeriesValue.timestamp >= datetime.combine(TRAIN_START, datetime.min.time()).replace(tzinfo=timezone.utc),
                    (
                        (MacroSeriesValue.value > result.avg_val + 5 * result.std_val) |
                        (MacroSeriesValue.value < result.avg_val - 5 * result.std_val)
                    )
                )
            ).scalar() or 0
            
            if outliers > 0:
                print(f"  [WARNING] {series_id}: {outliers} extreme outliers (>5 std dev)")
            else:
                print(f"  [OK] {series_id}: No extreme outliers (range: {result.min_val:.2f} to {result.max_val:.2f})")

# ============================================================================
# SUMMARY
# ============================================================================

print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)

print(f"\nAvailable series: {len(validation_results['available'])}")
print(f"Missing series: {len(validation_results['missing'])}")
print(f"Low coverage series: {len(validation_results['low_coverage'])}")
print(f"High null series: {len(validation_results['high_null'])}")

if validation_results['missing']:
    print(f"\n[ACTION REQUIRED] Missing series:")
    for series_id in validation_results['missing']:
        print(f"  - {series_id}")

if validation_results['low_coverage']:
    print(f"\n[WARNING] Low coverage series:")
    for series_id, reason in validation_results['low_coverage']:
        print(f"  - {series_id}: {reason}")

if validation_results['high_null']:
    print(f"\n[WARNING] High null percentage:")
    for series_id, reason in validation_results['high_null']:
        print(f"  - {series_id}: {reason}")

if not validation_results['missing'] and not validation_results['low_coverage']:
    print("\n[OK] All critical data series are available and have good coverage!")
    print("The RL agent should have sufficient data for training.")

print("\n" + "=" * 70)

