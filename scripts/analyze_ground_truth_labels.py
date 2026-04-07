"""
Analyze Ground Truth Regime Labels

Comprehensive analysis of:
1. Distribution across regimes
2. Temporal coverage and gaps
3. Regime transition patterns
4. Validation against known historical events
5. Label quality metrics
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

from datetime import date, datetime, timedelta
from typing import Dict, List, Tuple
import pandas as pd
import numpy as np
from collections import Counter
from loguru import logger

from macro_mechanics.wealth_effect.ground_truth_regimes import (
    GROUND_TRUTH_REGIMES,
    MarketRegime,
    get_regime_for_date,
    get_regime_label,
    get_all_regime_labels,
    get_regime_statistics,
    validate_ground_truth,
)


class GroundTruthAnalyzer:
    """Analyze ground truth regime labels."""
    
    def __init__(self):
        self.regimes = GROUND_TRUTH_REGIMES
        self.all_labels = get_all_regime_labels()
        self.stats = get_regime_statistics()
    
    def analyze_distribution(self) -> pd.DataFrame:
        """Analyze regime distribution."""
        print("\n" + "=" * 70)
        print("REGIME DISTRIBUTION ANALYSIS")
        print("=" * 70)
        
        # Get statistics
        total_days = sum(self.stats.values())
        
        # Create DataFrame
        df = pd.DataFrame([
            {
                "regime": regime,
                "days": days,
                "percentage": (days / total_days * 100),
                "periods": len([p for p in self.regimes if p.regime.value == regime]),
            }
            for regime, days in sorted(self.stats.items(), key=lambda x: -x[1])
        ])
        
        print(f"\nTotal labeled days: {total_days:,}")
        print(f"Total periods: {len(self.regimes)}")
        print(f"\nRegime Distribution:")
        print(df.to_string(index=False))
        
        # Check balance
        max_pct = df["percentage"].max()
        min_pct = df["percentage"].min()
        imbalance_ratio = max_pct / min_pct if min_pct > 0 else float('inf')
        
        print(f"\nBalance Analysis:")
        print(f"  Most common: {df.loc[df['percentage'].idxmax(), 'regime']} ({max_pct:.1f}%)")
        print(f"  Least common: {df.loc[df['percentage'].idxmin(), 'regime']} ({min_pct:.1f}%)")
        print(f"  Imbalance ratio: {imbalance_ratio:.2f}x")
        
        if imbalance_ratio > 5:
            print(f"  ⚠️  WARNING: High class imbalance - may need class weighting in training")
        elif imbalance_ratio > 3:
            print(f"  ⚠️  CAUTION: Moderate class imbalance - consider class weighting")
        else:
            print(f"  ✅ Classes are reasonably balanced")
        
        return df
    
    def analyze_temporal_coverage(self) -> Dict:
        """Analyze temporal coverage and gaps."""
        print("\n" + "=" * 70)
        print("TEMPORAL COVERAGE ANALYSIS")
        print("=" * 70)
        
        # Get date range
        all_dates = sorted(self.all_labels.keys())
        first_date = min(all_dates)
        last_date = max(all_dates)
        total_days = (last_date - first_date).days + 1
        labeled_days = len(all_dates)
        
        print(f"\nDate Range: {first_date} to {last_date}")
        print(f"Total calendar days: {total_days:,}")
        print(f"Labeled days: {labeled_days:,}")
        print(f"Coverage: {labeled_days / total_days * 100:.1f}%")
        
        # Check for gaps
        gaps = []
        for i in range(len(all_dates) - 1):
            current = all_dates[i]
            next_date = all_dates[i + 1]
            gap = (next_date - current).days
            if gap > 1:
                gaps.append((current, next_date, gap - 1))
        
        if gaps:
            print(f"\n⚠️  Found {len(gaps)} gaps in labeling:")
            for start, end, gap_days in gaps[:10]:  # Show first 10
                print(f"  Gap: {start} to {end} ({gap_days} days)")
            if len(gaps) > 10:
                print(f"  ... and {len(gaps) - 10} more gaps")
        else:
            print(f"\n✅ No gaps found - continuous coverage")
        
        # Check for overlaps
        errors = validate_ground_truth()
        if errors:
            print(f"\n⚠️  Found {len(errors)} validation errors:")
            for error in errors[:5]:
                print(f"  {error}")
        else:
            print(f"\n✅ No overlaps found - periods are non-overlapping")
        
        return {
            "first_date": first_date,
            "last_date": last_date,
            "total_days": total_days,
            "labeled_days": labeled_days,
            "coverage_pct": labeled_days / total_days * 100,
            "gaps": gaps,
            "errors": errors,
        }
    
    def analyze_transitions(self) -> pd.DataFrame:
        """Analyze regime transition patterns."""
        print("\n" + "=" * 70)
        print("REGIME TRANSITION ANALYSIS")
        print("=" * 70)
        
        # Get transitions
        transitions = []
        sorted_periods = sorted(self.regimes, key=lambda x: x.start_date)
        
        for i in range(len(sorted_periods) - 1):
            current = sorted_periods[i]
            next_period = sorted_periods[i + 1]
            
            transitions.append({
                "from_regime": current.regime.value,
                "to_regime": next_period.regime.value,
                "transition_date": current.end_date,
                "from_duration": (current.end_date - current.start_date).days + 1,
                "to_duration": (next_period.end_date - next_period.start_date).days + 1,
            })
        
        df_transitions = pd.DataFrame(transitions)
        
        # Count transitions
        transition_counts = df_transitions.groupby(["from_regime", "to_regime"]).size().reset_index(name="count")
        transition_counts = transition_counts.sort_values("count", ascending=False)
        
        print(f"\nTotal transitions: {len(transitions)}")
        print(f"\nMost Common Transitions:")
        print(transition_counts.head(10).to_string(index=False))
        
        # Analyze transition patterns
        print(f"\nTransition Patterns:")
        for regime in MarketRegime:
            from_transitions = df_transitions[df_transitions["from_regime"] == regime.value]
            to_transitions = df_transitions[df_transitions["to_regime"] == regime.value]
            
            if len(from_transitions) > 0:
                most_common_to = from_transitions["to_regime"].value_counts().head(1)
                print(f"  {regime.value:18s}:")
                print(f"    Exits to: {most_common_to.index[0]} ({most_common_to.values[0]} times)")
            
            if len(to_transitions) > 0:
                most_common_from = to_transitions["from_regime"].value_counts().head(1)
                print(f"    Enters from: {most_common_from.index[0]} ({most_common_from.values[0]} times)")
        
        # Average regime duration
        durations = [(p.end_date - p.start_date).days + 1 for p in self.regimes]
        avg_duration = np.mean(durations)
        median_duration = np.median(durations)
        
        print(f"\nRegime Duration Statistics:")
        print(f"  Average: {avg_duration:.1f} days")
        print(f"  Median: {median_duration:.1f} days")
        print(f"  Min: {min(durations)} days")
        print(f"  Max: {max(durations)} days")
        
        return df_transitions
    
    def validate_against_known_events(self) -> Dict:
        """Validate labels against known historical events."""
        print("\n" + "=" * 70)
        print("VALIDATION AGAINST KNOWN HISTORICAL EVENTS")
        print("=" * 70)
        
        known_events = {
            "COVID Crash": (date(2020, 3, 9), date(2020, 3, 23), MarketRegime.CRISIS),
            "March 2020 Fed Cut": (date(2020, 3, 15), date(2020, 3, 15), MarketRegime.EASING),
            "2022 Inflation Peak": (date(2022, 6, 1), date(2022, 6, 30), MarketRegime.INFLATION_SHOCK),
            "SVB Bank Crisis": (date(2023, 3, 9), date(2023, 3, 27), MarketRegime.CRISIS),
            "2017 Goldilocks": (date(2017, 1, 1), date(2017, 12, 31), MarketRegime.GOLDILOCKS),
            "2018 Volmageddon": (date(2018, 2, 5), date(2018, 2, 9), MarketRegime.RISK_OFF),
            "2019 Fed Cuts": (date(2019, 7, 31), date(2019, 10, 30), MarketRegime.EASING),
            "2022 Fed Hikes": (date(2022, 3, 16), date(2022, 12, 31), MarketRegime.TIGHTENING),
        }
        
        results = []
        for event_name, (start, end, expected_regime) in known_events.items():
            # Check labels for this period
            period_labels = []
            current = start
            while current <= end:
                label = get_regime_label(current)
                if label:
                    period_labels.append(label)
                current += timedelta(days=1)
            
            if not period_labels:
                results.append({
                    "event": event_name,
                    "status": "MISSING",
                    "expected": expected_regime.value,
                    "actual": "No labels",
                    "match": False,
                })
                continue
            
            # Get most common label
            label_counts = Counter(period_labels)
            most_common = label_counts.most_common(1)[0][0]
            match = most_common == expected_regime.value
            
            results.append({
                "event": event_name,
                "status": "MATCH" if match else "MISMATCH",
                "expected": expected_regime.value,
                "actual": most_common,
                "coverage": f"{len(period_labels)}/{(end - start).days + 1} days",
                "match": match,
            })
        
        df_validation = pd.DataFrame(results)
        
        print(f"\nValidation Results:")
        print(df_validation.to_string(index=False))
        
        matches = df_validation["match"].sum()
        total = len(df_validation)
        accuracy = matches / total * 100
        
        print(f"\nValidation Accuracy: {matches}/{total} ({accuracy:.1f}%)")
        
        if accuracy >= 90:
            print(f"  ✅ Excellent alignment with known events")
        elif accuracy >= 75:
            print(f"  ⚠️  Good alignment, but some discrepancies")
        else:
            print(f"  ❌ Poor alignment - labels may need review")
        
        return {
            "results": df_validation,
            "accuracy": accuracy,
            "matches": matches,
            "total": total,
        }
    
    def analyze_regime_characteristics(self) -> pd.DataFrame:
        """Analyze characteristics of each regime period."""
        print("\n" + "=" * 70)
        print("REGIME PERIOD CHARACTERISTICS")
        print("=" * 70)
        
        data = []
        for period in self.regimes:
            duration = (period.end_date - period.start_date).days + 1
            data.append({
                "regime": period.regime.value,
                "start_date": period.start_date,
                "end_date": period.end_date,
                "duration_days": duration,
                "confidence": period.confidence,
                "description": period.description[:60] + "..." if len(period.description) > 60 else period.description,
            })
        
        df = pd.DataFrame(data)
        
        # Summary by regime
        print(f"\nRegime Period Summary:")
        summary = df.groupby("regime").agg({
            "duration_days": ["count", "mean", "min", "max"],
            "confidence": "mean",
        }).round(1)
        print(summary.to_string())
        
        # Longest/shortest periods
        print(f"\nLongest Periods:")
        print(df.nlargest(5, "duration_days")[["regime", "start_date", "end_date", "duration_days"]].to_string(index=False))
        
        print(f"\nShortest Periods:")
        print(df.nsmallest(5, "duration_days")[["regime", "start_date", "end_date", "duration_days"]].to_string(index=False))
        
        return df
    
    def generate_full_report(self):
        """Generate comprehensive analysis report."""
        print("\n" + "=" * 70)
        print("GROUND TRUTH LABELS - COMPREHENSIVE ANALYSIS")
        print("=" * 70)
        
        # Run all analyses
        dist_df = self.analyze_distribution()
        temporal = self.analyze_temporal_coverage()
        transitions_df = self.analyze_transitions()
        validation = self.validate_against_known_events()
        characteristics_df = self.analyze_regime_characteristics()
        
        # Summary
        print("\n" + "=" * 70)
        print("SUMMARY")
        print("=" * 70)
        
        print(f"\n✅ Coverage: {temporal['coverage_pct']:.1f}% ({temporal['labeled_days']:,}/{temporal['total_days']:,} days)")
        print(f"✅ Validation: {validation['accuracy']:.1f}% match with known events ({validation['matches']}/{validation['total']})")
        print(f"✅ Transitions: {len(transitions_df)} regime transitions")
        print(f"✅ Regimes: {len(self.stats)} distinct regimes")
        
        # Quality assessment
        issues = []
        if temporal['gaps']:
            issues.append(f"{len(temporal['gaps'])} gaps")
        if temporal['errors']:
            issues.append(f"{len(temporal['errors'])} overlaps")
        if validation['accuracy'] < 90:
            issues.append(f"Low validation accuracy ({validation['accuracy']:.1f}%)")
        
        if issues:
            print(f"\n⚠️  Issues found: {', '.join(issues)}")
        else:
            print(f"\n✅ No major issues found - labels are high quality")
        
        return {
            "distribution": dist_df,
            "temporal": temporal,
            "transitions": transitions_df,
            "validation": validation,
            "characteristics": characteristics_df,
        }


def main():
    """Run ground truth analysis."""
    analyzer = GroundTruthAnalyzer()
    results = analyzer.generate_full_report()
    
    print("\n" + "=" * 70)
    print("ANALYSIS COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()

