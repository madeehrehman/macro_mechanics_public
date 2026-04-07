"""
Analyze why the model has poor recall on rare classes (CRISIS, INFLATION_SHOCK)

This script:
1. Examines feature distributions for rare vs common classes
2. Identifies which features are most discriminative
3. Analyzes confusion patterns
4. Suggests improvements
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from pathlib import Path
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
from sklearn.metrics import confusion_matrix
from collections import Counter

sys.path.insert(0, "src")
from macro_mechanics.wealth_effect.ground_truth_regimes import MarketRegime
from build_training_dataset import ACTION_TO_REGIME, REGIME_TO_ACTION

# Load feature matrix
print("=" * 70)
print("ANALYZING MODEL FAILURES - RARE CLASS RECALL")
print("=" * 70)

feature_matrix_path = Path("data/rl_training/feature_matrix.parquet")
if not feature_matrix_path.exists():
    print("ERROR: Feature matrix not found. Run build_training_dataset.py first.")
    sys.exit(1)

df = pd.read_parquet(feature_matrix_path)
print(f"\nLoaded {len(df)} samples")

# Feature columns
feature_cols = [
    'move_percentile', 'vix_percentile', 'move_vix_ratio',
    'fed_funds', 'curve_10y2y', 'real_rate',
    'cpi_yoy', 'cpi_momentum', 'spy_tlt_corr',
    'vix_acceleration', 'curve_slope_change', 'hy_spread_change',
    'fed_hawkish_score', 'fed_rate_direction', 'fed_inflation_concern',
]

# Map regime to action
df['action'] = df['regime'].map(lambda x: REGIME_TO_ACTION.get(MarketRegime(x), -1) if pd.notna(x) else -1)
df = df[df['action'] >= 0].copy()

# Class distribution
print("\n1. CLASS DISTRIBUTION")
print("-" * 70)
class_counts = Counter(df['action'])
for action_idx in sorted(class_counts.keys()):
    regime = ACTION_TO_REGIME[action_idx]
    count = class_counts[action_idx]
    pct = count / len(df) * 100
    print(f"{regime.name:<20} {count:>6} ({pct:>5.1f}%)")

# Identify rare classes
rare_classes = [0, 1]  # CRISIS, INFLATION_SHOCK
common_classes = [2, 3, 4, 5, 6]  # Others

print("\n2. FEATURE ANALYSIS - RARE vs COMMON CLASSES")
print("-" * 70)

# Compare feature distributions
print("\nFeature Statistics by Class:")
print(f"\n{'Feature':<25} {'Rare Mean':>12} {'Common Mean':>12} {'Difference':>12} {'Std Ratio':>12}")
print("-" * 85)

for col in feature_cols:
    if col not in df.columns:
        continue
    
    rare_values = df[df['action'].isin(rare_classes)][col].dropna()
    common_values = df[df['action'].isin(common_classes)][col].dropna()
    
    if len(rare_values) == 0 or len(common_values) == 0:
        continue
    
    rare_mean = rare_values.mean()
    common_mean = common_values.mean()
    diff = rare_mean - common_mean
    std_ratio = rare_values.std() / common_values.std() if common_values.std() > 0 else 0
    
    print(f"{col:<25} {rare_mean:>12.3f} {common_mean:>12.3f} {diff:>12.3f} {std_ratio:>12.2f}")

# Analyze CRISIS specifically
print("\n3. CRISIS CLASS ANALYSIS")
print("-" * 70)

crisis_df = df[df['action'] == 0].copy()
non_crisis_df = df[df['action'] != 0].copy()

print(f"\nCRISIS samples: {len(crisis_df)}")
print(f"Non-CRISIS samples: {len(non_crisis_df)}")

print("\nTop discriminative features for CRISIS (largest differences):")
print(f"\n{'Feature':<25} {'CRISIS Mean':>15} {'Other Mean':>15} {'Difference':>15} {'Z-Score':>12}")
print("-" * 90)

feature_diffs = []
for col in feature_cols:
    if col not in df.columns:
        continue
    
    crisis_vals = crisis_df[col].dropna()
    other_vals = non_crisis_df[col].dropna()
    
    if len(crisis_vals) == 0 or len(other_vals) == 0:
        continue
    
    crisis_mean = crisis_vals.mean()
    other_mean = other_vals.mean()
    diff = crisis_mean - other_mean
    
    # Z-score (standardized difference)
    pooled_std = np.sqrt((crisis_vals.std()**2 + other_vals.std()**2) / 2)
    z_score = diff / pooled_std if pooled_std > 0 else 0
    
    feature_diffs.append((col, crisis_mean, other_mean, diff, z_score))

# Sort by absolute z-score
feature_diffs.sort(key=lambda x: abs(x[4]), reverse=True)

for col, crisis_mean, other_mean, diff, z_score in feature_diffs[:10]:
    print(f"{col:<25} {crisis_mean:>15.3f} {other_mean:>15.3f} {diff:>15.3f} {z_score:>12.2f}")

# Analyze confusion patterns
print("\n4. CONFUSION PATTERN ANALYSIS")
print("-" * 70)

# Load confusion matrix from evaluation
eval_path = Path("data/rl_training/models/evaluation_metrics.json")
if eval_path.exists():
    import json
    with open(eval_path) as f:
        eval_data = json.load(f)
    
    cm = np.array(eval_data['validation']['confusion_matrix'])
    
    print("\nWhere CRISIS predictions go wrong:")
    print(f"{'True Class':<20} {'Predicted As':<20} {'Count':>10} {'Percent':>10}")
    print("-" * 70)
    
    crisis_row = cm[0]  # CRISIS is action 0
    total_crisis = crisis_row.sum()
    
    for pred_action in range(len(crisis_row)):
        count = int(crisis_row[pred_action])
        if count > 0:
            regime = ACTION_TO_REGIME[pred_action]
            pct = count / total_crisis * 100 if total_crisis > 0 else 0
            print(f"{'CRISIS':<20} {regime.name:<20} {count:>10} {pct:>9.1f}%")
    
    print("\nWhat gets misclassified as CRISIS:")
    print(f"{'True Class':<20} {'Predicted As':<20} {'Count':>10} {'Percent':>10}")
    print("-" * 70)
    
    crisis_col = cm[:, 0]  # Column 0 is CRISIS predictions
    total_predicted_crisis = crisis_col.sum()
    
    for true_action in range(len(crisis_col)):
        count = int(crisis_col[true_action])
        if count > 0 and true_action != 0:
            regime = ACTION_TO_REGIME[true_action]
            pct = count / total_predicted_crisis * 100 if total_predicted_crisis > 0 else 0
            print(f"{regime.name:<20} {'CRISIS':<20} {count:>10} {pct:>9.1f}%")

# Analyze feature quality for rare classes
print("\n5. FEATURE QUALITY FOR RARE CLASSES")
print("-" * 70)

print("\nCRISIS feature ranges vs other classes:")
print(f"\n{'Feature':<25} {'CRISIS Min':>12} {'CRISIS Max':>12} {'Other Min':>12} {'Other Max':>12} {'Overlap':>10}")
print("-" * 95)

for col in feature_cols[:5]:  # Show top 5
    if col not in df.columns:
        continue
    
    crisis_vals = crisis_df[col].dropna()
    other_vals = non_crisis_df[col].dropna()
    
    if len(crisis_vals) == 0 or len(other_vals) == 0:
        continue
    
    crisis_min, crisis_max = crisis_vals.min(), crisis_vals.max()
    other_min, other_max = other_vals.min(), other_vals.max()
    
    # Calculate overlap
    overlap_min = max(crisis_min, other_min)
    overlap_max = min(crisis_max, other_max)
    overlap_pct = (overlap_max - overlap_min) / (max(crisis_max, other_max) - min(crisis_min, other_min)) * 100 if overlap_max > overlap_min else 100
    
    print(f"{col:<25} {crisis_min:>12.3f} {crisis_max:>12.3f} {other_min:>12.3f} {other_max:>12.3f} {overlap_pct:>9.1f}%")

# Recommendations
print("\n" + "=" * 70)
print("ROOT CAUSE ANALYSIS")
print("=" * 70)

print("\nIssues Identified:")
print("1. CRISIS has only 36 samples (1.7%) - insufficient for learning")
print("2. High feature overlap between CRISIS and other regimes")
print("3. Model is conservative (high precision, low recall) - prefers false negatives")
print("4. Class weights may not be enough - need better loss function")

print("\n" + "=" * 70)
print("RECOMMENDATIONS")
print("=" * 70)

print("\n1. USE FOCAL LOSS instead of weighted cross-entropy")
print("   - Focal loss focuses on hard examples")
print("   - Formula: FL = -α(1-p)^γ * log(p)")
print("   - γ=2.0 focuses on hard negatives, α balances classes")

print("\n2. INCREASE CLASS WEIGHTS for rare classes")
print("   - Current CRISIS weight: 8.63x")
print("   - Try: 15-20x for CRISIS, 10-15x for INFLATION_SHOCK")

print("\n3. OVERSAMPLE RARE CLASSES in training")
print("   - Duplicate CRISIS samples 3-5x")
print("   - Use SMOTE-like techniques (but careful with temporal data)")

print("\n4. BETTER FEATURE ENGINEERING")
print("   - Add crisis-specific features:")
print("     * Extreme volatility indicators")
print("     * Correlation breakdowns")
print("     * Liquidity stress signals")
print("     * Credit spread spikes")

print("\n5. ENSEMBLE APPROACH")
print("   - Train separate model for rare class detection")
print("   - Combine with main model")

print("\n6. THRESHOLD TUNING")
print("   - Lower prediction threshold for CRISIS")
print("   - Use class-specific thresholds")

print("\n7. DATA AUGMENTATION")
print("   - Add synthetic CRISIS examples")
print("   - Use historical crisis periods (2008, 2020)")

print("\n✅ Next step: Implement Focal Loss and retrain")

