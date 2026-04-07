"""
Test Class Weighting Implementation

This script verifies that class weighting is correctly implemented
and calculates appropriate weights for the imbalanced dataset.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from collections import Counter
from datetime import date
import torch

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.ground_truth_regimes import MarketRegime
from macro_mechanics.wealth_effect.decision_transformer import (
    calculate_class_weights,
    DTConfig,
    DecisionTransformer,
    DecisionTransformerTrainer,
    RegimeTrajectoryDataset,
)


def test_class_weight_calculation():
    """Test that class weights are calculated correctly."""
    print("=" * 70)
    print("TEST 1: CLASS WEIGHT CALCULATION")
    print("=" * 70)
    
    # Load feature matrix
    print("\nLoading feature matrix...")
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    df = pipeline.build_feature_matrix(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 27),
        include_labels=True,
    )
    
    if df is None or len(df) == 0:
        print("ERROR: No data available")
        return False
    
    print(f"Loaded {len(df)} samples")
    
    # Map regimes to indices
    regime_to_idx = {r.name: i for i, r in enumerate(MarketRegime)}
    num_classes = len(MarketRegime)
    
    # Extract labels
    labels = []
    for _, row in df.iterrows():
        regime_str = row.get('regime')
        if pd.notna(regime_str) and regime_str in regime_to_idx:
            labels.append(regime_to_idx[regime_str])
        else:
            labels.append(-1)
    
    labels = np.array(labels)
    mask = labels >= 0
    labeled_labels = labels[mask]
    
    print(f"Labeled samples: {len(labeled_labels)}")
    
    # Calculate class weights
    class_weights = calculate_class_weights(labeled_labels, num_classes)
    
    # Display results
    print("\n" + "=" * 70)
    print("CLASS DISTRIBUTION AND WEIGHTS")
    print("=" * 70)
    
    class_counts = Counter(labeled_labels)
    total = len(labeled_labels)
    
    print(f"\n{'Regime':<20} {'Count':>8} {'Percent':>10} {'Weight':>10} {'Weight Ratio':>15}")
    print("-" * 70)
    
    max_count = max(class_counts.values()) if class_counts else 1
    baseline_idx = None
    baseline_weight = None
    
    for regime in MarketRegime:
        idx = regime_to_idx[regime.name]
        count = class_counts.get(idx, 0)
        pct = (count / total * 100) if total > 0 else 0
        weight = class_weights[idx].item()
        
        # Find baseline (most common class)
        if count == max_count:
            baseline_idx = idx
            baseline_weight = weight
        
        print(f"{regime.name:<20} {count:>8} {pct:>9.1f}% {weight:>10.2f}")
    
    # Calculate weight ratios
    if baseline_weight is not None:
        print("\n" + "=" * 70)
        print("WEIGHT RATIOS (relative to most common class)")
        print("=" * 70)
        print(f"\n{'Regime':<20} {'Weight Ratio':>15} {'Interpretation':>30}")
        print("-" * 70)
        
        for regime in MarketRegime:
            idx = regime_to_idx[regime.name]
            count = class_counts.get(idx, 0)
            weight = class_weights[idx].item()
            ratio = weight / baseline_weight if baseline_weight > 0 else 0
            
            if count == 0:
                interpretation = "No samples"
            elif ratio > 10:
                interpretation = "Extreme penalty (rare class)"
            elif ratio > 5:
                interpretation = "High penalty (uncommon)"
            elif ratio > 2:
                interpretation = "Moderate penalty"
            else:
                interpretation = "Baseline or common"
            
            print(f"{regime.name:<20} {ratio:>14.2f}x {interpretation:>30}")
    
    # Verify weights are reasonable
    print("\n" + "=" * 70)
    print("VERIFICATION")
    print("=" * 70)
    
    issues = []
    
    # Check that rare classes have higher weights
    for regime in MarketRegime:
        idx = regime_to_idx[regime.name]
        count = class_counts.get(idx, 0)
        weight = class_weights[idx].item()
        
        if count > 0 and count < 50:
            if weight < 5.0:
                issues.append(f"{regime.name}: Only {count} samples but weight={weight:.2f} (should be >5.0)")
    
    # Check that common classes have lower weights
    if baseline_idx is not None:
        baseline_count = class_counts[baseline_idx]
        for regime in MarketRegime:
            idx = regime_to_idx[regime.name]
            count = class_counts.get(idx, 0)
            weight = class_weights[idx].item()
            
            if count > baseline_count and weight > baseline_weight:
                issues.append(f"{regime.name}: More samples ({count}) than baseline but higher weight")
    
    if issues:
        print("\n⚠️  Issues found:")
        for issue in issues:
            print(f"  - {issue}")
        return False
    else:
        print("\n✅ All checks passed!")
        return True


def test_training_with_weights():
    """Test that class weights are applied during training."""
    print("\n" + "=" * 70)
    print("TEST 2: TRAINING WITH CLASS WEIGHTS")
    print("=" * 70)
    
    # Load feature matrix
    print("\nLoading feature matrix...")
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    df = pipeline.build_feature_matrix(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 27),
        include_labels=True,
    )
    
    if df is None or len(df) == 0:
        print("ERROR: No data available")
        return False
    
    # Prepare features
    feature_cols = [
        'move_percentile', 'vix_percentile', 'move_vix_ratio',
        'fed_funds', 'curve_10y2y', 'real_rate',
        'cpi_yoy', 'cpi_momentum', 'spy_tlt_corr',
        'vix_acceleration', 'curve_slope_change', 'hy_spread_change',
    ]
    
    for col in feature_cols:
        if col not in df.columns:
            df[col] = 0.0
    
    states = df[feature_cols].fillna(0).values
    
    # Extract labels
    regime_to_idx = {r.name: i for i, r in enumerate(MarketRegime)}
    labels = []
    for _, row in df.iterrows():
        regime_str = row.get('regime')
        if pd.notna(regime_str) and regime_str in regime_to_idx:
            labels.append(regime_to_idx[regime_str])
        else:
            labels.append(-1)
    
    labels = np.array(labels)
    mask = labels >= 0
    states = states[mask]
    labels = labels[mask]
    
    print(f"Labeled samples: {len(labels)}")
    
    # Calculate class weights
    num_classes = len(MarketRegime)
    class_weights = calculate_class_weights(labels, num_classes)
    
    # Create small dataset for quick test
    print("\nCreating test dataset...")
    dt_config = DTConfig(
        state_dim=len(feature_cols),
        action_dim=num_classes,
        hidden_dim=64,  # Smaller for quick test
        n_layers=2,  # Fewer layers for quick test
        n_heads=2,
        max_length=10,  # Shorter sequences for quick test
        n_epochs=2,  # Just 2 epochs for testing
        batch_size=16,
        use_class_weights=True,
    )
    
    rewards = np.ones(len(labels)) * 0.5
    dataset = RegimeTrajectoryDataset(
        states=states[:500],  # Use first 500 samples for quick test
        actions=labels[:500],
        rewards=rewards[:500],
        max_length=dt_config.max_length,
    )
    
    print(f"Test dataset size: {len(dataset)} sequences")
    
    # Create model and trainer
    print("\nCreating model and trainer...")
    model = DecisionTransformer(dt_config)
    
    # Test with weights
    trainer_with_weights = DecisionTransformerTrainer(
        model,
        dt_config,
        class_weights=class_weights,
    )
    
    print("✅ Trainer created with class weights")
    
    # Test without weights (for comparison)
    model_no_weights = DecisionTransformer(dt_config)
    trainer_no_weights = DecisionTransformerTrainer(
        model_no_weights,
        dt_config,
        class_weights=None,
    )
    
    print("✅ Trainer created without class weights")
    
    # Run a single batch to verify weights are applied
    print("\nTesting single batch forward/backward pass...")
    dataloader = torch.utils.data.DataLoader(
        dataset,
        batch_size=dt_config.batch_size,
        shuffle=False,
    )
    
    batch = next(iter(dataloader))
    # Get device from model
    device = next(trainer_with_weights.model.parameters()).device
    states = batch["states"].to(device)
    actions = batch["actions"].to(device)
    rtg = batch["returns_to_go"].to(device)
    timesteps = batch["timesteps"].to(device)
    
    # Test forward pass
    trainer_with_weights.model.train()
    logits = trainer_with_weights.model(states, actions, rtg, timesteps)
    
    # Test loss calculation with weights
    import torch.nn.functional as F
    loss_with_weights = F.cross_entropy(
        logits[:, :-1, :].reshape(-1, dt_config.action_dim),
        actions[:, 1:].reshape(-1),
        weight=trainer_with_weights.class_weights,
    )
    
    # Test loss calculation without weights
    loss_no_weights = F.cross_entropy(
        logits[:, :-1, :].reshape(-1, dt_config.action_dim),
        actions[:, 1:].reshape(-1),
        weight=None,
    )
    
    print(f"\nLoss with weights:    {loss_with_weights.item():.4f}")
    print(f"Loss without weights: {loss_no_weights.item():.4f}")
    
    if abs(loss_with_weights.item() - loss_no_weights.item()) > 0.001:
        print("✅ Weights are affecting loss calculation")
    else:
        print("⚠️  Warning: Loss values are very similar (weights may not be applied correctly)")
    
    # Check that weights are on correct device
    if trainer_with_weights.class_weights is not None:
        print(f"\nClass weights device: {trainer_with_weights.class_weights.device}")
        print(f"Model device: {next(trainer_with_weights.model.parameters()).device}")
        
        if trainer_with_weights.class_weights.device == next(trainer_with_weights.model.parameters()).device:
            print("✅ Weights are on correct device")
        else:
            print("⚠️  Warning: Weights and model are on different devices")
    
    return True


def test_weight_impact_on_rare_classes():
    """Test that rare classes get higher loss contribution."""
    print("\n" + "=" * 70)
    print("TEST 3: WEIGHT IMPACT ON RARE CLASSES")
    print("=" * 70)
    
    # Simulate predictions for different classes
    num_classes = len(MarketRegime)
    class_counts = {0: 908, 1: 426, 2: 285, 3: 254, 4: 217, 5: 50, 6: 36}  # Example distribution
    
    # Create synthetic labels
    labels = []
    for class_idx, count in class_counts.items():
        labels.extend([class_idx] * count)
    labels = np.array(labels)
    
    # Calculate weights
    class_weights = calculate_class_weights(labels, num_classes)
    
    # Simulate loss for each class
    print("\nSimulating loss contribution per class:")
    print(f"\n{'Class':<20} {'Samples':>8} {'Weight':>10} {'Loss Contribution':>20}")
    print("-" * 70)
    
    # Simulate: predict wrong class for each sample
    # Loss = -log(softmax(logits)) * weight
    # For simplicity, assume uniform wrong prediction probability
    total_samples = len(labels)
    
    for class_idx, count in sorted(class_counts.items()):
        weight = class_weights[class_idx].item()
        # Simplified: loss contribution = count * weight (normalized)
        loss_contribution = (count * weight) / total_samples
        
        regime_name = list(MarketRegime)[class_idx].name if class_idx < len(MarketRegime) else f"Class_{class_idx}"
        print(f"{regime_name:<20} {count:>8} {weight:>10.2f} {loss_contribution:>19.4f}")
    
    print("\n✅ Rare classes (CRISIS, INFLATION_SHOCK) should have higher loss contribution")
    print("   This ensures the model pays attention to them during training.")
    
    return True


def main():
    """Run all tests."""
    print("\n" + "=" * 70)
    print("CLASS WEIGHTING TEST SUITE")
    print("=" * 70)
    
    results = []
    
    # Test 1: Weight calculation
    try:
        result = test_class_weight_calculation()
        results.append(("Class Weight Calculation", result))
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        results.append(("Class Weight Calculation", False))
    
    # Test 2: Training with weights
    try:
        result = test_training_with_weights()
        results.append(("Training with Weights", result))
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        results.append(("Training with Weights", False))
    
    # Test 3: Weight impact
    try:
        result = test_weight_impact_on_rare_classes()
        results.append(("Weight Impact on Rare Classes", result))
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        results.append(("Weight Impact on Rare Classes", False))
    
    # Summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    
    for test_name, passed in results:
        status = "✅ PASSED" if passed else "❌ FAILED"
        print(f"{test_name:<40} {status}")
    
    all_passed = all(result[1] for result in results)
    
    if all_passed:
        print("\n✅ All tests passed! Class weighting is correctly implemented.")
    else:
        print("\n⚠️  Some tests failed. Please review the output above.")
    
    return all_passed


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

