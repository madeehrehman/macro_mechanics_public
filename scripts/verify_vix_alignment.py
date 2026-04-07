"""Verify VIX3M and Skew date alignment."""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from datetime import date

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline

config = Config()
pipeline = RegimeFeaturePipeline(config.database, include_strategic_features=True)

# Test with CBOE data period
df = pipeline.build_feature_matrix(
    start_date=date(2022, 11, 27),  # CBOE data starts
    end_date=date(2022, 12, 10),
    include_labels=False,
)

if df.empty:
    print("ERROR: No data")
    sys.exit(1)

print(f"Feature matrix: {len(df)} rows")
print(f"Date range: {df['date'].min()} to {df['date'].max()}")
print(f"\nDate column type: {df['date'].dtype}")
print(f"Sample dates: {df['date'].head(5).tolist()}")

if 'vix3m' in df.columns:
    print(f"\nVIX3M column:")
    print(f"  Non-null: {df['vix3m'].notna().sum()}")
    print(f"  Sample values: {df['vix3m'].head(5).tolist()}")
    print(f"  Range: [{df['vix3m'].min():.2f}, {df['vix3m'].max():.2f}]")
else:
    print("\nVIX3M: NOT FOUND")

if 'skew_index' in df.columns:
    print(f"\nSkew Index column:")
    print(f"  Non-null: {df['skew_index'].notna().sum()}")
    print(f"  Sample values: {df['skew_index'].head(5).tolist()}")
    print(f"  Range: [{df['skew_index'].min():.2f}, {df['skew_index'].max():.2f}]")
else:
    print("\nSkew Index: NOT FOUND")

if 'vxv_vix_ratio' in df.columns:
    print(f"\nVXV/VIX Ratio:")
    print(f"  Non-null: {df['vxv_vix_ratio'].notna().sum()}")
    print(f"  Sample values: {df['vxv_vix_ratio'].head(5).tolist()}")
    print(f"  Range: [{df['vxv_vix_ratio'].min():.2f}, {df['vxv_vix_ratio'].max():.2f}]")
    # Count real vs default
    real = (df['vxv_vix_ratio'] != 1.0).sum()
    default = (df['vxv_vix_ratio'] == 1.0).sum()
    print(f"  Real values (≠1.0): {real}")
    print(f"  Default values (=1.0): {default}")
else:
    print("\nVXV/VIX Ratio: NOT FOUND")

# Check if we have VIX data
if 'vix' in df.columns:
    print(f"\nVIX column (for comparison):")
    print(f"  Non-null: {df['vix'].notna().sum()}")
    print(f"  Sample values: {df['vix'].head(5).tolist()}")
    print(f"  Range: [{df['vix'].min():.2f}, {df['vix'].max():.2f}]")

