"""
Analyze whether our approach is correct for an RL agent

Key questions:
1. Are we building an RL agent or a supervised classifier?
2. Is time-based split appropriate?
3. Should we use regime-stratified splits?
4. How should an RL agent learn from historical data?
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from pathlib import Path
from collections import Counter
from datetime import date, timedelta

sys.path.insert(0, "src")
from macro_mechanics.wealth_effect.ground_truth_regimes import MarketRegime
from build_training_dataset import ACTION_TO_REGIME, REGIME_TO_ACTION

print("=" * 70)
print("ANALYZING RL APPROACH - TRAIN/VALIDATION SPLIT")
print("=" * 70)

# Load feature matrix
feature_matrix_path = Path("data/rl_training/feature_matrix.parquet")
if not feature_matrix_path.exists():
    print("ERROR: Feature matrix not found")
    sys.exit(1)

df = pd.read_parquet(feature_matrix_path)
df['date'] = pd.to_datetime(df['date']).dt.date
df['action'] = df['regime'].map(lambda x: REGIME_TO_ACTION.get(MarketRegime(x), -1) if pd.notna(x) else -1)
df = df[df['action'] >= 0].copy()

print(f"\nTotal samples: {len(df)}")
print(f"Date range: {df['date'].min()} to {df['date'].max()}")

# Analyze regime distribution by year
print("\n1. REGIME DISTRIBUTION BY YEAR")
print("-" * 70)
df['year'] = pd.to_datetime(df['date']).dt.year

for year in sorted(df['year'].unique()):
    year_df = df[df['year'] == year]
    regime_counts = Counter(year_df['action'])
    print(f"\n{year}:")
    for action_idx in sorted(regime_counts.keys()):
        regime = ACTION_TO_REGIME[action_idx]
        count = regime_counts[action_idx]
        pct = count / len(year_df) * 100
        print(f"  {regime.name:<20} {count:>4} ({pct:>5.1f}%)")

# Time-based split analysis
print("\n2. TIME-BASED SPLIT ANALYSIS")
print("-" * 70)

split_date = date(2023, 2, 27)  # Current split
train_df = df[df['date'] <= split_date]
val_df = df[df['date'] > split_date]

print(f"\nTrain set: {len(train_df)} samples ({train_df['date'].min()} to {train_df['date'].max()})")
print(f"Validation set: {len(val_df)} samples ({val_df['date'].min()} to {val_df['date'].max()})")

print("\nTrain set regime distribution:")
train_counts = Counter(train_df['action'])
for action_idx in sorted(train_counts.keys()):
    regime = ACTION_TO_REGIME[action_idx]
    count = train_counts[action_idx]
    pct = count / len(train_df) * 100
    print(f"  {regime.name:<20} {count:>4} ({pct:>5.1f}%)")

print("\nValidation set regime distribution:")
val_counts = Counter(val_df['action'])
for action_idx in sorted(val_counts.keys()):
    regime = ACTION_TO_REGIME[action_idx]
    count = val_counts[action_idx]
    pct = count / len(val_df) * 100 if len(val_df) > 0 else 0
    print(f"  {regime.name:<20} {count:>4} ({pct:>5.1f}%)")

# Missing regimes in validation
train_regimes = set(train_counts.keys())
val_regimes = set(val_counts.keys())
missing_in_val = train_regimes - val_regimes
missing_in_train = val_regimes - train_regimes

if missing_in_val:
    print(f"\n⚠️  Regimes in TRAIN but NOT in VALIDATION:")
    for action_idx in missing_in_val:
        regime = ACTION_TO_REGIME[action_idx]
        print(f"  - {regime.name} ({train_counts[action_idx]} samples in train)")

if missing_in_train:
    print(f"\n⚠️  Regimes in VALIDATION but NOT in TRAIN:")
    for action_idx in missing_in_train:
        regime = ACTION_TO_REGIME[action_idx]
        print(f"  - {regime.name} ({val_counts[action_idx]} samples in val)")

# Analyze regime transitions
print("\n3. REGIME TRANSITIONS BY PERIOD")
print("-" * 70)

df_sorted = df.sort_values('date')
transitions = []
for i in range(1, len(df_sorted)):
    prev_regime = df_sorted.iloc[i-1]['action']
    curr_regime = df_sorted.iloc[i]['action']
    if prev_regime != curr_regime:
        transitions.append({
            'date': df_sorted.iloc[i]['date'],
            'from': ACTION_TO_REGIME[prev_regime].name,
            'to': ACTION_TO_REGIME[curr_regime].name,
        })

print(f"\nTotal regime transitions: {len(transitions)}")
print(f"Average days between transitions: {(df_sorted['date'].max() - df_sorted['date'].min()).days / len(transitions):.1f}")

# Transitions in train vs val
train_transitions = [t for t in transitions if t['date'] <= split_date]
val_transitions = [t for t in transitions if t['date'] > split_date]

print(f"\nTrain transitions: {len(train_transitions)}")
print(f"Validation transitions: {len(val_transitions)}")

# Key insight
print("\n" + "=" * 70)
print("KEY INSIGHTS")
print("=" * 70)

print("\n1. DECISION TRANSFORMER IS NOT TRADITIONAL RL:")
print("   - It's 'offline RL' - learns from historical trajectories")
print("   - More like sequence modeling with RL concepts")
print("   - Uses ground truth labels (supervised learning)")
print("   - No real environment interaction")

print("\n2. TIME-BASED SPLIT PROBLEMS:")
print("   - Validation set may not have all regimes")
print("   - Different market cycles = different regime distributions")
print("   - Can't evaluate on regimes not in validation period")
print("   - Model may overfit to specific time periods")

print("\n3. BETTER APPROACHES FOR RL/SEQUENCE MODELING:")
print("   a) WALK-FORWARD VALIDATION:")
print("      - Train on 2016-2020, validate on 2021")
print("      - Train on 2016-2021, validate on 2022")
print("      - Ensures temporal generalization")
print("")
print("   b) REGIME-STRATIFIED SPLIT:")
print("      - Ensure all regimes appear in both train/val")
print("      - But maintain temporal order (no future data leakage)")
print("      - Use stratified time series split")
print("")
print("   c) PROPER RL ENVIRONMENT:")
print("      - Agent makes predictions, gets rewards")
print("      - Learn policy through trial and error")
print("      - No ground truth labels needed")
print("      - But we have labels, so this is hybrid")

print("\n4. CURRENT APPROACH IS MORE LIKE:")
print("   - Supervised sequence classification")
print("   - Using RL architecture (Decision Transformer)")
print("   - Learning from offline trajectories")
print("   - Not true RL (no environment interaction)")

print("\n" + "=" * 70)
print("RECOMMENDATIONS")
print("=" * 70)

print("\n1. USE WALK-FORWARD VALIDATION:")
print("   - More realistic for time series")
print("   - Tests generalization to future periods")
print("   - Each fold: train on past, validate on next period")

print("\n2. OR USE REGIME-STRATIFIED TIME SERIES SPLIT:")
print("   - Ensure all regimes in both sets")
print("   - But maintain temporal order")
print("   - Better for rare class evaluation")

print("\n3. ACCEPT THAT THIS IS OFFLINE RL:")
print("   - Decision Transformer is designed for offline RL")
print("   - Learns from historical data (not real-time interaction)")
print("   - This is appropriate for regime classification")
print("   - But validation should reflect this")

print("\n✅ Next step: Implement walk-forward or stratified time series split")

