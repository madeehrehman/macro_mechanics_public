"""
Fed Sentiment Data Provider - Queries and analyzes Fed documents from database.

This module provides methods to:
1. Query Fed documents from the database
2. Analyze them for sentiment using FedSentimentAnalyzer
3. Aggregate sentiment scores by date
4. Provide rolling sentiment features for the RL agent
"""

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple
import pandas as pd
from loguru import logger
from sqlalchemy import text

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.wealth_effect.fed_sentiment import FedSentimentAnalyzer, FedSentimentScore


class FedSentimentProvider:
    """
    Provides Fed sentiment data from database for regime classification.
    
    Queries fed_documents table, analyzes text, and provides aggregated
    sentiment scores by date.
    """
    
    def __init__(self, database_settings: DatabaseSettings):
        self.database_settings = database_settings
        self.sentiment_analyzer = FedSentimentAnalyzer(use_finbert=False)  # Start without FinBERT for speed
        self._sentiment_cache: Dict[date, FedSentimentScore] = {}
    
    def get_recent_fed_documents(
        self,
        start_date: date,
        end_date: date,
        doc_types: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """
        Query Fed documents from database.
        
        Args:
            start_date: Start of date range
            end_date: End of date range
            doc_types: Optional list of doc types to filter (e.g., ['statement', 'minutes'])
            
        Returns:
            DataFrame with columns: doc_date, doc_type, title, text
        """
        schema = self.database_settings.marketdata_schema
        
        with marketdata_session_scope(self.database_settings) as session:
            query = f"""
                SELECT 
                    doc_date,
                    meeting_date,
                    doc_type,
                    title,
                    text
                FROM {schema}.fed_documents
                WHERE doc_date >= :start_date 
                AND doc_date <= :end_date
            """
            
            params = {
                "start_date": start_date,
                "end_date": end_date,
            }
            
            if doc_types:
                placeholders = ",".join([f"'{dt}'" for dt in doc_types])
                query += f" AND doc_type IN ({placeholders})"
            
            query += " ORDER BY doc_date DESC, doc_type"
            
            result = session.execute(text(query), params)
            rows = result.fetchall()
            
            if not rows:
                logger.debug(f"No Fed documents found for {start_date} to {end_date}")
                return pd.DataFrame(columns=["doc_date", "meeting_date", "doc_type", "title", "text"])
            
            df = pd.DataFrame(rows, columns=["doc_date", "meeting_date", "doc_type", "title", "text"])
            logger.info(f"Found {len(df)} Fed documents from {start_date} to {end_date}")
            
            return df
    
    def analyze_documents(
        self,
        documents_df: pd.DataFrame,
    ) -> List[FedSentimentScore]:
        """
        Analyze Fed documents for sentiment.
        
        Args:
            documents_df: DataFrame from get_recent_fed_documents
            
        Returns:
            List of FedSentimentScore objects
        """
        if documents_df.empty:
            return []
        
        scores = []
        for _, row in documents_df.iterrows():
            doc_text = row.get("text")
            if not doc_text or pd.isna(doc_text):
                # Skip documents without text
                continue
            
            doc_date = row["doc_date"]
            if isinstance(doc_date, str):
                doc_date = datetime.strptime(doc_date, "%Y-%m-%d").date()
            
            doc_type = row.get("doc_type", "unknown")
            
            try:
                score = self.sentiment_analyzer.analyze(
                    text=str(doc_text),
                    comm_date=doc_date,
                    doc_type=doc_type,
                )
                scores.append(score)
            except Exception as e:
                logger.warning(f"Failed to analyze document from {doc_date}: {e}")
        
        logger.info(f"Analyzed {len(scores)} documents for sentiment")
        return scores
    
    def get_aggregated_sentiment(
        self,
        start_date: date,
        end_date: date,
        window_days: int = 30,
    ) -> pd.DataFrame:
        """
        Get aggregated Fed sentiment scores by date.
        
        For each date, aggregates sentiment from documents within a rolling window.
        
        Args:
            start_date: Start of date range
            end_date: End of date range
            window_days: Rolling window for aggregating sentiment (default: 30 days)
            
        Returns:
            DataFrame with columns:
            - date: The date
            - hawkish_score: Average hawkish score (-1 to 1)
            - rate_direction: Average rate direction signal (-1 to 1)
            - inflation_concern: Average inflation concern (0 to 1)
            - growth_concern: Average growth concern (0 to 1)
            - uncertainty_score: Average uncertainty (0 to 1)
            - doc_count: Number of documents in window
        """
        # Get all documents in extended range (need window lookback)
        query_start = start_date - timedelta(days=window_days)
        documents_df = self.get_recent_fed_documents(query_start, end_date)
        
        if documents_df.empty:
            # Return empty DataFrame with correct columns
            return pd.DataFrame(columns=[
                "date", "hawkish_score", "rate_direction", 
                "inflation_concern", "growth_concern", 
                "uncertainty_score", "doc_count"
            ])
        
        # Analyze documents
        scores = self.analyze_documents(documents_df)
        
        if not scores:
            return pd.DataFrame(columns=[
                "date", "hawkish_score", "rate_direction", 
                "inflation_concern", "growth_concern", 
                "uncertainty_score", "doc_count"
            ])
        
        # Convert to DataFrame
        scores_df = pd.DataFrame([{
            "doc_date": s.date,
            "hawkish_score": s.hawkish_score,
            "rate_direction": s.rate_direction,
            "inflation_concern": s.inflation_concern,
            "growth_concern": s.growth_concern,
            "uncertainty_score": s.uncertainty_score,
        } for s in scores])
        
        # Generate date range
        date_range = pd.date_range(start=start_date, end=end_date, freq="D")
        result_df = pd.DataFrame({"date": date_range.date})
        
        # For each date, aggregate sentiment from documents in rolling window
        aggregated = []
        for target_date in date_range.date:
            window_start = target_date - timedelta(days=window_days)
            
            # Get documents in window
            window_scores = scores_df[
                (scores_df["doc_date"] >= window_start) &
                (scores_df["doc_date"] <= target_date)
            ]
            
            if len(window_scores) > 0:
                aggregated.append({
                    "date": target_date,
                    "hawkish_score": window_scores["hawkish_score"].mean(),
                    "rate_direction": window_scores["rate_direction"].mean(),
                    "inflation_concern": window_scores["inflation_concern"].mean(),
                    "growth_concern": window_scores["growth_concern"].mean(),
                    "uncertainty_score": window_scores["uncertainty_score"].mean(),
                    "doc_count": len(window_scores),
                })
            else:
                # No documents - use neutral/default values
                aggregated.append({
                    "date": target_date,
                    "hawkish_score": 0.0,
                    "rate_direction": 0.0,
                    "inflation_concern": 0.0,
                    "growth_concern": 0.0,
                    "uncertainty_score": 0.5,
                    "doc_count": 0,
                })
        
        result = pd.DataFrame(aggregated)
        logger.info(f"Aggregated Fed sentiment for {len(result)} dates")
        
        return result
    
    def get_sentiment_for_date(
        self,
        target_date: date,
        lookback_days: int = 30,
    ) -> Optional[Dict[str, float]]:
        """
        Get aggregated Fed sentiment for a specific date.
        
        Args:
            target_date: The date to get sentiment for
            lookback_days: Days to look back for documents (default: 30)
            
        Returns:
            Dict with sentiment scores, or None if no data
        """
        end_date = target_date
        start_date = target_date - timedelta(days=lookback_days)
        
        df = self.get_aggregated_sentiment(start_date, end_date, window_days=lookback_days)
        
        if df.empty:
            return None
        
        # Get sentiment for target date
        target_row = df[df["date"] == target_date]
        
        if target_row.empty:
            return None
        
        row = target_row.iloc[0]
        return {
            "hawkish_score": float(row["hawkish_score"]),
            "rate_direction": float(row["rate_direction"]),
            "inflation_concern": float(row["inflation_concern"]),
            "growth_concern": float(row["growth_concern"]),
            "uncertainty_score": float(row["uncertainty_score"]),
            "doc_count": int(row["doc_count"]),
        }


# =============================================================================
# CLI for testing
# =============================================================================

if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    
    from macro_mechanics.config import Config
    
    print("=" * 60)
    print("FED SENTIMENT PROVIDER TEST")
    print("=" * 60)
    
    config = Config()
    provider = FedSentimentProvider(config.database)
    
    # Test: Get recent documents
    print("\n1. Fetching recent Fed documents...")
    end_date = date.today()
    start_date = end_date - timedelta(days=90)
    
    docs_df = provider.get_recent_fed_documents(start_date, end_date)
    print(f"   Found {len(docs_df)} documents")
    
    if not docs_df.empty:
        print(f"\n   Document types:")
        print(docs_df["doc_type"].value_counts().to_string())
        
        print(f"\n   Sample documents:")
        for _, row in docs_df.head(5).iterrows():
            print(f"     {row['doc_date']}: {row['doc_type']} - {row.get('title', 'N/A')[:60]}")
    
    # Test: Get aggregated sentiment
    print("\n2. Getting aggregated sentiment...")
    sentiment_df = provider.get_aggregated_sentiment(start_date, end_date)
    
    if not sentiment_df.empty:
        print(f"   Aggregated sentiment for {len(sentiment_df)} dates")
        print(f"\n   Recent sentiment:")
        print(sentiment_df.tail(10).to_string(index=False))
        
        print(f"\n   Statistics:")
        print(sentiment_df[["hawkish_score", "rate_direction", "inflation_concern"]].describe())
    else:
        print("   No sentiment data available")
    
    # Test: Get sentiment for specific date
    print("\n3. Getting sentiment for specific date...")
    test_date = date(2024, 9, 18)  # Fed cut date
    sentiment = provider.get_sentiment_for_date(test_date)
    
    if sentiment:
        print(f"   Date: {test_date}")
        print(f"   Hawkish Score: {sentiment['hawkish_score']:.3f}")
        print(f"   Rate Direction: {sentiment['rate_direction']:.3f}")
        print(f"   Inflation Concern: {sentiment['inflation_concern']:.3f}")
        print(f"   Documents: {sentiment['doc_count']}")
    else:
        print(f"   No sentiment data for {test_date}")
    
    print("\n" + "=" * 60)
    print("TEST COMPLETE!")
    print("=" * 60)

