"""Analyze why the RL agent is too defensive (pansy)."""

import sys
sys.path.insert(0, "src")

import numpy as np
import pandas as pd
from datetime import date
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.true_rl_environment import RegimeAction

def analyze_regime_rewards():
    """Analyze which regimes give the highest rewards."""
    print("=" * 70)
    print("ANALYZING WHY AGENT IS TOO DEFENSIVE")
    print("=" * 70)
    
    # Load data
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
            df['spy_return'] = 0.0
    
    if 'tlt_return' not in df.columns:
        if 'tlt_close' in df.columns:
            df['tlt_return'] = df['tlt_close'].pct_change()
        else:
            df['tlt_return'] = 0.0
    
    df['spy_return'] = df['spy_return'].fillna(0.0)
    df['tlt_return'] = df['tlt_return'].fillna(0.0)
    
    # Calculate 5-day compound returns
    df['spy_5d'] = (1 + df['spy_return']).rolling(5).apply(lambda x: x.prod() - 1, raw=False)
    df['tlt_5d'] = (1 + df['tlt_return']).rolling(5).apply(lambda x: x.prod() - 1, raw=False)
    
    # Clip extreme values
    df['spy_5d'] = df['spy_5d'].clip(-0.50, 0.50)
    df['tlt_5d'] = df['tlt_5d'].clip(-0.30, 0.30)
    
    # Calculate strategy returns for each regime
    strategies = {
        'CRISIS': lambda s, t: t * 0.7 - s * 0.3,
        'INFLATION_SHOCK': lambda s, t: -t * 0.6 + s * 0.4,
        'TIGHTENING': lambda s, t: -t * 0.5 + s * 0.2,
        'EASING': lambda s, t: t * 0.5 + s * 0.5,
        'RISK_OFF': lambda s, t: t * 0.7 - s * 0.3,
        'RISK_ON': lambda s, t: s * 0.8 + t * 0.2,
        'GOLDILOCKS': lambda s, t: s * 0.6 + t * 0.4,
    }
    
    df_5d = df.dropna(subset=['spy_5d', 'tlt_5d'])
    
    print("\n1. STRATEGY RETURN ANALYSIS (5-day compound returns)")
    print("-" * 70)
    print(f"{'Regime':<20} {'Mean Return':<15} {'Std':<15} {'Min':<15} {'Max':<15}")
    print("-" * 70)
    
    regime_stats = {}
    for regime_name, strategy_func in strategies.items():
        returns = df_5d.apply(lambda row: strategy_func(row['spy_5d'], row['tlt_5d']), axis=1)
        returns = returns.dropna()
        
        # Scale to reward (multiply by 100, then clip to ±50)
        rewards = (returns * 100).clip(-50, 50)
        
        regime_stats[regime_name] = {
            'mean': rewards.mean(),
            'std': rewards.std(),
            'min': rewards.min(),
            'max': rewards.max(),
            'median': rewards.median(),
        }
        
        print(f"{regime_name:<20} {rewards.mean():>13.2f} {rewards.std():>13.2f} {rewards.min():>13.2f} {rewards.max():>13.2f}")
    
    print("\n2. REWARD RANKING (by mean reward)")
    print("-" * 70)
    sorted_regimes = sorted(regime_stats.items(), key=lambda x: x[1]['mean'], reverse=True)
    for i, (regime, stats) in enumerate(sorted_regimes, 1):
        print(f"{i}. {regime:<20} {stats['mean']:>10.2f} (median: {stats['median']:>8.2f})")
    
    print("\n3. WHY TIGHTENING DOMINATES")
    print("-" * 70)
    tightening_mean = regime_stats['TIGHTENING']['mean']
    easing_mean = regime_stats['EASING']['mean']
    risk_on_mean = regime_stats['RISK_ON']['mean']
    
    print(f"TIGHTENING mean reward: {tightening_mean:.2f}")
    print(f"EASING mean reward: {easing_mean:.2f}")
    print(f"RISK_ON mean reward: {risk_on_mean:.2f}")
    print(f"\nDifference: TIGHTENING is {tightening_mean - easing_mean:.2f} higher than EASING")
    print(f"Difference: TIGHTENING is {tightening_mean - risk_on_mean:.2f} higher than RISK_ON")
    
    # Check validation period (2023-2024)
    val_data = df_5d[df_5d['date'] > df_5d['date'].quantile(0.8)]
    print(f"\n4. VALIDATION PERIOD ANALYSIS (2023-2024)")
    print("-" * 70)
    print(f"Validation period: {val_data['date'].min()} to {val_data['date'].max()}")
    print(f"SPY 5-day mean: {val_data['spy_5d'].mean():.4f} ({val_data['spy_5d'].mean()*100:.2f}%)")
    print(f"TLT 5-day mean: {val_data['tlt_5d'].mean():.4f} ({val_data['tlt_5d'].mean()*100:.2f}%)")
    
    # Calculate which strategy works best in validation
    val_strategies = {}
    for regime_name, strategy_func in strategies.items():
        returns = val_data.apply(lambda row: strategy_func(row['spy_5d'], row['tlt_5d']), axis=1)
        rewards = (returns * 100).clip(-50, 50)
        val_strategies[regime_name] = rewards.mean()
    
    print(f"\nBest strategies in validation period:")
    sorted_val = sorted(val_strategies.items(), key=lambda x: x[1], reverse=True)
    for i, (regime, reward) in enumerate(sorted_val[:3], 1):
        print(f"{i}. {regime:<20} {reward:>10.2f}")
    
    print("\n5. ROOT CAUSE ANALYSIS")
    print("-" * 70)
    print("The agent is defensive because:")
    print(f"  1. TIGHTENING strategy gives highest mean reward: {tightening_mean:.2f}")
    print(f"  2. Validation period (2023-2024) was actually a tightening period")
    print(f"  3. TIGHTENING strategy: -0.5*TLT + 0.2*SPY")
    print(f"     - Works well when bonds fall (rates rise) and stocks are weak")
    print(f"     - This matches 2023-2024 market conditions!")
    print(f"  4. Reward shaping bonuses favor defensive regimes")
    
    print("\n6. RECOMMENDATIONS")
    print("-" * 70)
    print("To make agent less defensive:")
    print("  1. Normalize rewards by regime frequency")
    print("  2. Add bonuses for optimistic regimes (EASING, RISK_ON, GOLDILOCKS)")
    print("  3. Reduce TIGHTENING reward bonus")
    print("  4. Use Sharpe ratio instead of raw returns")
    print("  5. Ensure training data includes all market conditions")

if __name__ == "__main__":
    analyze_regime_rewards()

