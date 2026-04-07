"""
Analyze why the agent collapsed to 100% TIGHTENING.

Issues identified:
1. Sharpe Ratio calculation is broken - portfolio volatility calculation is incorrect
2. Sharpe Ratio is too harsh during high volatility periods
3. Regime flip penalty might be too strong
4. Adaptive shaping might not be working correctly
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.true_rl_environment import RegimeAction


def analyze_sharpe_ratio_issue():
    """
    Analyze the Sharpe Ratio calculation issue.
    
    PROBLEM: Portfolio volatility calculation is wrong:
    portfolio_volatility = abs(strategy_return) * spy_volatility * 0.6 + abs(strategy_return) * tlt_volatility * 0.4
    
    This is incorrect because:
    1. It multiplies volatility by the strategy return magnitude, which doesn't make sense
    2. When strategy_return is small, portfolio_volatility becomes very small
    3. When strategy_return is large, portfolio_volatility becomes very large
    4. This creates unstable Sharpe Ratios
    
    CORRECT approach:
    Portfolio volatility should be based on the actual portfolio weights (0.7 bonds, 0.3 stocks for CRISIS, etc.)
    NOT on the strategy return magnitude.
    """
    print("=" * 80)
    print("SHARPE RATIO CALCULATION ANALYSIS")
    print("=" * 80)
    
    print("\nCURRENT (BROKEN) CALCULATION:")
    print("-" * 80)
    print("portfolio_volatility = abs(strategy_return) * spy_volatility * 0.6 +")
    print("                       abs(strategy_return) * tlt_volatility * 0.4")
    print("\nPROBLEMS:")
    print("  1. Multiplies volatility by strategy return magnitude (wrong!)")
    print("  2. When strategy_return is small, volatility becomes tiny")
    print("  3. When strategy_return is large, volatility becomes huge")
    print("  4. Creates unstable Sharpe Ratios")
    
    print("\nCORRECT CALCULATION:")
    print("-" * 80)
    print("For each regime, portfolio weights are fixed:")
    print("  CRISIS: 70% bonds, 30% stocks (hedged)")
    print("  TIGHTENING: 50% short bonds, 20% stocks")
    print("  etc.")
    print("\nPortfolio volatility should be:")
    print("  portfolio_volatility = sqrt(")
    print("    (bond_weight^2 * tlt_volatility^2) +")
    print("    (stock_weight^2 * spy_volatility^2) +")
    print("    (2 * bond_weight * stock_weight * correlation * tlt_volatility * spy_volatility)")
    print("  )")
    
    print("\nSIMPLIFIED APPROACH (for 5-day lookahead):")
    print("-" * 80)
    print("Since we're using 5-day returns, we can use a simpler approach:")
    print("  1. Calculate portfolio return: weighted sum of SPY and TLT returns")
    print("  2. Calculate portfolio volatility: weighted average of volatilities")
    print("  3. Sharpe Ratio = portfolio_return / portfolio_volatility")
    print("  4. Scale appropriately")
    
    print("\nRECOMMENDATION:")
    print("-" * 80)
    print("Option 1: Fix Sharpe Ratio calculation (use correct portfolio volatility)")
    print("Option 2: Use Sortino Ratio (only penalize downside volatility)")
    print("Option 3: Hybrid: Raw returns + volatility penalty (not Sharpe)")
    print("Option 4: Go back to raw returns but with better normalization")


def analyze_regime_flip_penalty():
    """Analyze if regime flip penalty is too strong."""
    print("\n" + "=" * 80)
    print("REGIME FLIP PENALTY ANALYSIS")
    print("=" * 80)
    
    print("\nCURRENT PENALTY:")
    print("-" * 80)
    print("  15 bps = 0.15% = 0.0015")
    print("  Scaled to reward units: 0.0015 * 100 = 0.15")
    print("  Applied every time regime changes")
    
    print("\nISSUE:")
    print("-" * 80)
    print("  If agent tries to explore different regimes, it gets penalized")
    print("  This might prevent exploration and cause collapse to single regime")
    print("  Combined with Sharpe Ratio issues, this could be catastrophic")
    
    print("\nRECOMMENDATION:")
    print("-" * 80)
    print("  Option 1: Reduce penalty to 5 bps (0.05)")
    print("  Option 2: Only penalize rapid flips (< 3 days)")
    print("  Option 3: Remove penalty during early training (curriculum)")
    print("  Option 4: Make penalty adaptive (stronger if > 50% one regime)")


def analyze_adaptive_shaping():
    """Analyze if adaptive shaping is working."""
    print("\n" + "=" * 80)
    print("ADAPTIVE SHAPING ANALYSIS")
    print("=" * 80)
    
    print("\nCURRENT SHAPING:")
    print("-" * 80)
    print("  Penalty: -5.0 if regime > 30% of recent actions")
    print("  Bonus: +5.0 if regime < 5% of recent actions")
    print("  Uses EMA with alpha=0.1")
    
    print("\nISSUE:")
    print("-" * 80)
    print("  If agent starts with TIGHTENING and gets stuck, shaping should penalize")
    print("  But if Sharpe Ratio rewards are much larger, shaping might be ignored")
    print("  EMA might be too slow to react (alpha=0.1)")
    
    print("\nRECOMMENDATION:")
    print("-" * 80)
    print("  Option 1: Increase shaping strength (penalty -10.0, bonus +10.0)")
    print("  Option 2: Faster EMA (alpha=0.3)")
    print("  Option 3: Hard threshold (if > 50%, hard penalty)")
    print("  Option 4: Combine with entropy bonus (stronger diversity reward)")


def main():
    """Main analysis."""
    print("=" * 80)
    print("REWARD COLLAPSE ANALYSIS")
    print("=" * 80)
    print("\nAgent collapsed to 100% TIGHTENING (worse than baseline 86.7%)")
    print("This suggests fundamental issues with reward structure.")
    print("=" * 80)
    
    analyze_sharpe_ratio_issue()
    analyze_regime_flip_penalty()
    analyze_adaptive_shaping()
    
    print("\n" + "=" * 80)
    print("ROOT CAUSE HYPOTHESIS")
    print("=" * 80)
    print("\n1. Sharpe Ratio calculation is fundamentally broken")
    print("   - Portfolio volatility calculation is incorrect")
    print("   - Creates unstable rewards")
    print("   - May favor TIGHTENING due to its specific return/volatility profile")
    print("\n2. Regime flip penalty prevents exploration")
    print("   - Agent gets penalized for trying different regimes")
    print("   - Once stuck in TIGHTENING, can't escape")
    print("\n3. Adaptive shaping too weak")
    print("   - -5.0 penalty might be too small compared to portfolio rewards")
    print("   - EMA too slow to react")
    print("\n4. Stress testing curriculum might not be working")
    print("   - Agent might be seeing more TIGHTENING periods (2022)")
    print("   - Oversampling might reinforce the bias")
    
    print("\n" + "=" * 80)
    print("RECOMMENDED FIXES")
    print("=" * 80)
    print("\n1. FIX Sharpe Ratio calculation (CRITICAL)")
    print("   - Use correct portfolio volatility formula")
    print("   - Or switch to Sortino Ratio (downside only)")
    print("   - Or hybrid: raw returns + volatility penalty")
    print("\n2. REDUCE regime flip penalty")
    print("   - Reduce to 5 bps")
    print("   - Or only penalize rapid flips")
    print("\n3. STRENGTHEN adaptive shaping")
    print("   - Increase penalty to -10.0")
    print("   - Faster EMA (alpha=0.3)")
    print("   - Hard threshold at 50%")
    print("\n4. INCREASE diversity reward weight")
    print("   - From 20% to 30-40%")
    print("   - Make entropy reward stronger")


if __name__ == "__main__":
    main()

