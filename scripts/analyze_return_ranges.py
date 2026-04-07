"""Analyze actual SPY and TLT return ranges to validate portfolio construction."""

import sys
sys.path.insert(0, "src")

from datetime import date
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
import pandas as pd
import numpy as np

def main():
    print("Analyzing SPY and TLT return ranges...")
    
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    df = pipeline.build_feature_matrix(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 27),
        include_labels=False,
    )
    
    if df is None or len(df) == 0:
        print("ERROR: No data")
        return
    
    # Ensure returns exist
    if 'spy_return' not in df.columns:
        if 'spy_close' in df.columns:
            df['spy_return'] = df['spy_close'].pct_change()
        else:
            print("ERROR: No SPY returns")
            return
    
    if 'tlt_return' not in df.columns:
        if 'tlt_close' in df.columns:
            df['tlt_return'] = df['tlt_close'].pct_change()
        else:
            print("ERROR: No TLT returns")
            return
    
    df = df.dropna(subset=['spy_return', 'tlt_return'])
    
    print(f"\nSingle Day Returns:")
    print(f"  SPY: min={df['spy_return'].min():.2%}, max={df['spy_return'].max():.2%}, std={df['spy_return'].std():.2%}")
    print(f"  TLT: min={df['tlt_return'].min():.2%}, max={df['tlt_return'].max():.2%}, std={df['tlt_return'].std():.2%}")
    
    # Calculate 5-day rolling returns (compound)
    df['spy_5d_compound'] = (1 + df['spy_return']).rolling(5).apply(lambda x: x.prod() - 1, raw=False)
    df['tlt_5d_compound'] = (1 + df['tlt_return']).rolling(5).apply(lambda x: x.prod() - 1, raw=False)
    
    # Calculate 5-day simple sum (current method)
    df['spy_5d_sum'] = df['spy_return'].rolling(5).sum()
    df['tlt_5d_sum'] = df['tlt_return'].rolling(5).sum()
    
    df_5d = df.dropna(subset=['spy_5d_compound', 'tlt_5d_compound'])
    
    print(f"\n5-Day Returns (Compound):")
    print(f"  SPY: min={df_5d['spy_5d_compound'].min():.2%}, max={df_5d['spy_5d_compound'].max():.2%}, std={df_5d['spy_5d_compound'].std():.2%}")
    print(f"  TLT: min={df_5d['tlt_5d_compound'].min():.2%}, max={df_5d['tlt_5d_compound'].max():.2%}, std={df_5d['tlt_5d_compound'].std():.2%}")
    
    print(f"\n5-Day Returns (Simple Sum - CURRENT METHOD):")
    print(f"  SPY: min={df_5d['spy_5d_sum'].min():.2%}, max={df_5d['spy_5d_sum'].max():.2%}, std={df_5d['spy_5d_sum'].std():.2%}")
    print(f"  TLT: min={df_5d['tlt_5d_sum'].min():.2%}, max={df_5d['tlt_5d_sum'].max():.2%}, std={df_5d['tlt_5d_sum'].std():.2%}")
    
    # Check extreme cases
    print(f"\nExtreme Cases:")
    worst_spy = df_5d['spy_5d_compound'].min()
    worst_tlt = df_5d['tlt_5d_compound'].min()
    best_spy = df_5d['spy_5d_compound'].max()
    best_tlt = df_5d['tlt_5d_compound'].max()
    
    print(f"  Worst 5-day SPY: {worst_spy:.2%}")
    print(f"  Worst 5-day TLT: {worst_tlt:.2%}")
    print(f"  Best 5-day SPY: {best_spy:.2%}")
    print(f"  Best 5-day TLT: {best_tlt:.2%}")
    
    # Calculate reward ranges with current method
    print(f"\nReward Ranges (Current Method - Simple Sum * 10):")
    print(f"  RISK_ON (0.8 SPY + 0.2 TLT):")
    risk_on_worst = (worst_spy * 0.8 + worst_tlt * 0.2) * 10
    risk_on_best = (best_spy * 0.8 + best_tlt * 0.2) * 10
    print(f"    Worst: {risk_on_worst:.2f}, Best: {risk_on_best:.2f}")
    
    print(f"  CRISIS (0.7 TLT - 0.3 SPY):")
    crisis_worst = (worst_tlt * 0.7 - worst_spy * 0.3) * 10
    crisis_best = (best_tlt * 0.7 - best_spy * 0.3) * 10
    print(f"    Worst: {crisis_worst:.2f}, Best: {crisis_best:.2f}")
    
    # Check if we should use compound returns
    print(f"\nRecommendation:")
    if abs(worst_spy) > 0.20 or abs(best_spy) > 0.20:
        print("  [WARNING] Large 5-day moves detected. Should use COMPOUND returns.")
    else:
        print("  [OK] Moves are reasonable. Simple sum is acceptable for small moves.")
    
    print(f"\nDifference between compound and sum:")
    diff_spy = abs(df_5d['spy_5d_compound'] - df_5d['spy_5d_sum']).max()
    diff_tlt = abs(df_5d['tlt_5d_compound'] - df_5d['tlt_5d_sum']).max()
    print(f"  SPY max difference: {diff_spy:.4%}")
    print(f"  TLT max difference: {diff_tlt:.4%}")

if __name__ == "__main__":
    main()

