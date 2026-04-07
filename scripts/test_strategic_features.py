"""
Test Strategic Features Integration

Verifies that all strategic enhancement features are properly integrated
into the feature pipeline.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from datetime import date

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline


def test_strategic_features():
    """Test that strategic features are included in feature matrix."""
    print("=" * 70)
    print("TESTING STRATEGIC FEATURES INTEGRATION")
    print("=" * 70)
    
    config = Config()
    pipeline = RegimeFeaturePipeline(
        config.database,
        include_strategic_features=True,
    )
    
    # Test with a recent date range (where all data should be available)
    print("\n1. Building feature matrix (2022-2023)...")
    df = pipeline.build_feature_matrix(
        start_date=date(2022, 1, 1),
        end_date=date(2023, 12, 31),
        include_labels=False,
    )
    
    if df.empty:
        print("ERROR: No data returned")
        return False
    
    print(f"   Feature matrix shape: {df.shape}")
    print(f"   Date range: {df['date'].min()} to {df['date'].max()}")
    
    # Check strategic features
    print("\n2. Checking strategic features...")
    
    strategic_features = {
        # Task 1: Valuation Gravity
        'cape_ratio': 'CAPE Ratio',
        'fed_model_spread': 'Fed Model Spread',
        # Task 2: Liquidity Velocity
        'net_liquidity': 'Net Liquidity',
        'net_liquidity_4w_roc': 'Net Liquidity 4W ROC',
        'fed_balance_sheet': 'Fed Balance Sheet',
        'tga_balance': 'TGA Balance',
        'rrp_balance': 'RRP Balance',
        # Task 3: Volatility Surface
        'vxv_vix_ratio': 'VXV/VIX Ratio',
        'skew_index': 'Skew Index',
    }
    
    all_present = True
    for col, name in strategic_features.items():
        if col in df.columns:
            non_null = df[col].notna().sum()
            pct = (non_null / len(df)) * 100
            print(f"   ✓ {name} ({col}): {non_null:,} values ({pct:.1f}%)")
            
            # Show sample statistics
            if non_null > 0:
                sample = df[col].dropna()
                print(f"      Range: [{sample.min():.2f}, {sample.max():.2f}], Mean: {sample.mean():.2f}")
        else:
            print(f"   ✗ {name} ({col}): NOT FOUND")
            all_present = False
    
    # Check feature completeness
    print("\n3. Feature completeness check...")
    required_core = [
        'move_percentile', 'vix_percentile', 'fed_funds', 'curve_10y2y',
        'cpi_yoy', 'spy_tlt_corr', 'move_vix_ratio', 'vix_acceleration',
    ]
    
    missing_core = [col for col in required_core if col not in df.columns]
    if missing_core:
        print(f"   ✗ Missing core features: {', '.join(missing_core)}")
        all_present = False
    else:
        print(f"   ✓ All core features present")
    
    # Summary
    print("\n" + "=" * 70)
    if all_present:
        print("✓ ALL STRATEGIC FEATURES INTEGRATED SUCCESSFULLY")
    else:
        print("✗ SOME FEATURES MISSING - CHECK INTEGRATION")
    print("=" * 70)
    
    return all_present


if __name__ == "__main__":
    success = test_strategic_features()
    sys.exit(0 if success else 1)

