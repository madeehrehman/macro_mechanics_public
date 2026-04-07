"""
Regime Entropy Report Generator

MACRO LOGIC: Entropy measures the diversity of regime predictions.
High entropy = diverse predictions = crisis-aware agent
Low entropy = concentrated predictions = defensive bias

Outputs:
- Regime distribution (counts and percentages)
- Entropy metric (0-1, higher is better)
- Comparison with uniform distribution (ideal)
- Tail-risk regime coverage (CRISIS, TIGHTENING, INFLATION_SHOCK)
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
import math
from pathlib import Path
import json
from collections import Counter

sys.path.insert(0, "src")
from macro_mechanics.wealth_effect.true_rl_environment import RegimeAction


def calculate_entropy(distribution: dict) -> float:
    """
    Calculate Shannon entropy of regime distribution.
    
    MACRO LOGIC: Entropy measures prediction diversity.
    - High entropy (close to log(7)) = diverse, crisis-aware
    - Low entropy = concentrated, defensive bias
    """
    total = sum(distribution.values())
    if total == 0:
        return 0.0
    
    entropy = 0.0
    for count in distribution.values():
        if count > 0:
            p = count / total
            entropy -= p * math.log(p)
    
    return entropy


def calculate_normalized_entropy(distribution: dict) -> float:
    """
    Calculate normalized entropy (0-1 scale).
    
    Max entropy = log(7) for uniform distribution across 7 regimes.
    """
    entropy = calculate_entropy(distribution)
    max_entropy = math.log(7)  # 7 regimes
    return entropy / max_entropy if max_entropy > 0 else 0.0


def generate_regime_entropy_report(
    action_distribution: dict,
    action_percentages: dict,
    output_path: Path = None,
) -> dict:
    """
    Generate comprehensive regime entropy report.
    
    Args:
        action_distribution: Dict mapping regime names to counts
        e.g., {'CRISIS': 100, 'TIGHTENING': 500, ...}
        action_percentages: Dict mapping regime names to percentages
        e.g., {'CRISIS': 5.0, 'TIGHTENING': 25.0, ...}
        output_path: Optional path to save report JSON
    
    Returns:
        Dictionary with report metrics
    """
    print("=" * 80)
    print("REGIME ENTROPY REPORT")
    print("=" * 80)
    
    # Calculate entropy metrics
    entropy = calculate_entropy(action_distribution)
    normalized_entropy = calculate_normalized_entropy(action_distribution)
    max_entropy = math.log(7)
    
    print(f"\n1. ENTROPY METRICS")
    print("-" * 80)
    print(f"  Shannon Entropy: {entropy:.4f} (max: {max_entropy:.4f})")
    print(f"  Normalized Entropy: {normalized_entropy:.4f} (0-1 scale)")
    print(f"  Entropy Ratio: {normalized_entropy*100:.1f}% of maximum")
    
    # Interpret entropy
    if normalized_entropy >= 0.9:
        interpretation = "EXCELLENT - Highly diverse, crisis-aware"
    elif normalized_entropy >= 0.7:
        interpretation = "GOOD - Diverse predictions"
    elif normalized_entropy >= 0.5:
        interpretation = "MODERATE - Some diversity"
    elif normalized_entropy >= 0.3:
        interpretation = "POOR - Concentrated predictions"
    else:
        interpretation = "VERY POOR - Severe defensive bias"
    
    print(f"  Interpretation: {interpretation}")
    
    # Regime distribution
    print(f"\n2. REGIME DISTRIBUTION")
    print("-" * 80)
    print(f"{'Regime':<20} {'Count':>10} {'Percentage':>12} {'Status':<20}")
    print("-" * 80)
    
    # Sort by count (descending)
    sorted_regimes = sorted(action_distribution.items(), key=lambda x: x[1], reverse=True)
    
    for regime, count in sorted_regimes:
        pct = action_percentages.get(regime, 0.0)
        
        # Status indicators
        if regime in ['CRISIS', 'TIGHTENING', 'INFLATION_SHOCK']:
            if pct > 0:
                status = "TAIL-RISK (covered)"
            else:
                status = "TAIL-RISK (missing!)"
        elif pct > 30:
            status = "OVER-REPRESENTED"
        elif pct < 5:
            status = "UNDER-REPRESENTED"
        else:
            status = "BALANCED"
        
        print(f"{regime:<20} {count:>10} {pct:>11.1f}% {status:<20}")
    
    # Tail-risk coverage
    print(f"\n3. TAIL-RISK REGIME COVERAGE")
    print("-" * 80)
    tail_risk_regimes = ['CRISIS', 'TIGHTENING', 'INFLATION_SHOCK']
    tail_risk_coverage = {}
    
    for regime in tail_risk_regimes:
        count = action_distribution.get(regime, 0)
        pct = action_percentages.get(regime, 0.0)
        tail_risk_coverage[regime] = {
            'count': count,
            'percentage': pct,
            'covered': count > 0,
        }
        
        status = "COVERED" if count > 0 else "MISSING"
        print(f"  {regime:<20} {count:>4} ({pct:>5.1f}%) - {status}")
    
    # Coverage score
    covered_count = sum(1 for r in tail_risk_regimes if tail_risk_coverage[r]['covered'])
    coverage_score = covered_count / len(tail_risk_regimes)
    
    print(f"\n  Tail-Risk Coverage: {covered_count}/{len(tail_risk_regimes)} regimes ({coverage_score*100:.0f}%)")
    
    # Dominant regime analysis
    print(f"\n4. DOMINANT REGIME ANALYSIS")
    print("-" * 80)
    if sorted_regimes:
        dominant_regime, dominant_count = sorted_regimes[0]
        dominant_pct = action_percentages.get(dominant_regime, 0.0)
        total_count = sum(action_distribution.values())
        
        print(f"  Dominant Regime: {dominant_regime}")
        print(f"  Dominance: {dominant_pct:.1f}% ({dominant_count}/{total_count})")
        
        if dominant_pct > 50:
            print(f"  [WARNING] Severe concentration - {dominant_regime} > 50%")
        elif dominant_pct > 30:
            print(f"  [CAUTION] Moderate concentration - {dominant_regime} > 30%")
        else:
            print(f"  [OK] Reasonable distribution - {dominant_regime} <= 30%")
    
    # Comparison with uniform distribution
    print(f"\n5. COMPARISON WITH UNIFORM DISTRIBUTION")
    print("-" * 80)
    total_count = sum(action_distribution.values())
    uniform_count = total_count / 7.0  # Ideal: equal distribution
    uniform_pct = 100.0 / 7.0  # ~14.3% per regime
    
    print(f"  Ideal (uniform): {uniform_count:.1f} per regime (~{uniform_pct:.1f}%)")
    print(f"  Actual distribution:")
    
    deviations = {}
    for regime in RegimeAction:
        regime_name = regime.name
        actual_count = action_distribution.get(regime_name, 0)
        actual_pct = action_percentages.get(regime_name, 0.0)
        deviation = actual_pct - uniform_pct
        deviations[regime_name] = deviation
        
        if abs(deviation) > 10:
            marker = "***" if deviation > 0 else "---"
        else:
            marker = ""
        
        print(f"    {regime_name:<20} {actual_pct:>5.1f}% (deviation: {deviation:>+6.1f}%) {marker}")
    
    # Compile report
    report = {
        "entropy_metrics": {
            "shannon_entropy": float(entropy),
            "max_entropy": float(max_entropy),
            "normalized_entropy": float(normalized_entropy),
            "entropy_ratio": float(normalized_entropy * 100),
            "interpretation": interpretation,
        },
        "regime_distribution": {
            regime: {
                "count": int(count),
                "percentage": float(action_percentages.get(regime, 0.0)),
            }
            for regime, count in action_distribution.items()
        },
        "tail_risk_coverage": tail_risk_coverage,
        "coverage_score": float(coverage_score),
        "dominant_regime": {
            "name": dominant_regime if sorted_regimes else None,
            "count": int(dominant_count) if sorted_regimes else 0,
            "percentage": float(dominant_pct) if sorted_regimes else 0.0,
        },
        "uniform_comparison": {
            "ideal_count_per_regime": float(uniform_count),
            "ideal_percentage": float(uniform_pct),
            "deviations": {k: float(v) for k, v in deviations.items()},
        },
    }
    
    # Save report
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w') as f:
            json.dump(report, f, indent=2)
        print(f"\n6. REPORT SAVED")
        print("-" * 80)
        print(f"  Saved to: {output_path}")
    
    print("\n" + "=" * 80)
    print("REPORT COMPLETE")
    print("=" * 80)
    
    return report


def main():
    """Generate regime entropy report from evaluation results."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate regime entropy report")
    parser.add_argument(
        "--results",
        type=str,
        default="data/rl_training/models/ppo_improved_v2/evaluation_results.json",
        help="Path to evaluation results JSON",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/rl_training/reports/regime_entropy_report.json",
        help="Path to save report JSON",
    )
    
    args = parser.parse_args()
    
    # Load evaluation results
    results_path = Path(args.results)
    if not results_path.exists():
        print(f"ERROR: Results file not found: {results_path}")
        return
    
    with open(results_path, 'r') as f:
        results = json.load(f)
    
    # Extract action distribution
    action_distribution = results.get('action_distribution', {})
    action_percentages = results.get('action_percentages', {})
    
    if not action_distribution:
        print("ERROR: No action distribution found in results")
        return
    
    # Generate report
    output_path = Path(args.output)
    report = generate_regime_entropy_report(
        action_distribution=action_distribution,
        action_percentages=action_percentages,
        output_path=output_path,
    )


if __name__ == "__main__":
    main()

