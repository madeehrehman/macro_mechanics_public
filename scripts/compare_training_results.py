"""Compare original vs improved training results."""

import json
from pathlib import Path

# Load results
orig_path = Path("data/rl_training/models/ppo/evaluation_results.json")
improved_path = Path("data/rl_training/models/ppo_improved/evaluation_results.json")

orig = json.load(open(orig_path))
improved = json.load(open(improved_path))

# Handle nested structure in original
if "evaluation" in orig:
    orig_eval = orig["evaluation"]
else:
    orig_eval = orig

print("=" * 70)
print("TRAINING RESULTS COMPARISON")
print("=" * 70)

print("\n1. PERFORMANCE METRICS")
print("-" * 70)
print(f"{'Metric':<25} {'Original':<20} {'Improved':<20} {'Change':<15}")
print("-" * 70)
print(f"{'Mean Reward':<25} {orig_eval['mean_reward']:>18.2f} {improved['mean_reward']:>18.2f} {improved['mean_reward'] - orig_eval['mean_reward']:>+13.2f}")
print(f"{'Std Reward':<25} {orig_eval['std_reward']:>18.2f} {improved['std_reward']:>18.2f} {improved['std_reward'] - orig_eval['std_reward']:>+13.2f}")
print(f"{'Min Reward':<25} {orig_eval['min_reward']:>18.2f} {improved['min_reward']:>18.2f} {improved['min_reward'] - orig_eval['min_reward']:>+13.2f}")
print(f"{'Max Reward':<25} {orig_eval['max_reward']:>18.2f} {improved['max_reward']:>18.2f} {improved['max_reward'] - orig_eval['max_reward']:>+13.2f}")
print(f"{'Mean Episode Length':<25} {orig_eval['mean_length']:>18.1f} {improved['mean_length']:>18.1f} {improved['mean_length'] - orig_eval['mean_length']:>+13.1f}")

print("\n2. REGIME DIVERSITY")
print("-" * 70)
orig_regimes = sum(1 for v in orig_eval['action_distribution'].values() if v > 0)
improved_regimes = sum(1 for v in improved['action_distribution'].values() if v > 0)
print(f"Regimes Predicted: {orig_regimes}/7 -> {improved_regimes}/7 ({'+' if improved_regimes > orig_regimes else ''}{improved_regimes - orig_regimes})")

print("\n3. ACTION DISTRIBUTION")
print("-" * 70)
print(f"{'Regime':<20} {'Original %':<15} {'Improved %':<15} {'Change':<15}")
print("-" * 70)

for regime in ['CRISIS', 'INFLATION_SHOCK', 'TIGHTENING', 'EASING', 'RISK_OFF', 'RISK_ON', 'GOLDILOCKS']:
    orig_pct = orig_eval['action_percentages'].get(regime, 0.0)
    improved_pct = improved['action_percentages'].get(regime, 0.0)
    change = improved_pct - orig_pct
    marker = "[NEW]" if improved_pct > 0 and orig_pct == 0 else ""
    print(f"{regime:<20} {orig_pct:>13.1f}% {improved_pct:>13.1f}% {change:>+13.1f}% {marker}")

print("\n4. KEY IMPROVEMENTS")
print("-" * 70)
if improved_regimes > orig_regimes:
    print(f"[SUCCESS] Regime diversity increased: {orig_regimes} -> {improved_regimes} regimes")
if improved['action_distribution'].get('CRISIS', 0) > 0:
    print(f"[SUCCESS] CRISIS regime now predicted: {improved['action_distribution']['CRISIS']} times ({improved['action_percentages']['CRISIS']:.1f}%)")
if improved['action_distribution'].get('TIGHTENING', 0) > 0:
    print(f"[SUCCESS] TIGHTENING regime now predicted: {improved['action_distribution']['TIGHTENING']} times ({improved['action_percentages']['TIGHTENING']:.1f}%)")

print("\n5. CONCERNS")
print("-" * 70)
if improved['std_reward'] > orig_eval['std_reward']:
    print(f"[WARNING] Higher reward variance: {improved['std_reward']:.2f} vs {orig_eval['std_reward']:.2f}")
if improved_regimes < 5:
    print(f"[WARNING] Still missing {7 - improved_regimes} regimes (target: 5-7)")
if improved['action_distribution'].get('TIGHTENING', 0) > 4000:
    print(f"[WARNING] TIGHTENING over-represented: {improved['action_percentages']['TIGHTENING']:.1f}% (may indicate reward bias)")

print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)
print(f"Reward: {orig_eval['mean_reward']:.2f} -> {improved['mean_reward']:.2f} ({'+' if improved['mean_reward'] > orig_eval['mean_reward'] else ''}{improved['mean_reward'] - orig_eval['mean_reward']:.2f})")
print(f"Diversity: {orig_regimes} -> {improved_regimes} regimes")
print(f"Training: 100k -> 500k timesteps (5x longer)")

