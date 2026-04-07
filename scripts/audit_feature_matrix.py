"""Feature Matrix Audit Script."""
import sys
sys.path.insert(0, "src")
sys.stdout.reconfigure(encoding='utf-8')

from datetime import date
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline

# Build feature matrix
config = Config()
pipeline = RegimeFeaturePipeline(config.database)

print("Building feature matrix (this may take a minute)...")
df = pipeline.build_feature_matrix(
    start_date=date(2016, 1, 1),
    end_date=date(2024, 12, 27),
    include_labels=False,
)

print(f"\nFeature Matrix Shape: {df.shape}")
print(f"Date Range: {df['date'].min()} to {df['date'].max()}")

# Check for NaN values
print("\n" + "="*80)
print("NAN ANALYSIS")
print("="*80)
nan_counts = df.isna().sum()
total_rows = len(df)
nan_cols = nan_counts[nan_counts > 0].sort_values(ascending=False)
if len(nan_cols) > 0:
    print(f"\nColumns with NaN values ({len(nan_cols)} columns):")
    for col, count in nan_cols.head(20).items():
        pct = count / total_rows * 100
        print(f"  {col:40s}: {count:5d} ({pct:5.1f}%)")
    if len(nan_cols) > 20:
        print(f"  ... and {len(nan_cols) - 20} more columns with NaN")
else:
    print("\nNo NaN values found!")

# Check data types
print("\n" + "="*80)
print("DATA TYPE ANALYSIS")
print("="*80)
for dtype in df.dtypes.unique():
    cols = df.select_dtypes(include=[dtype]).columns
    print(f"  {str(dtype):20s}: {len(cols)} columns")

# Check numeric ranges
print("\n" + "="*80)
print("NUMERIC RANGE ANALYSIS (Potential Normalization Issues)")
print("="*80)
numeric_cols = df.select_dtypes(include=['float64', 'int64']).columns
extreme_cols = []
for col in numeric_cols:
    col_min = df[col].min()
    col_max = df[col].max()
    if abs(col_min) > 100 or abs(col_max) > 100:
        extreme_cols.append((col, col_min, col_max))

if extreme_cols:
    print(f"\nColumns with extreme values (|value| > 100):")
    for col, col_min, col_max in sorted(extreme_cols, key=lambda x: abs(x[2]-x[1]), reverse=True)[:20]:
        print(f"  {col:40s}: [{col_min:12.2f}, {col_max:12.2f}]")
else:
    print("\nNo extreme values found (all in reasonable range)")

# Count feature columns
print("\n" + "="*80)
print("FEATURE COLUMN LIST")
print("="*80)
feature_cols = [col for col in df.columns if col != 'date']
print(f"Total feature columns: {len(feature_cols)}")

