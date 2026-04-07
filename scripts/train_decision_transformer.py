"""
Train Decision Transformer with Validation and Comprehensive Metrics

This script:
1. Loads the training dataset
2. Creates time series train/validation split
3. Trains with class weights
4. Tracks per-class metrics (precision, recall, F1)
5. Saves model and training history
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date, timedelta
from pathlib import Path
import json
import torch
from sklearn.metrics import classification_report, confusion_matrix

sys.path.insert(0, "src")
from macro_mechanics.wealth_effect.decision_transformer import (
    DecisionTransformer,
    DecisionTransformerTrainer,
    DTConfig,
    RegimeTrajectoryDataset,
    calculate_class_weights,
    DEVICE,
)
from build_training_dataset import (
    build_training_dataset,
    ACTION_TO_REGIME,
    NUM_ACTIONS,
)


def create_time_series_split(
    dataset: RegimeTrajectoryDataset,
    df: pd.DataFrame,
    train_ratio: float = 0.8,
):
    """
    Create time series train/validation split.
    
    Args:
        dataset: Full dataset
        df: DataFrame with dates
        train_ratio: Ratio for training set (default 0.8)
        
    Returns:
        train_dataset, val_dataset, train_indices, val_indices
    """
    # Get dates from dataframe
    dates = pd.to_datetime(df['date']).dt.date
    total_days = (dates.max() - dates.min()).days + 1
    split_date = dates.min() + timedelta(days=int(total_days * train_ratio))
    
    # Find split index
    split_idx = len(dates[dates <= split_date])
    
    # Adjust for sequence length
    # We need to ensure sequences don't cross the split
    sequence_length = dataset.max_length
    train_end_idx = split_idx - sequence_length
    
    if train_end_idx < sequence_length:
        raise ValueError(f"Not enough data for train/val split. Need at least {2 * sequence_length} samples")
    
    # Split states and labels
    train_states = dataset.states[:train_end_idx]
    train_actions = dataset.actions[:train_end_idx]
    train_rewards = dataset.rewards[:train_end_idx]
    
    val_states = dataset.states[train_end_idx:]
    val_actions = dataset.actions[train_end_idx:]
    val_rewards = dataset.rewards[train_end_idx:]
    
    # Create datasets
    train_dataset = RegimeTrajectoryDataset(
        states=train_states,
        actions=train_actions,
        rewards=train_rewards,
        max_length=dataset.max_length,
    )
    
    val_dataset = RegimeTrajectoryDataset(
        states=val_states,
        actions=val_actions,
        rewards=val_rewards,
        max_length=dataset.max_length,
    )
    
    print(f"\nTrain/Validation Split:")
    print(f"  Train: {len(train_dataset):,} sequences ({dates[:train_end_idx].min()} to {dates[:train_end_idx].max()})")
    print(f"  Validation: {len(val_dataset):,} sequences ({dates[train_end_idx:].min()} to {dates[train_end_idx:].max()})")
    
    return train_dataset, val_dataset


def print_classification_report(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    class_weights: torch.Tensor,
):
    """Print detailed classification report."""
    print("\n" + "=" * 70)
    print("CLASSIFICATION REPORT")
    print("=" * 70)
    
    # Get regime names
    target_names = [ACTION_TO_REGIME[i].name for i in range(NUM_ACTIONS)]
    
    # Classification report
    report = classification_report(
        y_true,
        y_pred,
        labels=list(range(NUM_ACTIONS)),
        target_names=target_names,
        output_dict=True,
        zero_division=0,
    )
    
    print(f"\n{'Regime':<20} {'Precision':>10} {'Recall':>10} {'F1-Score':>10} {'Support':>10} {'Weight':>10}")
    print("-" * 70)
    
    for i, regime_name in enumerate(target_names):
        if str(i) in report:
            metrics = report[str(i)]
            weight = class_weights[i].item()
            print(
                f"{regime_name:<20} "
                f"{metrics['precision']:>10.3f} "
                f"{metrics['recall']:>10.3f} "
                f"{metrics['f1-score']:>10.3f} "
                f"{int(metrics['support']):>10} "
                f"{weight:>10.2f}"
            )
    
    print("-" * 70)
    print(f"{'MACRO AVG':<20} "
          f"{report['macro avg']['precision']:>10.3f} "
          f"{report['macro avg']['recall']:>10.3f} "
          f"{report['macro avg']['f1-score']:>10.3f} "
          f"{int(report['macro avg']['support']):>10}")
    print(f"{'WEIGHTED AVG':<20} "
          f"{report['weighted avg']['precision']:>10.3f} "
          f"{report['weighted avg']['recall']:>10.3f} "
          f"{report['weighted avg']['f1-score']:>10.3f} "
          f"{int(report['weighted avg']['support']):>10}")
    print(f"{'ACCURACY':<20} "
          f"{'':>10} "
          f"{'':>10} "
          f"{report['accuracy']:>10.3f} "
          f"{len(y_true):>10}")
    
    return report


def print_confusion_matrix(y_true: np.ndarray, y_pred: np.ndarray):
    """Print confusion matrix."""
    cm = confusion_matrix(
        y_true,
        y_pred,
        labels=list(range(NUM_ACTIONS)),
    )
    
    print("\n" + "=" * 70)
    print("CONFUSION MATRIX")
    print("=" * 70)
    print("Rows = True, Columns = Predicted")
    print()
    
    # Header
    regime_names = [ACTION_TO_REGIME[i].name[:8] for i in range(NUM_ACTIONS)]
    print(f"{'True\\Pred':<12} " + " ".join(f"{name:>8}" for name in regime_names))
    print("-" * 70)
    
    # Rows
    for i, regime_name in enumerate(regime_names):
        row = " ".join(f"{cm[i, j]:>8}" for j in range(NUM_ACTIONS))
        print(f"{regime_name:<12} {row}")
    
    print()


def main():
    """Train Decision Transformer with validation."""
    print("=" * 70)
    print("TRAINING DECISION TRANSFORMER")
    print("=" * 70)
    
    # Load dataset
    print("\n1. Loading training dataset...")
    result = build_training_dataset()
    if not result:
        print("ERROR: Failed to build dataset")
        return
    
    dataset = result["dataset"]
    class_weights = result["class_weights"]
    dt_config = result["config"]
    df = result["df"]
    
    # Create train/validation split
    print("\n2. Creating time series train/validation split...")
    train_dataset, val_dataset = create_time_series_split(
        dataset,
        df,
        train_ratio=0.8,
    )
    
    # Create model
    print("\n3. Creating model...")
    
    # Set up focal loss alpha (class weights)
    focal_alpha = class_weights.clone() if dt_config.use_focal_loss else None
    
    # Increase weights for rare classes even more
    if focal_alpha is not None:
        # CRISIS (0): 20x, INFLATION_SHOCK (1): 15x
        focal_alpha[0] = focal_alpha[0] * 2.3  # ~20x total
        focal_alpha[1] = focal_alpha[1] * 2.4  # ~15x total
        print(f"   Focal loss alpha (class weights): {focal_alpha.cpu().numpy()}")
    
    dt_config.focal_alpha = focal_alpha
    
    model = DecisionTransformer(dt_config)
    trainer = DecisionTransformerTrainer(
        model,
        dt_config,
        class_weights=class_weights,
    )
    
    print(f"   Model parameters: {sum(p.numel() for p in model.parameters()):,}")
    print(f"   Device: {DEVICE}")
    
    # Train
    print("\n4. Training model...")
    print("=" * 70)
    history = trainer.train(train_dataset, val_dataset)
    
    # Final evaluation
    print("\n5. Final evaluation...")
    print("=" * 70)
    
    # Validation evaluation
    val_metrics = trainer.evaluate(
        torch.utils.data.DataLoader(
            val_dataset,
            batch_size=dt_config.batch_size,
            shuffle=False,
        ),
        return_confusion_matrix=True,
    )
    
    print(f"\nValidation Metrics:")
    print(f"  Loss: {val_metrics['loss']:.4f}")
    print(f"  Accuracy: {val_metrics['accuracy']:.2%}")
    print(f"  F1-Macro: {val_metrics['f1_macro']:.4f}")
    
    # Per-class metrics
    print(f"\nPer-Class Validation Metrics:")
    print(f"{'Regime':<20} {'Precision':>10} {'Recall':>10} {'F1-Score':>10} {'Support':>10}")
    print("-" * 70)
    
    for action_idx in sorted(val_metrics['per_class_metrics'].keys()):
        regime = ACTION_TO_REGIME[action_idx]
        metrics = val_metrics['per_class_metrics'][action_idx]
        print(
            f"{regime.name:<20} "
            f"{metrics['precision']:>10.3f} "
            f"{metrics['recall']:>10.3f} "
            f"{metrics['f1']:>10.3f} "
            f"{metrics['support']:>10}"
        )
    
    # Get predictions for detailed report
    print("\n6. Generating detailed reports...")
    trainer.model.eval()
    all_val_preds = []
    all_val_targets = []
    
    with torch.no_grad():
        val_loader = torch.utils.data.DataLoader(
            val_dataset,
            batch_size=dt_config.batch_size,
            shuffle=False,
        )
        
        for batch in val_loader:
            states = batch["states"].to(DEVICE)
            actions = batch["actions"].to(DEVICE)
            rtg = batch["returns_to_go"].to(DEVICE)
            timesteps = batch["timesteps"].to(DEVICE)
            
            logits = trainer.model(states, actions, rtg, timesteps)
            preds = logits[:, :-1, :].argmax(dim=-1)
            targets = actions[:, 1:]
            
            all_val_preds.append(preds.cpu().numpy().flatten())
            all_val_targets.append(targets.cpu().numpy().flatten())
    
    all_val_preds = np.concatenate(all_val_preds)
    all_val_targets = np.concatenate(all_val_targets)
    
    # Print reports
    val_report = print_classification_report(
        all_val_targets,
        all_val_preds,
        class_weights,
    )
    print_confusion_matrix(all_val_targets, all_val_preds)
    
    # Save model
    print("\n7. Saving model and training history...")
    model_dir = Path("data/rl_training/models")
    model_dir.mkdir(parents=True, exist_ok=True)
    
    model_path = model_dir / "decision_transformer.pt"
    trainer.save(str(model_path))
    print(f"   Model saved to: {model_path}")
    
    # Save training history
    history_path = model_dir / "training_history.json"
    # Convert numpy types to Python types for JSON
    history_serializable = {}
    for key, values in history.items():
        if isinstance(values, list):
            history_serializable[key] = [float(v) if isinstance(v, (np.floating, float)) else v for v in values]
        else:
            history_serializable[key] = float(values) if isinstance(values, (np.floating, float)) else values
    
    with open(history_path, 'w') as f:
        json.dump(history_serializable, f, indent=2)
    print(f"   Training history saved to: {history_path}")
    
    # Save evaluation metrics
    metrics_path = model_dir / "evaluation_metrics.json"
    metrics_serializable = {
        "validation": {
            "loss": float(val_metrics["loss"]),
            "accuracy": float(val_metrics["accuracy"]),
            "f1_macro": float(val_metrics["f1_macro"]),
            "per_class_metrics": {
                str(k): {
                    "precision": float(v["precision"]),
                    "recall": float(v["recall"]),
                    "f1": float(v["f1"]),
                    "support": int(v["support"]),
                }
                for k, v in val_metrics["per_class_metrics"].items()
            },
            "confusion_matrix": val_metrics["confusion_matrix"],
        },
        "classification_report": val_report,
    }
    
    with open(metrics_path, 'w') as f:
        json.dump(metrics_serializable, f, indent=2)
    print(f"   Evaluation metrics saved to: {metrics_path}")
    
    # Summary
    print("\n" + "=" * 70)
    print("TRAINING COMPLETE")
    print("=" * 70)
    print(f"\nFinal Validation Metrics:")
    print(f"  Accuracy: {val_metrics['accuracy']:.2%}")
    print(f"  F1-Macro: {val_metrics['f1_macro']:.4f}")
    print(f"  Loss: {val_metrics['loss']:.4f}")
    
    if "best_epoch" in history:
        print(f"\nBest Model:")
        print(f"  Epoch: {history['best_epoch']}")
        print(f"  Validation F1-Macro: {history['best_val_f1']:.4f}")
    
    print(f"\n✅ Model trained and saved!")
    print(f"   Model: {model_path}")
    print(f"   History: {history_path}")
    print(f"   Metrics: {metrics_path}")


if __name__ == "__main__":
    main()

