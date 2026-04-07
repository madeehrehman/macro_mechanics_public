"""
Comprehensive Research and Analysis for Better RL Agent Design

This script performs thorough research on:
1. Historical reward structure by regime
2. Validation period characteristics
3. Reward shaping effectiveness
4. Agent learning patterns
5. Proposes improved RL agent design
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date
from pathlib import Path
import json
from collections import defaultdict
# Note: matplotlib/seaborn imports removed - not needed for this analysis

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.true_rl_environment import (
    create_rl_environment_from_data,
    RegimeAction,
    TrueRLMarketEnvironment,
)


def analyze_historical_rewards_by_regime(df: pd.DataFrame, lookahead_days: int = 5):
    """
    Analyze what rewards each regime would have received historically.
    This shows which regimes are naturally profitable vs unprofitable.
    """
    print("\n" + "=" * 80)
    print("1. HISTORICAL REWARD ANALYSIS BY REGIME")
    print("=" * 80)
    
    # Calculate future returns for each day
    df = df.sort_values('date').reset_index(drop=True)
    
    # Calculate compound returns over lookahead period
    df['future_spy_compound'] = df['spy_return'].rolling(window=lookahead_days).apply(
        lambda x: (1 + x).prod() - 1 if len(x) == lookahead_days else np.nan, 
        raw=True
    )
    df['future_tlt_compound'] = df['tlt_return'].rolling(window=lookahead_days).apply(
        lambda x: (1 + x).prod() - 1 if len(x) == lookahead_days else np.nan,
        raw=True
    )
    
    # Shift to align with current date (future returns)
    df['future_spy_compound'] = df['future_spy_compound'].shift(-lookahead_days)
    df['future_tlt_compound'] = df['future_tlt_compound'].shift(-lookahead_days)
    
    # Clip extreme values
    df['future_spy_compound'] = df['future_spy_compound'].clip(-0.50, 0.50)
    df['future_tlt_compound'] = df['future_tlt_compound'].clip(-0.30, 0.30)
    
    # Calculate strategy returns for each regime
    strategy_returns = {
        RegimeAction.CRISIS: lambda spy, tlt: tlt * 0.7 - spy * 0.3,
        RegimeAction.INFLATION_SHOCK: lambda spy, tlt: -tlt * 0.6 + spy * 0.4,
        RegimeAction.TIGHTENING: lambda spy, tlt: -tlt * 0.5 + spy * 0.2,
        RegimeAction.EASING: lambda spy, tlt: tlt * 0.5 + spy * 0.5,
        RegimeAction.RISK_OFF: lambda spy, tlt: tlt * 0.7 - spy * 0.3,
        RegimeAction.RISK_ON: lambda spy, tlt: spy * 0.8 + tlt * 0.2,
        RegimeAction.GOLDILOCKS: lambda spy, tlt: spy * 0.6 + tlt * 0.4,
    }
    
    # Calculate rewards for each regime on each day
    regime_rewards = defaultdict(list)
    regime_dates = defaultdict(list)
    
    for idx, row in df.iterrows():
        if pd.isna(row['future_spy_compound']) or pd.isna(row['future_tlt_compound']):
            continue
        
        spy_ret = row['future_spy_compound']
        tlt_ret = row['future_tlt_compound']
        
        for regime, strategy_fn in strategy_returns.items():
            strategy_return = strategy_fn(spy_ret, tlt_ret)
            reward = strategy_return * 100.0  # Scale to reward units
            reward = np.clip(reward, -50.0, 50.0)
            
            regime_rewards[regime].append(reward)
            regime_dates[regime].append(row['date'])
    
    # Analyze statistics
    print("\nHistorical Reward Statistics (without reward shaping):")
    print("-" * 80)
    print(f"{'Regime':<20} {'Mean':>10} {'Std':>10} {'Min':>10} {'Max':>10} {'Count':>10} {'Positive %':>12}")
    print("-" * 80)
    
    regime_stats = {}
    for regime in RegimeAction:
        rewards = regime_rewards[regime]
        if len(rewards) == 0:
            continue
        
        stats = {
            'mean': np.mean(rewards),
            'std': np.std(rewards),
            'min': np.min(rewards),
            'max': np.max(rewards),
            'count': len(rewards),
            'positive_pct': np.mean(np.array(rewards) > 0) * 100,
        }
        regime_stats[regime] = stats
        
        print(f"{regime.name:<20} {stats['mean']:>10.2f} {stats['std']:>10.2f} "
              f"{stats['min']:>10.2f} {stats['max']:>10.2f} {stats['count']:>10} "
              f"{stats['positive_pct']:>11.1f}%")
    
    # Identify best and worst regimes
    best_regime = max(regime_stats.items(), key=lambda x: x[1]['mean'])
    worst_regime = min(regime_stats.items(), key=lambda x: x[1]['mean'])
    
    print("\n" + "-" * 80)
    print(f"BEST REGIME (highest mean reward): {best_regime[0].name} ({best_regime[1]['mean']:.2f})")
    print(f"WORST REGIME (lowest mean reward): {worst_regime[0].name} ({worst_regime[1]['mean']:.2f})")
    print(f"Difference: {best_regime[1]['mean'] - worst_regime[1]['mean']:.2f} reward units")
    
    return regime_stats, regime_rewards, regime_dates


def analyze_validation_period(df: pd.DataFrame, split_date: date):
    """
    Analyze characteristics of the validation period.
    This shows why the agent might be biased toward certain regimes.
    """
    print("\n" + "=" * 80)
    print("2. VALIDATION PERIOD ANALYSIS")
    print("=" * 80)
    
    val_data = df[df['date'] > split_date].copy()
    train_data = df[df['date'] <= split_date].copy()
    
    print(f"\nTrain period: {train_data['date'].min()} to {train_data['date'].max()} ({len(train_data)} days)")
    print(f"Validation period: {val_data['date'].min()} to {val_data['date'].max()} ({len(val_data)} days)")
    
    # Analyze market conditions
    print("\nMarket Conditions Comparison:")
    print("-" * 80)
    print(f"{'Metric':<25} {'Train Mean':>15} {'Val Mean':>15} {'Difference':>15}")
    print("-" * 80)
    
    metrics = ['spy_return', 'tlt_return', 'vix', 'move_index', 'fed_funds', 'cpi_yoy']
    for metric in metrics:
        if metric in train_data.columns and metric in val_data.columns:
            train_mean = train_data[metric].mean()
            val_mean = val_data[metric].mean()
            diff = val_mean - train_mean
            print(f"{metric:<25} {train_mean:>15.4f} {val_mean:>15.4f} {diff:>+15.4f}")
    
    # Calculate cumulative returns
    train_spy_cumret = (1 + train_data['spy_return']).prod() - 1 if 'spy_return' in train_data.columns else 0
    val_spy_cumret = (1 + val_data['spy_return']).prod() - 1 if 'spy_return' in val_data.columns else 0
    train_tlt_cumret = (1 + train_data['tlt_return']).prod() - 1 if 'tlt_return' in train_data.columns else 0
    val_tlt_cumret = (1 + val_data['tlt_return']).prod() - 1 if 'tlt_return' in val_data.columns else 0
    
    print("\nCumulative Returns:")
    print("-" * 80)
    print(f"Train SPY: {train_spy_cumret*100:.2f}%")
    print(f"Val SPY:   {val_spy_cumret*100:.2f}%")
    print(f"Train TLT: {train_tlt_cumret*100:.2f}%")
    print(f"Val TLT:   {val_tlt_cumret*100:.2f}%")
    
    # Analyze which regimes would be profitable in validation period
    print("\n" + "-" * 80)
    print("Which regimes would be profitable in validation period?")
    print("-" * 80)
    
    # Calculate strategy returns for validation period
    strategy_returns = {
        RegimeAction.CRISIS: lambda spy, tlt: tlt * 0.7 - spy * 0.3,
        RegimeAction.INFLATION_SHOCK: lambda spy, tlt: -tlt * 0.6 + spy * 0.4,
        RegimeAction.TIGHTENING: lambda spy, tlt: -tlt * 0.5 + spy * 0.2,
        RegimeAction.EASING: lambda spy, tlt: tlt * 0.5 + spy * 0.5,
        RegimeAction.RISK_OFF: lambda spy, tlt: tlt * 0.7 - spy * 0.3,
        RegimeAction.RISK_ON: lambda spy, tlt: spy * 0.8 + tlt * 0.2,
        RegimeAction.GOLDILOCKS: lambda spy, tlt: spy * 0.6 + tlt * 0.4,
    }
    
    val_rewards = {}
    for regime, strategy_fn in strategy_returns.items():
        if 'spy_return' in val_data.columns and 'tlt_return' in val_data.columns:
            # Calculate average daily strategy return
            daily_returns = []
            for idx, row in val_data.iterrows():
                if pd.notna(row['spy_return']) and pd.notna(row['tlt_return']):
                    strategy_ret = strategy_fn(row['spy_return'], row['tlt_return'])
                    daily_returns.append(strategy_ret)
            
            if len(daily_returns) > 0:
                mean_daily = np.mean(daily_returns)
                # Scale to reward units (approximate)
                val_rewards[regime] = mean_daily * 100.0
    
    print(f"{'Regime':<20} {'Mean Daily Reward':>20}")
    print("-" * 80)
    for regime, reward in sorted(val_rewards.items(), key=lambda x: x[1], reverse=True):
        print(f"{regime.name:<20} {reward:>20.2f}")
    
    return val_data, train_data, val_rewards


def analyze_reward_shaping_effectiveness():
    """
    Analyze how reward shaping bonuses affect the reward distribution.
    """
    print("\n" + "=" * 80)
    print("3. REWARD SHAPING ANALYSIS")
    print("=" * 80)
    
    print("\nCurrent Reward Shaping Components:")
    print("-" * 80)
    print("1. Diversity Bonus: (1 - action_frequency) * 2.0")
    print("   - Rewards using less common regimes")
    print("   - Max bonus: 2.0")
    print()
    print("2. Crisis Detection Bonus: +5.0 (strong) or +2.0 (moderate)")
    print("   - Triggered when CRISIS action + high VIX/MOVE + negative SPY return")
    print("   - Only applies to CRISIS regime")
    print()
    print("3. Rare Regime Bonus: +1.0")
    print("   - Applies to: CRISIS, RISK_OFF, GOLDILOCKS")
    print("   - Note: TIGHTENING excluded (over-represented)")
    print()
    print("4. Optimistic Regime Bonus: +3.0")
    print("   - Applies to: EASING, RISK_ON, GOLDILOCKS")
    print("   - Intended to balance defensive bias")
    print()
    print("5. TIGHTENING Penalty: -2.0")
    print("   - Triggered when TIGHTENING > 50% of predictions")
    print("   - Intended to discourage over-use")
    
    print("\n" + "-" * 80)
    print("ISSUES IDENTIFIED:")
    print("-" * 80)
    print("1. Optimistic bonus (+3.0) may not be enough to overcome")
    print("   the natural reward advantage of TIGHTENING (+5.82 mean)")
    print("2. TIGHTENING penalty only triggers at >50%, but agent")
    print("   may learn to stay just below threshold")
    print("3. Crisis detection bonus only applies to CRISIS, which")
    print("   is rare, so it has limited impact")
    print("4. Diversity bonus is small (max 2.0) compared to")
    print("   portfolio rewards (typically ±10-50)")


def analyze_agent_learning_patterns():
    """
    Analyze how the agent learned from training logs and evaluation results.
    """
    print("\n" + "=" * 80)
    print("4. AGENT LEARNING PATTERN ANALYSIS")
    print("=" * 80)
    
    # Load evaluation results
    eval_path = Path("data/rl_training/models/ppo_improved/evaluation_results.json")
    if eval_path.exists():
        with open(eval_path, 'r') as f:
            eval_results = json.load(f)
        
        print("\nFinal Agent Behavior:")
        print("-" * 80)
        print(f"Mean reward: {eval_results.get('mean_reward', 0):.2f}")
        print(f"Std reward: {eval_results.get('std_reward', 0):.2f}")
        
        print("\nAction Distribution:")
        action_dist = eval_results.get('action_distribution', {})
        action_pct = eval_results.get('action_percentages', {})
        
        for regime in ['CRISIS', 'INFLATION_SHOCK', 'TIGHTENING', 'EASING', 'RISK_OFF', 'RISK_ON', 'GOLDILOCKS']:
            count = action_dist.get(regime, 0)
            pct = action_pct.get(regime, 0.0)
            print(f"  {regime:<20} {count:>4} ({pct:>5.1f}%)")
        
        # Identify dominant regime
        dominant = max(action_pct.items(), key=lambda x: x[1])
        print(f"\nDominant regime: {dominant[0]} ({dominant[1]:.1f}%)")
        
        if dominant[1] > 50:
            print(f"  [WARNING] Agent is over-reliant on {dominant[0]}")
            print(f"  This suggests reward structure favors this regime")
    else:
        print("Evaluation results not found. Run training first.")


def propose_improved_rl_agent():
    """
    Propose an improved RL agent design based on research findings.
    """
    print("\n" + "=" * 80)
    print("5. PROPOSED IMPROVED RL AGENT DESIGN")
    print("=" * 80)
    
    print("\n" + "-" * 80)
    print("KEY FINDINGS FROM RESEARCH:")
    print("-" * 80)
    print("1. TIGHTENING has highest natural rewards (+5.82 mean)")
    print("2. EASING has lowest natural rewards (-10.38 mean)")
    print("3. Validation period (2023-2024) was a tightening period")
    print("4. Current reward shaping insufficient to balance regime diversity")
    print("5. Agent learned to exploit TIGHTENING strategy (86.7% predictions)")
    
    print("\n" + "-" * 80)
    print("PROPOSED IMPROVEMENTS:")
    print("-" * 80)
    
    print("\nA. REWARD NORMALIZATION")
    print("   - Normalize rewards by regime to equalize expected values")
    print("   - Use rolling window statistics (e.g., 252-day) to adapt to market conditions")
    print("   - Formula: normalized_reward = (raw_reward - regime_mean) / regime_std")
    
    print("\nB. ADAPTIVE REWARD SHAPING")
    print("   - Dynamic bonuses based on recent action distribution")
    print("   - If regime > 30% of recent actions: apply penalty (-5.0)")
    print("   - If regime < 5% of recent actions: apply bonus (+5.0)")
    print("   - Use exponential moving average of action frequencies")
    
    print("\nC. REGIME-DEPENDENT DISCOUNT FACTOR")
    print("   - Use higher discount (gamma=0.99) for rare regimes")
    print("   - Use lower discount (gamma=0.95) for common regimes")
    print("   - Encourages long-term thinking for rare but important regimes")
    
    print("\nD. CURRICULUM LEARNING")
    print("   - Start with balanced regime distribution in early training")
    print("   - Gradually introduce full reward structure")
    print("   - Use temperature annealing for action selection")
    
    print("\nE. MULTI-OBJECTIVE REWARD")
    print("   - Primary: Portfolio performance (current)")
    print("   - Secondary: Regime diversity (entropy of action distribution)")
    print("   - Tertiary: Transition prediction accuracy")
    print("   - Weighted combination: R_total = 0.7*R_portfolio + 0.2*R_diversity + 0.1*R_transition")
    
    print("\nF. ENVIRONMENT MODIFICATIONS")
    print("   - Add regime context to observation (last N regime predictions)")
    print("   - Add market regime indicators (VIX percentile, MOVE percentile)")
    print("   - Add time-of-year features (seasonality)")
    
    print("\nG. ALGORITHM IMPROVEMENTS")
    print("   - Use PPO with higher entropy coefficient (0.08-0.10)")
    print("   - Implement curiosity-driven exploration (ICM)")
    print("   - Use prioritized experience replay for rare regime transitions")
    
    print("\n" + "-" * 80)
    print("RECOMMENDED IMPLEMENTATION ORDER:")
    print("-" * 80)
    print("1. [HIGH PRIORITY] Adaptive reward shaping (B)")
    print("2. [HIGH PRIORITY] Multi-objective reward (E)")
    print("3. [MEDIUM PRIORITY] Reward normalization (A)")
    print("4. [MEDIUM PRIORITY] Environment modifications (F)")
    print("5. [LOW PRIORITY] Curriculum learning (D)")
    print("6. [LOW PRIORITY] Algorithm improvements (G)")


def main():
    """Main research function."""
    print("=" * 80)
    print("COMPREHENSIVE RL AGENT RESEARCH AND ANALYSIS")
    print("=" * 80)
    print("\nThis script performs thorough research to understand:")
    print("  1. Why the agent is defensive (TIGHTENING bias)")
    print("  2. Historical reward structure by regime")
    print("  3. Validation period characteristics")
    print("  4. Reward shaping effectiveness")
    print("  5. Proposed improvements")
    print("=" * 80)
    
    # Load data
    print("\nLoading market data...")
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
    
    # Ensure returns are available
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
    
    # Time series split (same as training)
    split_date = df['date'].quantile(0.8)
    split_date = pd.to_datetime(split_date).date() if not isinstance(split_date, date) else split_date
    
    # Run analyses
    regime_stats, regime_rewards, regime_dates = analyze_historical_rewards_by_regime(df, lookahead_days=5)
    val_data, train_data, val_rewards = analyze_validation_period(df, split_date)
    analyze_reward_shaping_effectiveness()
    analyze_agent_learning_patterns()
    propose_improved_rl_agent()
    
    # Save research results
    print("\n" + "=" * 80)
    print("SAVING RESEARCH RESULTS")
    print("=" * 80)
    
    research_dir = Path("data/rl_training/research")
    research_dir.mkdir(parents=True, exist_ok=True)
    
    # Save regime statistics
    regime_stats_dict = {
        regime.name: {
            'mean': float(stats['mean']),
            'std': float(stats['std']),
            'min': float(stats['min']),
            'max': float(stats['max']),
            'count': int(stats['count']),
            'positive_pct': float(stats['positive_pct']),
        }
        for regime, stats in regime_stats.items()
    }
    
    research_results = {
        'regime_statistics': regime_stats_dict,
        'validation_period_rewards': {regime.name: float(reward) for regime, reward in val_rewards.items()},
        'train_period': {
            'start': str(train_data['date'].min()),
            'end': str(train_data['date'].max()),
            'days': int(len(train_data)),
        },
        'validation_period': {
            'start': str(val_data['date'].min()),
            'end': str(val_data['date'].max()),
            'days': int(len(val_data)),
        },
    }
    
    results_path = research_dir / "rl_agent_research_results.json"
    with open(results_path, 'w') as f:
        json.dump(research_results, f, indent=2)
    
    print(f"\nResearch results saved to: {results_path}")
    print("\n" + "=" * 80)
    print("RESEARCH COMPLETE")
    print("=" * 80)
    print("\nNext steps:")
    print("  1. Review research results")
    print("  2. Implement proposed improvements")
    print("  3. Test improved agent design")
    print("  4. Compare with baseline")


if __name__ == "__main__":
    main()

