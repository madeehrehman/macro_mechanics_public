"""
Academic Rigor: Training Data Sufficiency Analysis for RL Market Regime Agent

This analysis evaluates whether we have sufficient data to train a Decision Transformer
for market regime classification using academic standards for:
1. Sample size requirements
2. Class balance and rare class coverage
3. Temporal coverage and train/test split feasibility
4. Feature completeness and quality
5. Statistical power considerations
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

from datetime import date, timedelta
from typing import Dict, List, Tuple
import pandas as pd
import numpy as np
from collections import Counter
from loguru import logger

from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.ground_truth_regimes import (
    GROUND_TRUTH_REGIMES,
    MarketRegime,
    get_regime_statistics,
)


class AcademicTrainingSufficiencyAnalyzer:
    """
    Academic analysis of training data sufficiency.
    
    Based on:
    - Sample size requirements for deep RL (Chen et al., 2021)
    - Class imbalance handling (Chawla et al., 2002)
    - Time series cross-validation (Bergmeir & Benítez, 2012)
    - Decision Transformer requirements (Janner et al., 2021)
    """
    
    def __init__(self, config: Config):
        self.config = config
        self.pipeline = RegimeFeaturePipeline(config.database, include_fed_sentiment=False)
        
    def analyze_sample_size_requirements(self) -> Dict:
        """
        Analyze sample size requirements based on academic standards.
        
        References:
        - Decision Transformer: ~10K-100K samples typical (Janner et al., 2021)
        - Deep RL: Minimum 1K-5K samples for offline RL (Levine et al., 2020)
        - Sequence models: Need sequences of length 20-50, so need 20-50x samples
        """
        print("\n" + "=" * 70)
        print("1. SAMPLE SIZE REQUIREMENTS ANALYSIS")
        print("=" * 70)
        
        # Build full feature matrix
        start_date = date(2016, 1, 1)
        end_date = date(2024, 12, 27)
        
        print(f"\nBuilding feature matrix for {start_date} to {end_date}...")
        df = self.pipeline.build_feature_matrix(
            start_date=start_date,
            end_date=end_date,
            include_labels=True,
        )
        
        if df.empty:
            return {"sufficient": False, "reason": "Empty feature matrix"}
        
        total_samples = len(df)
        labeled_samples = df['regime'].notna().sum()
        
        print(f"\nSample Size Statistics:")
        print(f"  Total samples: {total_samples:,}")
        print(f"  Labeled samples: {labeled_samples:,}")
        print(f"  Label coverage: {labeled_samples/total_samples*100:.1f}%")
        
        # Academic requirements
        print(f"\nAcademic Requirements (Decision Transformer):")
        print(f"  Minimum (offline RL): 1,000-5,000 samples")
        print(f"  Recommended: 10,000-50,000 samples")
        print(f"  Sequence length: 20 (need 20x samples for sequences)")
        
        # Effective samples considering sequences
        sequence_length = 20  # From DTConfig
        effective_samples = max(0, total_samples - sequence_length + 1)
        
        print(f"\nEffective Samples (for sequences of length {sequence_length}):")
        print(f"  Available: {effective_samples:,}")
        print(f"  Minimum required: {1000:,}")
        print(f"  Recommended: {10000:,}")
        
        sufficient = effective_samples >= 1000
        recommended = effective_samples >= 10000
        
        if sufficient:
            if recommended:
                status = "✅ EXCELLENT - Exceeds recommended sample size"
            else:
                status = "⚠️  ADEQUATE - Meets minimum but below recommended"
        else:
            status = "❌ INSUFFICIENT - Below minimum sample size"
        
        print(f"\nAssessment: {status}")
        
        return {
            "total_samples": total_samples,
            "labeled_samples": labeled_samples,
            "effective_samples": effective_samples,
            "sufficient": sufficient,
            "recommended": recommended,
            "status": status,
        }
    
    def analyze_class_balance(self, df: pd.DataFrame) -> Dict:
        """
        Analyze class balance using academic standards.
        
        References:
        - Imbalanced Learning (He & Garcia, 2009): Ratio > 10:1 is severe
        - SMOTE (Chawla et al., 2002): Need at least 5-10 samples per class
        - Rare class problem: < 1% is problematic (Japkowicz, 2000)
        """
        print("\n" + "=" * 70)
        print("2. CLASS BALANCE ANALYSIS")
        print("=" * 70)
        
        labeled = df[df['regime'].notna()].copy()
        regime_counts = labeled['regime'].value_counts()
        total = len(labeled)
        
        print(f"\nClass Distribution:")
        print(f"  Total labeled samples: {total:,}")
        
        results = []
        for regime, count in regime_counts.items():
            pct = count / total * 100
            results.append({
                "regime": regime,
                "count": count,
                "percentage": pct,
            })
            print(f"  {regime:20s}: {count:4,} samples ({pct:5.1f}%)")
        
        df_dist = pd.DataFrame(results)
        
        # Academic thresholds
        print(f"\nAcademic Thresholds:")
        print(f"  Severe imbalance: > 10:1 ratio")
        print(f"  Minimum per class: 5-10 samples (for basic learning)")
        print(f"  Recommended per class: 50-100 samples (for robust learning)")
        print(f"  Rare class threshold: < 1% of total")
        
        # Calculate imbalance
        max_count = regime_counts.max()
        min_count = regime_counts.min()
        imbalance_ratio = max_count / min_count if min_count > 0 else float('inf')
        
        print(f"\nImbalance Metrics:")
        print(f"  Max class: {regime_counts.idxmax()} ({max_count:,} samples)")
        print(f"  Min class: {regime_counts.idxmin()} ({min_count:,} samples)")
        print(f"  Imbalance ratio: {imbalance_ratio:.1f}:1")
        
        # Check each class
        issues = []
        recommendations = []
        
        for regime, count in regime_counts.items():
            pct = count / total * 100
            
            if count < 10:
                issues.append(f"{regime}: Only {count} samples (critical)")
                recommendations.append(f"Oversample {regime} or use class weights")
            elif count < 50:
                issues.append(f"{regime}: {count} samples (low)")
                recommendations.append(f"Consider oversampling {regime}")
            elif pct < 1.0:
                issues.append(f"{regime}: {pct:.2f}% (rare class)")
                recommendations.append(f"Apply class weighting for {regime}")
        
        if imbalance_ratio > 10:
            issues.append(f"Severe class imbalance ({imbalance_ratio:.1f}:1)")
            recommendations.append("Apply inverse frequency class weights")
        
        print(f"\nIssues Found:")
        if issues:
            for issue in issues:
                print(f"  ⚠️  {issue}")
        else:
            print(f"  ✅ No critical issues")
        
        print(f"\nRecommendations:")
        for rec in set(recommendations):
            print(f"  - {rec}")
        
        return {
            "distribution": df_dist,
            "imbalance_ratio": imbalance_ratio,
            "issues": issues,
            "recommendations": recommendations,
            "min_samples": regime_counts.min(),
            "max_samples": regime_counts.max(),
        }
    
    def analyze_temporal_coverage(self, df: pd.DataFrame) -> Dict:
        """
        Analyze temporal coverage for train/test split.
        
        References:
        - Time series cross-validation (Bergmeir & Benítez, 2012)
        - Walk-forward validation for financial data (Prado, 2018)
        - Need 70-80% train, 20-30% test for time series
        """
        print("\n" + "=" * 70)
        print("3. TEMPORAL COVERAGE & TRAIN/TEST SPLIT ANALYSIS")
        print("=" * 70)
        
        if df.empty or 'date' not in df.columns:
            return {"sufficient": False, "reason": "No date column"}
        
        dates = pd.to_datetime(df['date']).dt.date
        first_date = dates.min()
        last_date = dates.max()
        total_days = (last_date - first_date).days + 1
        
        print(f"\nTemporal Coverage:")
        print(f"  Start: {first_date}")
        print(f"  End: {last_date}")
        print(f"  Total span: {total_days:,} days ({total_days/365.25:.1f} years)")
        print(f"  Samples: {len(df):,}")
        
        # Academic train/test split recommendations
        print(f"\nAcademic Train/Test Split Recommendations:")
        print(f"  Time series: 70-80% train, 20-30% test")
        print(f"  Financial data: Walk-forward validation preferred")
        print(f"  Minimum test set: 1-2 years (for regime diversity)")
        
        # Calculate splits
        split_date_80_20 = first_date + timedelta(days=int(total_days * 0.8))
        split_date_70_30 = first_date + timedelta(days=int(total_days * 0.7))
        
        train_80 = len(df[dates <= split_date_80_20])
        test_80 = len(df[dates > split_date_80_20])
        
        train_70 = len(df[dates <= split_date_70_30])
        test_70 = len(df[dates > split_date_70_30])
        
        print(f"\nSplit Options:")
        print(f"  80/20 Split (at {split_date_80_20}):")
        print(f"    Train: {train_80:,} samples ({train_80/len(df)*100:.1f}%)")
        print(f"    Test:  {test_80:,} samples ({test_80/len(df)*100:.1f}%)")
        
        print(f"\n  70/30 Split (at {split_date_70_30}):")
        print(f"    Train: {train_70:,} samples ({train_70/len(df)*100:.1f}%)")
        print(f"    Test:  {test_70:,} samples ({test_70/len(df)*100:.1f}%)")
        
        # Check test set regime diversity
        test_df = df[dates > split_date_80_20]
        if len(test_df) > 0:
            test_regimes = test_df['regime'].value_counts()
            print(f"\n  Test Set Regime Diversity (80/20 split):")
            for regime, count in test_regimes.items():
                print(f"    {regime}: {count} samples")
            
            # Need at least 1 sample per regime in test set
            unique_regimes_test = test_df['regime'].nunique()
            unique_regimes_train = df[dates <= split_date_80_20]['regime'].nunique()
            
            print(f"\n  Regime Coverage:")
            print(f"    Train regimes: {unique_regimes_train}")
            print(f"    Test regimes: {unique_regimes_test}")
            
            if unique_regimes_test < unique_regimes_train:
                print(f"    ⚠️  WARNING: Test set missing {unique_regimes_train - unique_regimes_test} regimes")
        
        # Minimum test set size
        min_test_days = 365  # 1 year
        test_days_80 = (last_date - split_date_80_20).days
        
        sufficient_test = test_days_80 >= min_test_days
        
        print(f"\nTest Set Sufficiency:")
        print(f"  Test period: {test_days_80} days ({test_days_80/365.25:.1f} years)")
        print(f"  Minimum required: {min_test_days} days (1 year)")
        
        if sufficient_test:
            print(f"  ✅ Sufficient test period")
        else:
            print(f"  ⚠️  Test period may be too short")
        
        return {
            "first_date": first_date,
            "last_date": last_date,
            "total_days": total_days,
            "train_80": train_80,
            "test_80": test_80,
            "test_days": test_days_80,
            "sufficient_test": sufficient_test,
        }
    
    def analyze_feature_quality(self, df: pd.DataFrame) -> Dict:
        """
        Analyze feature quality and completeness.
        
        References:
        - Feature engineering for time series (Hyndman & Athanasopoulos, 2018)
        - Missing data handling (Little & Rubin, 2019)
        - Feature selection (Guyon & Elisseeff, 2003)
        """
        print("\n" + "=" * 70)
        print("4. FEATURE QUALITY ANALYSIS")
        print("=" * 70)
        
        # Required features
        required_features = [
            'move_percentile', 'vix_percentile', 'cpi_yoy',
            'curve_10y2y', 'fed_funds', 'spy_tlt_corr',
        ]
        
        print(f"\nRequired Features: {len(required_features)}")
        for feat in required_features:
            if feat in df.columns:
                missing = df[feat].isna().sum()
                missing_pct = missing / len(df) * 100
                status = "✅" if missing_pct < 5 else "⚠️" if missing_pct < 20 else "❌"
                print(f"  {status} {feat:20s}: {missing:4,} missing ({missing_pct:5.1f}%)")
            else:
                print(f"  ❌ {feat:20s}: NOT FOUND")
        
        # Feature statistics
        numeric_cols = df.select_dtypes(include=[np.number]).columns
        feature_cols = [c for c in numeric_cols if c not in ['date']]
        
        print(f"\nFeature Statistics:")
        print(f"  Total features: {len(feature_cols)}")
        
        # Missing data analysis
        missing_analysis = []
        for col in feature_cols:
            missing = df[col].isna().sum()
            missing_pct = missing / len(df) * 100
            missing_analysis.append({
                "feature": col,
                "missing": missing,
                "missing_pct": missing_pct,
            })
        
        df_missing = pd.DataFrame(missing_analysis).sort_values("missing_pct", ascending=False)
        
        high_missing = df_missing[df_missing['missing_pct'] > 20]
        if len(high_missing) > 0:
            print(f"\n  ⚠️  Features with >20% missing:")
            for _, row in high_missing.iterrows():
                print(f"    {row['feature']}: {row['missing_pct']:.1f}%")
        
        # Feature variance (need variation for learning)
        print(f"\nFeature Variance Analysis:")
        low_variance = []
        for col in feature_cols:
            if col in df.columns:
                var = df[col].var()
                if var < 0.001:
                    low_variance.append(col)
        
        if low_variance:
            print(f"  ⚠️  Low variance features (may be uninformative):")
            for feat in low_variance:
                print(f"    {feat}")
        else:
            print(f"  ✅ All features have sufficient variance")
        
        # Feature completeness for training
        complete_rows = df[required_features].notna().all(axis=1).sum()
        completeness_pct = complete_rows / len(df) * 100
        
        print(f"\nFeature Completeness:")
        print(f"  Rows with all required features: {complete_rows:,} ({completeness_pct:.1f}%)")
        
        if completeness_pct >= 80:
            print(f"  ✅ Good completeness")
        elif completeness_pct >= 60:
            print(f"  ⚠️  Moderate completeness - may need imputation")
        else:
            print(f"  ❌ Poor completeness - need data imputation")
        
        return {
            "required_features": len(required_features),
            "available_features": len(feature_cols),
            "completeness_pct": completeness_pct,
            "complete_rows": complete_rows,
            "high_missing": high_missing.to_dict('records') if len(high_missing) > 0 else [],
        }
    
    def analyze_statistical_power(self, df: pd.DataFrame) -> Dict:
        """
        Analyze statistical power for regime classification.
        
        References:
        - Statistical power for classification (Cohen, 1988)
        - Effect size requirements (Sawilowsky, 2009)
        - Minimum sample size per class (Hosmer & Lemeshow, 2000)
        """
        print("\n" + "=" * 70)
        print("5. STATISTICAL POWER ANALYSIS")
        print("=" * 70)
        
        labeled = df[df['regime'].notna()].copy()
        regime_counts = labeled['regime'].value_counts()
        
        # Academic requirements
        print(f"\nAcademic Requirements:")
        print(f"  Minimum per class (logistic regression): 10-20 samples")
        print(f"  Recommended per class (ML): 50-100 samples")
        print(f"  Deep learning: 100-1000 samples per class")
        print(f"  Statistical power (80%): Need adequate samples per class")
        
        # Calculate power for each class
        print(f"\nPer-Class Sample Analysis:")
        power_assessment = []
        
        for regime, count in regime_counts.items():
            if count < 10:
                power = "INSUFFICIENT"
                status = "❌"
            elif count < 50:
                power = "LOW"
                status = "⚠️"
            elif count < 100:
                power = "MODERATE"
                status = "⚠️"
            else:
                power = "ADEQUATE"
                status = "✅"
            
            power_assessment.append({
                "regime": regime,
                "samples": count,
                "power": power,
                "status": status,
            })
            
            print(f"  {status} {regime:20s}: {count:4,} samples - {power} power")
        
        # Overall assessment
        min_samples = regime_counts.min()
        max_samples = regime_counts.max()
        
        print(f"\nOverall Power Assessment:")
        if min_samples >= 100:
            overall_power = "HIGH"
            print(f"  ✅ HIGH - All classes have adequate samples")
        elif min_samples >= 50:
            overall_power = "MODERATE"
            print(f"  ⚠️  MODERATE - Some classes may have limited power")
        elif min_samples >= 10:
            overall_power = "LOW"
            print(f"  ⚠️  LOW - Several classes have insufficient samples")
        else:
            overall_power = "INSUFFICIENT"
            print(f"  ❌ INSUFFICIENT - Critical classes below minimum")
        
        return {
            "power_assessment": power_assessment,
            "min_samples": min_samples,
            "max_samples": max_samples,
            "overall_power": overall_power,
        }
    
    def analyze_sequence_requirements(self, df: pd.DataFrame) -> Dict:
        """
        Analyze sequence requirements for Decision Transformer.
        
        References:
        - Decision Transformer (Chen et al., 2021): Sequences of 20-50 timesteps
        - Offline RL (Levine et al., 2020): Need diverse sequences
        """
        print("\n" + "=" * 70)
        print("6. SEQUENCE REQUIREMENTS ANALYSIS")
        print("=" * 70)
        
        sequence_length = 20  # From DTConfig
        
        print(f"\nDecision Transformer Requirements:")
        print(f"  Sequence length: {sequence_length} timesteps")
        print(f"  Need: Sequences of (state, action, reward) tuples")
        print(f"  Minimum sequences: 1,000-5,000")
        print(f"  Recommended sequences: 10,000+")
        
        # Calculate available sequences
        total_samples = len(df)
        available_sequences = max(0, total_samples - sequence_length + 1)
        
        print(f"\nAvailable Sequences:")
        print(f"  Total samples: {total_samples:,}")
        print(f"  Available sequences (length {sequence_length}): {available_sequences:,}")
        
        # Check sequence diversity (regime transitions)
        if 'regime' in df.columns:
            df_sorted = df.sort_values('date').reset_index(drop=True)
            sequences_with_transitions = 0
            
            for i in range(len(df_sorted) - sequence_length):
                seq = df_sorted.iloc[i:i+sequence_length]
                regimes = seq['regime'].dropna().unique()
                if len(regimes) > 1:
                    sequences_with_transitions += 1
            
            transition_pct = sequences_with_transitions / available_sequences * 100 if available_sequences > 0 else 0
            
            print(f"\nSequence Diversity:")
            print(f"  Sequences with regime transitions: {sequences_with_transitions:,} ({transition_pct:.1f}%)")
            
            if transition_pct > 20:
                print(f"  ✅ Good diversity - sequences capture transitions")
            elif transition_pct > 10:
                print(f"  ⚠️  Moderate diversity - some sequences are homogeneous")
            else:
                print(f"  ⚠️  Low diversity - many sequences are single-regime")
        
        sufficient = available_sequences >= 1000
        recommended = available_sequences >= 10000
        
        if sufficient:
            if recommended:
                status = "✅ EXCELLENT"
            else:
                status = "⚠️  ADEQUATE"
        else:
            status = "❌ INSUFFICIENT"
        
        print(f"\nAssessment: {status}")
        
        return {
            "sequence_length": sequence_length,
            "available_sequences": available_sequences,
            "sufficient": sufficient,
            "recommended": recommended,
            "status": status,
        }
    
    def generate_academic_report(self) -> Dict:
        """Generate comprehensive academic assessment."""
        print("\n" + "=" * 70)
        print("ACADEMIC TRAINING DATA SUFFICIENCY ANALYSIS")
        print("=" * 70)
        print("\nThis analysis evaluates training data sufficiency using academic")
        print("standards for deep reinforcement learning and time series classification.")
        
        # Build feature matrix
        start_date = date(2016, 1, 1)
        end_date = date(2024, 12, 27)
        
        df = self.pipeline.build_feature_matrix(
            start_date=start_date,
            end_date=end_date,
            include_labels=True,
        )
        
        if df.empty:
            print("\n❌ CRITICAL: Feature matrix is empty - cannot train")
            return {"sufficient": False, "reason": "Empty feature matrix"}
        
        # Run all analyses
        sample_analysis = self.analyze_sample_size_requirements()
        class_analysis = self.analyze_class_balance(df)
        temporal_analysis = self.analyze_temporal_coverage(df)
        feature_analysis = self.analyze_feature_quality(df)
        power_analysis = self.analyze_statistical_power(df)
        sequence_analysis = self.analyze_sequence_requirements(df)
        
        # Final assessment
        print("\n" + "=" * 70)
        print("FINAL ACADEMIC ASSESSMENT")
        print("=" * 70)
        
        issues = []
        warnings = []
        
        # Check each criterion
        if not sample_analysis.get("sufficient", False):
            issues.append("Insufficient total samples")
        elif not sample_analysis.get("recommended", False):
            warnings.append("Sample size below recommended (but meets minimum)")
        
        if class_analysis["imbalance_ratio"] > 10:
            issues.append(f"Severe class imbalance ({class_analysis['imbalance_ratio']:.1f}:1)")
        elif class_analysis["imbalance_ratio"] > 5:
            warnings.append(f"Moderate class imbalance ({class_analysis['imbalance_ratio']:.1f}:1)")
        
        if class_analysis["min_samples"] < 10:
            issues.append(f"Rare class has only {class_analysis['min_samples']} samples")
        elif class_analysis["min_samples"] < 50:
            warnings.append(f"Some classes have <50 samples (minimum: {class_analysis['min_samples']})")
        
        if not temporal_analysis.get("sufficient_test", False):
            warnings.append("Test set period may be too short")
        
        if feature_analysis["completeness_pct"] < 80:
            warnings.append(f"Feature completeness: {feature_analysis['completeness_pct']:.1f}%")
        
        if power_analysis["overall_power"] in ["LOW", "INSUFFICIENT"]:
            issues.append(f"Statistical power: {power_analysis['overall_power']}")
        
        if not sequence_analysis.get("sufficient", False):
            issues.append("Insufficient sequences for Decision Transformer")
        
        # Summary
        print(f"\nAssessment Summary:")
        print(f"  Total samples: {sample_analysis['total_samples']:,}")
        print(f"  Effective sequences: {sequence_analysis['available_sequences']:,}")
        print(f"  Classes: {len(class_analysis['distribution'])}")
        print(f"  Temporal coverage: {temporal_analysis['total_days']:,} days ({temporal_analysis['total_days']/365.25:.1f} years)")
        
        print(f"\nIssues Found: {len(issues)}")
        if issues:
            for issue in issues:
                print(f"  ❌ {issue}")
        else:
            print(f"  ✅ No critical issues")
        
        print(f"\nWarnings: {len(warnings)}")
        if warnings:
            for warning in warnings:
                print(f"  ⚠️  {warning}")
        else:
            print(f"  ✅ No warnings")
        
        # Final verdict
        print(f"\n" + "=" * 70)
        if len(issues) == 0:
            if len(warnings) == 0:
                verdict = "✅ EXCELLENT - Data is sufficient for training with high confidence"
            else:
                verdict = "✅ SUFFICIENT - Data meets minimum requirements (address warnings for best results)"
        else:
            verdict = "❌ INSUFFICIENT - Critical issues must be addressed before training"
        
        print(f"ACADEMIC VERDICT: {verdict}")
        print("=" * 70)
        
        # Recommendations
        if issues or warnings:
            print(f"\nRecommendations:")
            if class_analysis["imbalance_ratio"] > 5:
                print(f"  1. Apply class weights: inverse frequency weighting")
            if class_analysis["min_samples"] < 50:
                print(f"  2. Oversample rare classes or use SMOTE")
            if "STAGFLATION" in class_analysis['distribution']['regime'].values:
                stagflation_count = class_analysis['distribution'][
                    class_analysis['distribution']['regime'] == 'STAGFLATION'
                ]['count'].values[0] if 'STAGFLATION' in class_analysis['distribution']['regime'].values else 0
                if stagflation_count == 0:
                    print(f"  3. Remove STAGFLATION from action space (0 examples)")
            if feature_analysis["completeness_pct"] < 90:
                print(f"  4. Implement data imputation for missing features")
            if not sequence_analysis.get("recommended", False):
                print(f"  5. Consider data augmentation or longer training")
        
        return {
            "verdict": verdict,
            "sufficient": len(issues) == 0,
            "issues": issues,
            "warnings": warnings,
            "sample_analysis": sample_analysis,
            "class_analysis": class_analysis,
            "temporal_analysis": temporal_analysis,
            "feature_analysis": feature_analysis,
            "power_analysis": power_analysis,
            "sequence_analysis": sequence_analysis,
        }


def main():
    """Run academic sufficiency analysis."""
    config = Config()
    analyzer = AcademicTrainingSufficiencyAnalyzer(config)
    results = analyzer.generate_academic_report()
    
    return results


if __name__ == "__main__":
    main()

