"""
Synthetic Stress Testing Curriculum for RL Training

MACRO LOGIC: Oversample high-volatility crisis years to break the 'Risk-On' bias.
In real markets, tail-risk events (crises) are rare but catastrophic. By oversampling
these periods during training, we force the agent to learn crisis-aware strategies
rather than defaulting to optimistic regimes.

High-volatility years to oversample:
- 2000: Dot-com crash
- 2008: Global Financial Crisis
- 2020: COVID-19 pandemic
- 2022: Inflation shock / bond bear market
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date, datetime
from pathlib import Path
import json

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline


def identify_stress_periods(df: pd.DataFrame) -> pd.DataFrame:
    """
    Identify high-volatility stress periods based on VIX and MOVE indices.
    
    MACRO LOGIC: Stress periods are defined as:
    - VIX > 75th percentile OR
    - MOVE > 75th percentile OR
    - Both VIX and MOVE elevated (systemic crisis)
    """
    print("\nIdentifying stress periods...")
    
    # Calculate percentiles
    vix_75th = df['vix'].quantile(0.75) if 'vix' in df.columns else 25.0
    move_75th = df['move_index'].quantile(0.75) if 'move_index' in df.columns else 100.0
    
    print(f"  VIX 75th percentile: {vix_75th:.2f}")
    print(f"  MOVE 75th percentile: {move_75th:.2f}")
    
    # Identify stress periods
    stress_mask = (
        (df['vix'] > vix_75th) |
        (df['move_index'] > move_75th) |
        ((df['vix'] > vix_75th * 0.8) & (df['move_index'] > move_75th * 0.8))  # Both elevated
    )
    
    stress_periods = df[stress_mask].copy()
    stress_periods['is_stress'] = True
    
    print(f"  Found {len(stress_periods)} stress days ({len(stress_periods)/len(df)*100:.1f}% of data)")
    
    return stress_periods


def identify_crisis_years(df: pd.DataFrame) -> pd.DataFrame:
    """
    Identify specific crisis years for oversampling.
    
    MACRO LOGIC: Historical crisis years with known tail-risk events:
    - 2000: Dot-com crash
    - 2008: Global Financial Crisis
    - 2020: COVID-19 pandemic
    - 2022: Inflation shock / bond bear market
    """
    print("\nIdentifying crisis years...")
    
    crisis_years = [2000, 2008, 2020, 2022]
    
    df['year'] = pd.to_datetime(df['date']).dt.year
    crisis_mask = df['year'].isin(crisis_years)
    
    crisis_data = df[crisis_mask].copy()
    crisis_data['is_crisis_year'] = True
    
    print(f"  Found {len(crisis_data)} days in crisis years:")
    for year in crisis_years:
        year_data = crisis_data[crisis_data['year'] == year]
        if len(year_data) > 0:
            print(f"    {year}: {len(year_data)} days")
    
    return crisis_data


def create_oversampled_dataset(
    df: pd.DataFrame,
    stress_periods: pd.DataFrame,
    crisis_data: pd.DataFrame,
    stress_oversample_factor: float = 3.0,
    crisis_oversample_factor: float = 4.0,
) -> pd.DataFrame:
    """
    Create oversampled dataset with stress periods and crisis years.
    
    MACRO LOGIC: Oversampling forces the agent to see more tail-risk events
    during training, breaking the 'Risk-On' bias and making it crisis-aware.
    """
    print("\nCreating oversampled dataset...")
    
    # Start with base dataset
    oversampled = df.copy()
    
    # Oversample stress periods
    if len(stress_periods) > 0:
        stress_days = stress_periods.copy()
        n_oversample = int(len(stress_days) * (stress_oversample_factor - 1.0))
        stress_oversample = stress_days.sample(n=min(n_oversample, len(stress_days)), replace=True)
        oversampled = pd.concat([oversampled, stress_oversample], ignore_index=True)
        print(f"  Oversampled stress periods: +{len(stress_oversample)} days ({stress_oversample_factor}x)")
    
    # Oversample crisis years
    if len(crisis_data) > 0:
        crisis_days = crisis_data.copy()
        n_oversample = int(len(crisis_days) * (crisis_oversample_factor - 1.0))
        crisis_oversample = crisis_days.sample(n=min(n_oversample, len(crisis_days)), replace=True)
        oversampled = pd.concat([oversampled, crisis_oversample], ignore_index=True)
        print(f"  Oversampled crisis years: +{len(crisis_oversample)} days ({crisis_oversample_factor}x)")
    
    # Shuffle to mix stress and normal periods
    oversampled = oversampled.sample(frac=1.0, random_state=42).reset_index(drop=True)
    
    print(f"\nFinal dataset: {len(oversampled)} days (original: {len(df)} days)")
    print(f"  Increase: {len(oversampled) - len(df)} days ({len(oversampled)/len(df)*100:.1f}% of original)")
    
    return oversampled


def main():
    """Create stress testing curriculum dataset."""
    print("=" * 80)
    print("SYNTHETIC STRESS TESTING CURRICULUM GENERATOR")
    print("=" * 80)
    print("\nMACRO LOGIC:")
    print("  - Oversample high-volatility periods to break 'Risk-On' bias")
    print("  - Force agent to learn crisis-aware strategies")
    print("  - Treat CRISIS, TIGHTENING as high-value rare classes")
    print("=" * 80)
    
    # Load market data
    print("\n1. Loading market data...")
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    df = pipeline.build_feature_matrix(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 27),
        include_labels=False,
    )
    
    if df is None or len(df) == 0:
        print("ERROR: No data available")
        return
    
    print(f"   Loaded {len(df)} samples")
    print(f"   Date range: {df['date'].min()} to {df['date'].max()}")
    
    # Ensure required columns exist
    if 'vix' not in df.columns:
        print("   WARNING: VIX not found, using defaults")
        df['vix'] = 20.0
    
    if 'move_index' not in df.columns:
        print("   WARNING: MOVE index not found, using defaults")
        df['move_index'] = 80.0
    
    # Identify stress periods
    print("\n2. Identifying stress periods...")
    stress_periods = identify_stress_periods(df)
    
    # Identify crisis years
    print("\n3. Identifying crisis years...")
    crisis_data = identify_crisis_years(df)
    
    # Create oversampled dataset
    print("\n4. Creating oversampled dataset...")
    oversampled = create_oversampled_dataset(
        df=df,
        stress_periods=stress_periods,
        crisis_data=crisis_data,
        stress_oversample_factor=3.0,  # 3x oversample stress periods
        crisis_oversample_factor=4.0,  # 4x oversample crisis years
    )
    
    # Save curriculum dataset
    print("\n5. Saving curriculum dataset...")
    curriculum_dir = Path("data/rl_training/curriculum")
    curriculum_dir.mkdir(parents=True, exist_ok=True)
    
    # Use CSV format (no additional dependencies required)
    curriculum_path = curriculum_dir / "stress_testing_curriculum.csv"
    oversampled.to_csv(curriculum_path, index=False)
    print(f"   Saved to: {curriculum_path}")
    
    # Save metadata
    metadata = {
        "original_samples": int(len(df)),
        "oversampled_samples": int(len(oversampled)),
        "stress_periods": int(len(stress_periods)),
        "crisis_years": int(len(crisis_data)),
        "stress_oversample_factor": 3.0,
        "crisis_oversample_factor": 4.0,
        "date_range": {
            "start": str(df['date'].min()),
            "end": str(df['date'].max()),
        },
    }
    
    metadata_path = curriculum_dir / "curriculum_metadata.json"
    with open(metadata_path, 'w') as f:
        json.dump(metadata, f, indent=2)
    print(f"   Metadata saved to: {metadata_path}")
    
    print("\n" + "=" * 80)
    print("CURRICULUM GENERATION COMPLETE")
    print("=" * 80)
    print("\nNext steps:")
    print("  1. Use curriculum dataset in training: train_ppo_crisis_aware.py")
    print("  2. Monitor regime diversity during training")
    print("  3. Verify crisis regime predictions improve")


if __name__ == "__main__":
    main()

