"""Diagnostic script to check Shiller CAPE data issue."""

import sys
sys.path.insert(0, 'src')

from datetime import datetime, timezone
from macro_mechanics.wealth_effect.historical_pe import (
    fetch_shiller_data,
    get_historical_pe,
    get_extended_cape_data,
    calculate_historical_erp,
    fetch_multpl_cape
)
import pandas as pd

print("=" * 70)
print("SHILLER CAPE DATA DIAGNOSTIC")
print("=" * 70)

# 1. Check raw Shiller data
print("\n1. Raw Shiller Data (from Excel file):")
shiller_df = fetch_shiller_data(force_refresh=True)
if shiller_df is not None and not shiller_df.empty:
    print(f"   Range: {shiller_df['date'].min()} to {shiller_df['date'].max()}")
    print(f"   Total rows: {len(shiller_df)}")
    print(f"   Last 5 dates:")
    for date in shiller_df['date'].tail(5):
        cape_val = shiller_df[shiller_df['date'] == date]['pe10'].values[0] if 'pe10' in shiller_df.columns else None
        print(f"     {date.strftime('%Y-%m-%d')}: CAPE = {cape_val}")
    
    # Check 2023 data
    df_2023 = shiller_df[shiller_df['date'] >= datetime(2023, 1, 1, tzinfo=timezone.utc)]
    print(f"   2023+ data rows: {len(df_2023)}")
    if len(df_2023) > 0:
        print(f"   2023+ date range: {df_2023['date'].min()} to {df_2023['date'].max()}")
else:
    print("   ERROR: No Shiller data!")

# 2. Check multpl.com extension
print("\n2. Multpl.com Extension Data:")
multpl_df = fetch_multpl_cape()
if multpl_df is not None and not multpl_df.empty:
    print(f"   Range: {multpl_df['date'].min()} to {multpl_df['date'].max()}")
    print(f"   Total rows: {len(multpl_df)}")
    print(f"   Last 5 dates with CAPE:")
    for _, row in multpl_df.tail(5).iterrows():
        print(f"     {row['date'].strftime('%Y-%m-%d')}: CAPE = {row['pe10']:.2f}")
    
    # Check 2023+ data
    df_2023_multpl = multpl_df[multpl_df['date'] >= datetime(2023, 1, 1, tzinfo=timezone.utc)]
    print(f"   2023+ data rows: {len(df_2023_multpl)}")
else:
    print("   ERROR: No multpl.com data!")

# 3. Check extended CAPE data
print("\n3. Extended CAPE Data (Shiller + multpl.com):")
extended_df = get_extended_cape_data(
    start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
    end_date=datetime.now(timezone.utc)
)
if not extended_df.empty:
    print(f"   Range: {extended_df['date'].min()} to {extended_df['date'].max()}")
    print(f"   Total rows: {len(extended_df)}")
    print(f"   Last 10 rows:")
    for _, row in extended_df.tail(10).iterrows():
        cape_val = row.get('pe10', None)
        date_str = row['date'].strftime('%Y-%m-%d') if hasattr(row['date'], 'strftime') else str(row['date'])
        if cape_val is not None and pd.notna(cape_val):
            print(f"     {date_str}: CAPE = {cape_val:.2f}")
        else:
            print(f"     {date_str}: CAPE = NaN")
    
    # Check for gaps in 2023
    df_2023_ext = extended_df[extended_df['date'] >= datetime(2023, 1, 1, tzinfo=timezone.utc)]
    print(f"\n   2023+ rows: {len(df_2023_ext)}")
    if len(df_2023_ext) > 0:
        # Check for missing months
        expected_months = pd.date_range(
            start=datetime(2023, 1, 1, tzinfo=timezone.utc),
            end=datetime.now(timezone.utc),
            freq='MS'
        )
        actual_months = set(df_2023_ext['date'].dt.to_period('M'))
        missing_months = [m for m in expected_months.to_period('M') if m not in actual_months]
        if missing_months:
            print(f"   WARNING: Missing months: {missing_months[-10:]}")
        else:
            print(f"   ✓ All months present through {df_2023_ext['date'].max()}")
        
        # Check for flat values (same CAPE across multiple months)
        if 'pe10' in df_2023_ext.columns:
            cape_2023 = df_2023_ext['pe10'].dropna()
            if len(cape_2023) > 1:
                unique_values = cape_2023.nunique()
                print(f"   Unique CAPE values in 2023+: {unique_values} (out of {len(cape_2023)} rows)")
                if unique_values < len(cape_2023) * 0.5:
                    print(f"   WARNING: Many duplicate CAPE values - data may be flat!")
                    print(f"   Last 10 CAPE values: {list(cape_2023.tail(10).values)}")
else:
    print("   ERROR: No extended CAPE data!")

# 4. Check ERP calculation
print("\n4. Historical ERP Data:")
erp_df = calculate_historical_erp(
    start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
    end_date=datetime.now(timezone.utc)
)
if not erp_df.empty:
    print(f"   Range: {erp_df['date'].min()} to {erp_df['date'].max()}")
    print(f"   Total rows: {len(erp_df)}")
    
    # Check 2023+ data
    df_2023_erp = erp_df[erp_df['date'] >= datetime(2023, 1, 1, tzinfo=timezone.utc)]
    print(f"   2023+ rows: {len(df_2023_erp)}")
    if len(df_2023_erp) > 0 and 'pe10' in df_2023_erp.columns:
        cape_2023 = df_2023_erp['pe10'].dropna()
        print(f"   Last 5 CAPE values in ERP data:")
        for _, row in df_2023_erp.tail(5).iterrows():
            date_str = row['date'].strftime('%Y-%m-%d') if hasattr(row['date'], 'strftime') else str(row['date'])
            cape_val = row.get('pe10', None)
            print(f"     {date_str}: CAPE = {cape_val:.2f if cape_val is not None and pd.notna(cape_val) else 'NaN'}")
else:
    print("   ERROR: No ERP data!")

# 5. Check database storage
print("\n5. Database Storage Check:")
from macro_mechanics.config import Config
from macro_mechanics.context.storage import ContextStorage

config = Config()
storage = ContextStorage(config.database)

latest_ts = storage.latest_macro_series_timestamp("SHILLER_CAPE")
if latest_ts:
    print(f"   Latest SHILLER_CAPE in DB: {latest_ts}")
    
    # Check how many rows we have
    from macro_mechanics.database.session import marketdata_session_scope
    from macro_mechanics.database.models import MacroSeriesValue
    
    with marketdata_session_scope(config.database) as session:
        count_2023 = session.query(MacroSeriesValue).filter(
            MacroSeriesValue.series_id == 'SHILLER_CAPE',
            MacroSeriesValue.timestamp >= datetime(2023, 1, 1)
        ).count()
        total_count = session.query(MacroSeriesValue).filter(
            MacroSeriesValue.series_id == 'SHILLER_CAPE'
        ).count()
        latest_row = session.query(MacroSeriesValue).filter(
            MacroSeriesValue.series_id == 'SHILLER_CAPE'
        ).order_by(MacroSeriesValue.timestamp.desc()).first()
        
        print(f"   Total SHILLER_CAPE rows in DB: {total_count}")
        print(f"   2023+ rows in DB: {count_2023}")
        if latest_row:
            print(f"   Latest value: {latest_row.value:.2f} @ {latest_row.timestamp}")
else:
    print("   WARNING: No SHILLER_CAPE data in database!")

print("\n" + "=" * 70)
print("DIAGNOSTIC COMPLETE")
print("=" * 70)
