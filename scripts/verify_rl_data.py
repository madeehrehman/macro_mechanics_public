"""
RL Market Regime Data Verification Script

Verifies that all required data sources are available for training the RL agent:
1. Market data (MOVE, VIX, yields, CPI, Fed Funds)
2. Fed documents in database
3. Ground truth regime labels
4. Feature pipeline can build features
5. Fed sentiment can be extracted

This must pass before training can proceed.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

from datetime import date, datetime, timedelta
from typing import Dict, List, Tuple
import pandas as pd
from loguru import logger

from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from macro_mechanics.wealth_effect.fed_sentiment_provider import FedSentimentProvider
from macro_mechanics.wealth_effect.ground_truth_regimes import (
    GROUND_TRUTH_REGIMES,
    get_regime_statistics,
    validate_ground_truth,
)
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text


class DataVerifier:
    """Verifies all data sources for RL training."""
    
    def __init__(self, config: Config):
        self.config = config
        self.schema = config.database.marketdata_schema
        self.results: Dict[str, Tuple[bool, str]] = {}
    
    def verify_all(self) -> bool:
        """Run all verification checks."""
        print("=" * 70)
        print("RL MARKET REGIME DATA VERIFICATION")
        print("=" * 70)
        
        checks = [
            ("Market Data (MOVE/VIX)", self.verify_market_data),
            ("FRED Macro Data", self.verify_fred_data),
            ("Fed Documents", self.verify_fed_documents),
            ("Ground Truth Labels", self.verify_ground_truth),
            ("Feature Pipeline", self.verify_feature_pipeline),
            ("Fed Sentiment", self.verify_fed_sentiment),
            ("Complete Feature Matrix", self.verify_complete_features),
        ]
        
        all_passed = True
        for name, check_func in checks:
            print(f"\n{'─' * 70}")
            print(f"Checking: {name}")
            print(f"{'─' * 70}")
            try:
                passed, message = check_func()
                self.results[name] = (passed, message)
                if passed:
                    print(f"✅ PASS: {message}")
                else:
                    print(f"❌ FAIL: {message}")
                    all_passed = False
            except Exception as e:
                print(f"❌ ERROR: {e}")
                self.results[name] = (False, str(e))
                all_passed = False
        
        # Summary
        print(f"\n{'=' * 70}")
        print("VERIFICATION SUMMARY")
        print(f"{'=' * 70}")
        
        for name, (passed, msg) in self.results.items():
            status = "✅" if passed else "❌"
            print(f"{status} {name:30s}: {msg}")
        
        print(f"\n{'=' * 70}")
        if all_passed:
            print("✅ ALL CHECKS PASSED - Ready for training!")
        else:
            print("❌ SOME CHECKS FAILED - Fix issues before training")
        print(f"{'=' * 70}")
        
        return all_passed
    
    def verify_market_data(self) -> Tuple[bool, str]:
        """Verify MOVE, VIX, SPY, TLT data availability."""
        with marketdata_session_scope(self.config.database) as session:
            # Check for MOVE, VIX, SPY, TLT in macro_series_values
            series_to_check = ["MOVE", "VIX", "SPY", "TLT"]
            results = {}
            
            for series_id in series_to_check:
                query = text(f"""
                    SELECT COUNT(*) as count, 
                           MIN(timestamp) as min_date, 
                           MAX(timestamp) as max_date
                    FROM {self.schema}.macro_series_values
                    WHERE series_id = :series_id
                """)
                result = session.execute(query, {"series_id": series_id}).fetchone()
                
                if result:
                    count, min_date, max_date = result
                    results[series_id] = {
                        "count": count or 0,
                        "min_date": min_date,
                        "max_date": max_date,
                    }
            
            # Check if we have sufficient data
        total_count = sum(r["count"] for r in results.values())
        if total_count == 0:
            return False, "No market data found in database"
        
        # Check date ranges
        min_dates = [r["min_date"] for r in results.values() if r["min_date"]]
        max_dates = [r["max_date"] for r in results.values() if r["max_date"]]
        
        if not min_dates or not max_dates:
            return False, "Market data has no date range"
        
        # Convert to date if datetime
        min_dates_clean = []
        for d in min_dates:
            if isinstance(d, datetime):
                min_dates_clean.append(d.date())
            else:
                min_dates_clean.append(d)
        
        max_dates_clean = []
        for d in max_dates:
            if isinstance(d, datetime):
                max_dates_clean.append(d.date())
            else:
                max_dates_clean.append(d)
        
        min_date = min(min_dates_clean)
        max_date = max(max_dates_clean)
        
        # Check if we have data from 2016 onwards (training period)
        if min_date > date(2016, 1, 1):
            return False, f"Data starts {min_date}, need from 2016-01-01"
        
        msg = f"{total_count:,} records, {min_date} to {max_date}"
        for series_id, data in results.items():
            msg += f"\n  {series_id}: {data['count']:,} records"
        
        return True, msg
    
    def verify_fred_data(self) -> Tuple[bool, str]:
        """Verify FRED macro series (Fed Funds, yields, CPI)."""
        required_series = [
            "DFF",  # Fed Funds Rate
            "DGS2",  # 2Y Treasury
            "DGS10",  # 10Y Treasury
            "CPIAUCSL",  # CPI
        ]
        
        with marketdata_session_scope(self.config.database) as session:
            results = {}
            for series_id in required_series:
                query = text(f"""
                    SELECT COUNT(*) as count,
                           MIN(timestamp) as min_date,
                           MAX(timestamp) as max_date
                    FROM {self.schema}.macro_series_values
                    WHERE series_id = :series_id
                """)
                result = session.execute(query, {"series_id": series_id}).fetchone()
                
                if result:
                    count, min_date, max_date = result
                    results[series_id] = {
                        "count": count or 0,
                        "min_date": min_date,
                        "max_date": max_date,
                    }
            
            total_count = sum(r["count"] for r in results.values())
            if total_count == 0:
                return False, "No FRED data found"
            
            missing = [s for s in required_series if s not in results or results[s]["count"] == 0]
            if missing:
                return False, f"Missing series: {', '.join(missing)}"
            
            msg = f"{total_count:,} records across {len(results)} series"
            for series_id, data in results.items():
                msg += f"\n  {series_id}: {data['count']:,} records ({data['min_date']} to {data['max_date']})"
            
            return True, msg
    
    def verify_fed_documents(self) -> Tuple[bool, str]:
        """Verify Fed documents in database."""
        with marketdata_session_scope(self.config.database) as session:
            # Count total documents
            query = text(f"""
                SELECT COUNT(*) as count,
                       COUNT(text) as with_text,
                       MIN(doc_date) as min_date,
                       MAX(doc_date) as max_date
                FROM {self.schema}.fed_documents
            """)
            result = session.execute(query).fetchone()
            
            if not result or result[0] == 0:
                return False, "No Fed documents found in database"
            
            total, with_text, min_date, max_date = result
            
            # Check document types
            type_query = text(f"""
                SELECT doc_type, COUNT(*) as count
                FROM {self.schema}.fed_documents
                GROUP BY doc_type
                ORDER BY count DESC
            """)
            type_results = session.execute(type_query).fetchall()
            
            # Check if we have documents from training period
            if min_date:
                # Convert to date if datetime
                if isinstance(min_date, datetime):
                    min_date = min_date.date()
                if min_date > date(2016, 1, 1):
                    return False, f"Documents start {min_date}, need from 2016-01-01"
            
            msg = f"{total:,} documents ({with_text:,} with text), {min_date} to {max_date}"
            msg += f"\n  Document types:"
            for doc_type, count in type_results[:5]:  # Top 5
                msg += f"\n    {doc_type}: {count:,}"
            
            # Warning if low text coverage, but not blocking (we can work with what we have)
            text_pct = (with_text / total * 100) if total > 0 else 0
            if text_pct < 10:
                return False, f"Only {with_text}/{total} documents ({text_pct:.1f}%) have text - need at least 10% for sentiment analysis"
            elif text_pct < 30:
                # Warning but pass
                msg = f"{total:,} documents ({with_text:,} with text, {text_pct:.1f}%)"
                msg += f"\n  WARNING: Low text coverage - sentiment may be limited"
                msg += f"\n  Document types:"
                for doc_type, count in type_results[:5]:  # Top 5
                    msg += f"\n    {doc_type}: {count:,}"
                return True, msg
            
            return True, msg
    
    def verify_ground_truth(self) -> Tuple[bool, str]:
        """Verify ground truth regime labels."""
        # Validate labels
        errors = validate_ground_truth()
        if errors:
            return False, f"Validation errors: {len(errors)} issues found"
        
        # Get statistics
        stats = get_regime_statistics()
        total_days = sum(stats.values())
        
        if total_days == 0:
            return False, "No ground truth labels found"
        
        # Check date range
        first = min(p.start_date for p in GROUND_TRUTH_REGIMES)
        last = max(p.end_date for p in GROUND_TRUTH_REGIMES)
        
        if first > date(2016, 1, 1):
            return False, f"Labels start {first}, need from 2016-01-01"
        
        msg = f"{total_days:,} days labeled ({first} to {last}), {len(GROUND_TRUTH_REGIMES)} periods"
        msg += f"\n  Regime distribution:"
        for regime, days in sorted(stats.items(), key=lambda x: -x[1])[:5]:
            pct = days / total_days * 100
            msg += f"\n    {regime}: {days:,} days ({pct:.1f}%)"
        
        return True, msg
    
    def verify_feature_pipeline(self) -> Tuple[bool, str]:
        """Verify feature pipeline can build features."""
        try:
            pipeline = RegimeFeaturePipeline(
                self.config.database,
                include_fed_sentiment=False,  # Test without Fed first
            )
            
            # Try building features for a small date range
            test_start = date(2020, 1, 1)
            test_end = date(2020, 12, 31)
            
            df = pipeline.build_feature_matrix(
                start_date=test_start,
                end_date=test_end,
                include_labels=False,
            )
            
            if df.empty:
                return False, "Feature pipeline returned empty DataFrame"
            
            # Check required features
            required_features = [
                'move_percentile', 'vix_percentile', 'cpi_yoy',
                'curve_10y2y', 'fed_funds', 'spy_tlt_corr',
            ]
            
            missing = [f for f in required_features if f not in df.columns]
            if missing:
                return False, f"Missing features: {', '.join(missing)}"
            
            # Check for NaN in critical features
            critical_nan = df[required_features].isna().sum()
            high_nan = critical_nan[critical_nan > len(df) * 0.5]  # >50% NaN
            
            if len(high_nan) > 0:
                return False, f"High NaN in features: {dict(high_nan)}"
            
            msg = f"{len(df):,} rows, {len(df.columns)} features"
            msg += f"\n  Date range: {df['date'].min()} to {df['date'].max()}"
            msg += f"\n  Features: {', '.join(df.columns[:10])}..."
            
            return True, msg
            
        except Exception as e:
            return False, f"Pipeline error: {e}"
    
    def verify_fed_sentiment(self) -> Tuple[bool, str]:
        """Verify Fed sentiment can be extracted."""
        try:
            provider = FedSentimentProvider(self.config.database)
            
            # Try getting sentiment for a known date with Fed activity
            test_date = date(2022, 3, 16)  # Fed hike date
            
            sentiment = provider.get_sentiment_for_date(test_date, lookback_days=30)
            
            if sentiment is None:
                # Try getting aggregated sentiment
                start = test_date - timedelta(days=30)
                end = test_date
                df = provider.get_aggregated_sentiment(start, end)
                
                if df.empty:
                    return False, "No Fed sentiment data available (may need to analyze documents)"
                
                msg = f"Sentiment available for {len(df)} dates"
                msg += f"\n  Sample: hawkish_score={df['hawkish_score'].mean():.3f}"
                return True, msg
            
            msg = f"Sentiment extracted for {test_date}"
            msg += f"\n  Hawkish: {sentiment['hawkish_score']:.3f}"
            msg += f"\n  Rate Direction: {sentiment['rate_direction']:.3f}"
            msg += f"\n  Documents: {sentiment['doc_count']}"
            
            return True, msg
            
        except Exception as e:
            return False, f"Sentiment extraction error: {e}"
    
    def verify_complete_features(self) -> Tuple[bool, str]:
        """Verify complete feature matrix with Fed sentiment."""
        try:
            pipeline = RegimeFeaturePipeline(
                self.config.database,
                include_fed_sentiment=True,  # With Fed sentiment
            )
            
            # Try building features for training period
            test_start = date(2020, 1, 1)
            test_end = date(2020, 12, 31)
            
            df = pipeline.build_feature_matrix(
                start_date=test_start,
                end_date=test_end,
                include_labels=True,  # With labels
            )
            
            if df.empty:
                return False, "Complete feature matrix is empty"
            
            # Check all feature types
            market_features = [
                'move_percentile', 'vix_percentile', 'cpi_yoy',
                'curve_10y2y', 'fed_funds', 'spy_tlt_corr',
            ]
            fed_features = [
                'fed_hawkish_score', 'fed_rate_direction', 'fed_inflation_concern',
            ]
            
            missing_market = [f for f in market_features if f not in df.columns]
            missing_fed = [f for f in fed_features if f not in df.columns]
            
            if missing_market:
                return False, f"Missing market features: {', '.join(missing_market)}"
            
            # Fed features may be missing if no documents, that's OK
            if missing_fed:
                logger.warning(f"Fed features missing: {', '.join(missing_fed)}")
            
            # Check labeled data
            labeled = df[df['regime'].notna()]
            if len(labeled) == 0:
                return False, "No labeled data in feature matrix"
            
            msg = f"{len(df):,} total rows, {len(labeled):,} labeled"
            msg += f"\n  Market features: {len([f for f in market_features if f in df.columns])}/{len(market_features)}"
            msg += f"\n  Fed features: {len([f for f in fed_features if f in df.columns])}/{len(fed_features)}"
            msg += f"\n  Labeled rows: {len(labeled)} ({len(labeled)/len(df)*100:.1f}%)"
            
            # Check regime distribution
            if len(labeled) > 0:
                regime_counts = labeled['regime'].value_counts()
                msg += f"\n  Regimes: {', '.join(regime_counts.head(3).index.tolist())}..."
            
            return True, msg
            
        except Exception as e:
            return False, f"Complete feature matrix error: {e}"


def main():
    """Run data verification."""
    config = Config()
    verifier = DataVerifier(config)
    
    all_passed = verifier.verify_all()
    
    # Exit with error code if checks failed
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()

