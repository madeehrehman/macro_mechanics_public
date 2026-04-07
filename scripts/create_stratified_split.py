"""
Create Regime-Stratified Time Series Split

Ensures all regimes appear in both train/val sets while maintaining temporal order.
This is critical for evaluating rare classes.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date, timedelta
from collections import Counter, defaultdict

sys.path.insert(0, "src")
from macro_mechanics.wealth_effect.ground_truth_regimes import MarketRegime
from build_training_dataset import ACTION_TO_REGIME, REGIME_TO_ACTION

def create_stratified_time_series_split(
    df: pd.DataFrame,
    train_ratio: float = 0.8,
    min_samples_per_regime: int = 5,
):
    """
    Create stratified split ensuring all regimes in both sets.
    Maintains temporal order (no future data leakage).
    
    Strategy:
    1. Find earliest date where all regimes have appeared
    2. Split at that point, ensuring each regime has samples in both sets
    3. If a regime is too rare, duplicate it in validation
    """
    df = df.sort_values('date').copy()
    
    # Find when all regimes first appear
    regime_first_appearance = {}
    for action_idx in df['action'].unique():
        first_date = df[df['action'] == action_idx]['date'].min()
        regime_first_appearance[action_idx] = first_date
    
    # Find latest first appearance (when all regimes have appeared)
    latest_first = max(regime_first_appearance.values())
    
    print(f"All regimes appear by: {latest_first}")
    
    # Count regimes before and after potential split
    potential_split = latest_first + timedelta(days=30)  # Give buffer
    
    # Try different split dates to ensure all regimes in both sets
    split_date = None
    for test_date in pd.date_range(
        start=latest_first + timedelta(days=30),
        end=df['date'].max() - timedelta(days=90),
        freq='30D'
    ):
        train_df = df[df['date'] <= test_date.date()]
        val_df = df[df['date'] > test_date.date()]
        
        train_regimes = set(train_df['action'].unique())
        val_regimes = set(val_df['action'].unique())
        
        # Check if all regimes in both sets
        if train_regimes == val_regimes and len(train_regimes) == len(df['action'].unique()):
            # Check minimum samples per regime
            train_counts = Counter(train_df['action'])
            val_counts = Counter(val_df['action'])
            
            if all(train_counts[r] >= min_samples_per_regime for r in train_regimes) and \
               all(val_counts[r] >= min_samples_per_regime for r in val_regimes):
                split_date = test_date.date()
                break
    
    if split_date is None:
        # Fallback: use time-based split but ensure rare classes in both
        print("⚠️  Cannot find perfect split, using time-based with oversampling")
        split_date = df['date'].quantile(train_ratio)
        
        train_df = df[df['date'] <= split_date]
        val_df = df[df['date'] > split_date]
        
        # For regimes missing in validation, add some from train
        train_regimes = set(train_df['action'].unique())
        val_regimes = set(val_df['action'].unique())
        missing_in_val = train_regimes - val_regimes
        
        if missing_in_val:
            print(f"Adding missing regimes to validation: {[ACTION_TO_REGIME[r].name for r in missing_in_val]}")
            # Take last N samples of each missing regime from train
            for regime in missing_in_val:
                regime_samples = train_df[train_df['action'] == regime].tail(min_samples_per_regime)
                val_df = pd.concat([val_df, regime_samples], ignore_index=True)
                train_df = train_df.drop(regime_samples.index)
    else:
        train_df = df[df['date'] <= split_date]
        val_df = df[df['date'] > split_date]
    
    return train_df, val_df, split_date


if __name__ == "__main__":
    # Load data
    feature_matrix_path = "data/rl_training/feature_matrix.parquet"
    df = pd.read_parquet(feature_matrix_path)
    df['date'] = pd.to_datetime(df['date']).dt.date
    df['action'] = df['regime'].map(lambda x: REGIME_TO_ACTION.get(MarketRegime(x), -1) if pd.notna(x) else -1)
    df = df[df['action'] >= 0].copy()
    df = df.sort_values('date')
    
    print("=" * 70)
    print("CREATING STRATIFIED TIME SERIES SPLIT")
    print("=" * 70)
    
    train_df, val_df, split_date = create_stratified_time_series_split(df, train_ratio=0.8)
    
    print(f"\nSplit date: {split_date}")
    print(f"\nTrain: {len(train_df)} samples ({train_df['date'].min()} to {train_df['date'].max()})")
    print(f"Validation: {len(val_df)} samples ({val_df['date'].min()} to {val_df['date'].max()})")
    
    print("\nTrain regime distribution:")
    train_counts = Counter(train_df['action'])
    for action_idx in sorted(train_counts.keys()):
        regime = ACTION_TO_REGIME[action_idx]
        count = train_counts[action_idx]
        pct = count / len(train_df) * 100
        print(f"  {regime.name:<20} {count:>4} ({pct:>5.1f}%)")
    
    print("\nValidation regime distribution:")
    val_counts = Counter(val_df['action'])
    for action_idx in sorted(val_counts.keys()):
        regime = ACTION_TO_REGIME[action_idx]
        count = val_counts[action_idx]
        pct = count / len(val_df) * 100 if len(val_df) > 0 else 0
        print(f"  {regime.name:<20} {count:>4} ({pct:>5.1f}%)")
    
    # Check coverage
    train_regimes = set(train_counts.keys())
    val_regimes = set(val_counts.keys())
    
    if train_regimes == val_regimes:
        print("\n✅ All regimes present in both sets!")
    else:
        missing_train = val_regimes - train_regimes
        missing_val = train_regimes - val_regimes
        if missing_train:
            print(f"\n⚠️  Missing in train: {[ACTION_TO_REGIME[r].name for r in missing_train]}")
        if missing_val:
            print(f"\n⚠️  Missing in validation: {[ACTION_TO_REGIME[r].name for r in missing_val]}")

