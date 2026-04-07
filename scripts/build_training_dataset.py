"""
Build Full Training Dataset for Decision Transformer

This script:
1. Removes STAGFLATION from the action space (0 examples)
2. Maps regimes to 7-class action space
3. Builds complete feature matrix with Fed sentiment
4. Creates training dataset with proper class weights
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path
from collections import Counter
import torch

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.ground_truth_regimes import MarketRegime
from macro_mechanics.wealth_effect.decision_transformer import (
    calculate_class_weights,
    DTConfig,
    RegimeTrajectoryDataset,
)


# Regime to action index mapping (excluding STAGFLATION)
REGIME_TO_ACTION = {
    MarketRegime.CRISIS: 0,
    MarketRegime.INFLATION_SHOCK: 1,
    MarketRegime.TIGHTENING: 2,
    MarketRegime.EASING: 3,
    MarketRegime.RISK_OFF: 4,
    MarketRegime.RISK_ON: 5,
    # GOLDILOCKS mapped to RISK_ON (action 5) - theoretical state that never materializes
    # The moment markets recognize "Goldilocks", conditions shift. RISK_ON captures this.
    MarketRegime.GOLDILOCKS: 5,  # Map to RISK_ON
    # STAGFLATION is excluded (0 examples)
}

ACTION_TO_REGIME = {v: k for k, v in REGIME_TO_ACTION.items() if k != MarketRegime.GOLDILOCKS}  # Exclude GOLDILOCKS from reverse mapping
NUM_ACTIONS = 6  # 6 regimes (GOLDILOCKS mapped to RISK_ON, STAGFLATION excluded)


def map_regime_to_action(regime_str: str) -> int:
    """Map regime string to action index (excluding STAGFLATION)."""
    if pd.isna(regime_str):
        return -1
    
    try:
        regime = MarketRegime(regime_str)
        if regime == MarketRegime.STAGFLATION:
            return -1  # Exclude STAGFLATION
        return REGIME_TO_ACTION.get(regime, -1)
    except ValueError:
        return -1


def build_training_dataset():
    """Build the full training dataset."""
    print("=" * 70)
    print("BUILDING FULL TRAINING DATASET")
    print("=" * 70)
    
    # Load feature matrix
    print("\n1. Building feature matrix with Fed sentiment...")
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    df = pipeline.build_feature_matrix(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 27),
        include_labels=True,
    )
    
    if df is None or len(df) == 0:
        print("ERROR: No data available")
        return None
    
    print(f"   Loaded {len(df)} samples")
    
    # Prepare features (including Fed sentiment and strategic enhancements)
    feature_cols = [
        # Core features
        'move_percentile', 'vix_percentile', 'move_vix_ratio',
        'fed_funds', 'curve_10y2y', 'real_rate',
        'cpi_yoy', 'cpi_momentum', 'spy_tlt_corr',
        'vix_acceleration', 'curve_slope_change', 'hy_spread_change',
        # Fed sentiment
        'fed_hawkish_score', 'fed_rate_direction', 'fed_inflation_concern',
        # STRATEGIC ENHANCEMENT: Valuation Gravity (Task 1)
        'cape_ratio', 'fed_model_spread',
        # STRATEGIC ENHANCEMENT: Liquidity Velocity (Task 2)
        'net_liquidity', 'net_liquidity_4w_roc', 'fed_balance_sheet', 'tga_balance', 'rrp_balance',
        # STRATEGIC ENHANCEMENT: Volatility Surface (Task 3)
        'vxv_vix_ratio', 'skew_index',
    ]
    
    # Fill missing features with defaults
    for col in feature_cols:
        if col not in df.columns:
            df[col] = 0.0
            print(f"   WARNING: {col} not found, filling with 0.0")
    
    # Extract states and labels
    print("\n2. Extracting states and labels...")
    states = df[feature_cols].fillna(0).values
    
    # Map regime labels to action indices (excluding STAGFLATION)
    labels = []
    for _, row in df.iterrows():
        regime_str = row.get('regime')
        action_idx = map_regime_to_action(regime_str)
        labels.append(action_idx)
    
    labels = np.array(labels)
    
    # Filter to labeled data (exclude STAGFLATION and unknown)
    mask = labels >= 0
    states = states[mask]
    labels = labels[mask]
    df_labeled = df[mask].copy()
    
    print(f"   Labeled samples: {len(labels):,}")
    print(f"   Excluded (STAGFLATION/unknown): {(~mask).sum():,}")
    
    # Oversample rare classes (CRISIS, INFLATION_SHOCK)
    print("\n5. Oversampling rare classes...")
    rare_class_indices = {
        0: np.where(labels == 0)[0],  # CRISIS
        1: np.where(labels == 1)[0],  # INFLATION_SHOCK
    }
    
    oversample_factor = {
        0: 4,  # 4x CRISIS samples (36 -> 144)
        1: 3,  # 3x INFLATION_SHOCK samples (50 -> 150)
    }
    
    oversampled_indices = []
    for class_idx, indices in rare_class_indices.items():
        if len(indices) > 0:
            factor = oversample_factor.get(class_idx, 1)
            # Repeat indices
            repeated = np.repeat(indices, factor - 1)
            oversampled_indices.append(repeated)
            print(f"   {ACTION_TO_REGIME[class_idx].name}: {len(indices)} -> {len(indices) * factor} samples ({factor}x)")
    
    if oversampled_indices:
        oversampled_indices = np.concatenate(oversampled_indices)
        # Add oversampled data
        states = np.vstack([states, states[oversampled_indices]])
        labels = np.concatenate([labels, labels[oversampled_indices]])
        df_oversampled = df_labeled.iloc[oversampled_indices].copy()
        df_labeled = pd.concat([df_labeled, df_oversampled], ignore_index=True)
        
        print(f"   Total after oversampling: {len(labels):,} samples")
    
    # Show class distribution
    print("\n3. Class distribution:")
    class_counts = Counter(labels)
    total = len(labels)
    
    print(f"\n{'Action':<8} {'Regime':<20} {'Count':>8} {'Percent':>10} {'Weight':>10}")
    print("-" * 70)
    
    for action_idx in sorted(class_counts.keys()):
        regime = ACTION_TO_REGIME[action_idx]
        count = class_counts[action_idx]
        pct = count / total * 100
        print(f"{action_idx:<8} {regime.name:<20} {count:>8} {pct:>9.1f}%")
    
    # Calculate class weights (after oversampling)
    print("\n6. Calculating class weights (after oversampling)...")
    class_weights = calculate_class_weights(labels, NUM_ACTIONS)
    
    print(f"\n{'Action':<8} {'Regime':<20} {'Weight':>10} {'Weight Ratio':>15}")
    print("-" * 70)
    
    max_count = max(class_counts.values())
    baseline_action = None
    baseline_weight = None
    
    for action_idx in sorted(class_counts.keys()):
        regime = ACTION_TO_REGIME[action_idx]
        count = class_counts[action_idx]
        weight = class_weights[action_idx].item()
        
        if count == max_count:
            baseline_action = action_idx
            baseline_weight = weight
        
        ratio = weight / baseline_weight if baseline_weight else 1.0
        print(f"{action_idx:<8} {regime.name:<20} {weight:>10.2f} {ratio:>14.2f}x")
    
    # Create rewards (1 for correct prediction)
    print("\n7. Creating rewards...")
    rewards = np.ones(len(labels)) * 0.5  # Neutral reward initially
    
    # Create dataset
    print("\n8. Creating trajectory dataset...")
    dt_config = DTConfig(
        state_dim=len(feature_cols),
        action_dim=NUM_ACTIONS,
        hidden_dim=128,
        n_layers=4,
        n_heads=4,
        max_length=20,
        n_epochs=100,
        batch_size=64,
        use_class_weights=True,
        use_focal_loss=True,  # Use focal loss for rare classes
        focal_gamma=2.0,  # Focusing parameter
    )
    
    dataset = RegimeTrajectoryDataset(
        states=states,
        actions=labels,
        rewards=rewards,
        max_length=dt_config.max_length,
    )
    
    print(f"   Dataset size: {len(dataset):,} sequences")
    print(f"   Sequence length: {dt_config.max_length}")
    print(f"   State dimension: {dt_config.state_dim}")
    print(f"   Action dimension: {dt_config.action_dim}")
    
    # Save dataset metadata
    print("\n9. Saving dataset metadata...")
    output_dir = Path("data/rl_training")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    metadata = {
        "num_samples": len(states),
        "num_sequences": len(dataset),
        "state_dim": dt_config.state_dim,
        "action_dim": dt_config.action_dim,
        "sequence_length": dt_config.max_length,
        "feature_columns": feature_cols,
        "class_distribution": {int(k): int(v) for k, v in class_counts.items()},
        "class_weights": {int(k): float(v) for k, v in enumerate(class_weights.cpu().numpy())},
        "regime_to_action": {k.name: v for k, v in REGIME_TO_ACTION.items()},
        "date_range": {
            "start": str(df_labeled['date'].min()),
            "end": str(df_labeled['date'].max()),
        },
    }
    
    import json
    metadata_path = output_dir / "dataset_metadata.json"
    with open(metadata_path, 'w') as f:
        json.dump(metadata, f, indent=2)
    
    print(f"   Saved metadata to: {metadata_path}")
    
    # Save feature matrix for reference
    feature_matrix_path = output_dir / "feature_matrix.parquet"
    df_labeled.to_parquet(feature_matrix_path, index=False)
    print(f"   Saved feature matrix to: {feature_matrix_path}")
    
    # Summary
    print("\n" + "=" * 70)
    print("DATASET BUILD COMPLETE")
    print("=" * 70)
    print(f"\nSummary:")
    print(f"  Total samples: {len(states):,}")
    print(f"  Available sequences: {len(dataset):,}")
    print(f"  Features: {len(feature_cols)}")
    print(f"  Regimes: {NUM_ACTIONS} (excluding STAGFLATION)")
    print(f"  Date range: {df_labeled['date'].min()} to {df_labeled['date'].max()}")
    print(f"\nClass weights applied:")
    for action_idx in sorted(class_counts.keys()):
        regime = ACTION_TO_REGIME[action_idx]
        weight = class_weights[action_idx].item()
        print(f"  {regime.name}: {weight:.2f}x")
    
    print(f"\n✅ Dataset ready for training!")
    print(f"   Use: dataset, class_weights, dt_config")
    
    return {
        "dataset": dataset,
        "class_weights": class_weights,
        "config": dt_config,
        "states": states,
        "labels": labels,
        "df": df_labeled,
        "metadata": metadata,
    }


if __name__ == "__main__":
    result = build_training_dataset()
    if result:
        print("\n✅ Training dataset built successfully!")
    else:
        print("\n❌ Failed to build training dataset")
        sys.exit(1)

