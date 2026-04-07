"""Check the analysis time range for RL training."""

import sys
sys.stdout.reconfigure(encoding='utf-8')

from datetime import date
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.ground_truth_regimes import GROUND_TRUTH_REGIMES

print("=" * 70)
print("ANALYSIS TIME RANGE")
print("=" * 70)

# Ground truth range
periods = sorted(GROUND_TRUTH_REGIMES, key=lambda x: x.start_date)
first_date = periods[0].start_date
last_date = periods[-1].end_date
total_days = (last_date - first_date).days + 1

print(f"\nGround Truth Labels:")
print(f"  Start: {first_date}")
print(f"  End:   {last_date}")
print(f"  Total: {total_days:,} calendar days")
print(f"  Periods: {len(periods)}")

# Feature matrix range
config = Config()
pipeline = RegimeFeaturePipeline(config.database, include_fed_sentiment=False)

print(f"\nBuilding feature matrix for full range...")
df = pipeline.build_feature_matrix(
    start_date=first_date,
    end_date=last_date,
    include_labels=True,
)

if not df.empty:
    feature_first = df['date'].min()
    feature_last = df['date'].max()
    total_rows = len(df)
    labeled_rows = df['regime'].notna().sum()
    
    print(f"\nFeature Matrix:")
    print(f"  Start: {feature_first}")
    print(f"  End:   {feature_last}")
    print(f"  Total rows: {total_rows:,}")
    print(f"  Labeled rows: {labeled_rows:,} ({labeled_rows/total_rows*100:.1f}%)")
    
    # Check coverage
    coverage_days = (feature_last - feature_first).days + 1
    coverage_pct = coverage_days / total_days * 100
    
    print(f"\nCoverage Analysis:")
    print(f"  Ground truth span: {total_days:,} days")
    print(f"  Feature matrix span: {coverage_days:,} days")
    print(f"  Coverage: {coverage_pct:.1f}%")
    
    if coverage_pct < 80:
        print(f"  ⚠️  WARNING: Low coverage - missing data in feature matrix")
    else:
        print(f"  ✅ Good coverage")
else:
    print(f"\n❌ Feature matrix is empty!")

print(f"\n" + "=" * 70)

