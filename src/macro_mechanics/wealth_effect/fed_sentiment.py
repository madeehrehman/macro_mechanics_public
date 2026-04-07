"""
Fed Sentiment Analyzer - NLP pipeline for Fed communications.

Uses FinBERT and custom financial NLP to extract:
- Hawkish/Dovish sentiment scores
- Policy stance indicators
- Forward guidance signals

Key regime indicators:
- TIGHTENING: Hawkish language, concerns about inflation
- EASING: Dovish language, concerns about growth/employment
- RISK_OFF: Crisis language, emergency measures
"""

import re
from datetime import date
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Tuple
from enum import Enum
import pandas as pd
import numpy as np
from loguru import logger

# Try to import transformers for FinBERT
try:
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    import torch
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    logger.warning("transformers not available - using rule-based sentiment only")


class SentimentType(str, Enum):
    """Fed communication sentiment types."""
    HAWKISH = "hawkish"
    DOVISH = "dovish"
    NEUTRAL = "neutral"


@dataclass
class FedSentimentScore:
    """Sentiment analysis result for a Fed communication."""
    date: date
    doc_type: str
    
    # Sentiment scores (-1 to 1)
    hawkish_score: float  # Positive = hawkish, negative = dovish
    uncertainty_score: float  # Higher = more uncertainty
    
    # Component scores
    inflation_concern: float
    growth_concern: float
    employment_focus: float
    
    # Forward guidance
    rate_direction: float  # Positive = higher rates, negative = lower
    
    # Keywords detected
    hawkish_keywords: List[str] = field(default_factory=list)
    dovish_keywords: List[str] = field(default_factory=list)
    
    @property
    def sentiment_type(self) -> SentimentType:
        if self.hawkish_score > 0.2:
            return SentimentType.HAWKISH
        elif self.hawkish_score < -0.2:
            return SentimentType.DOVISH
        return SentimentType.NEUTRAL


class FedSentimentAnalyzer:
    """
    Analyzes Federal Reserve communications for policy sentiment.
    
    Combines:
    1. FinBERT financial sentiment (if available)
    2. Rule-based hawkish/dovish keyword detection
    3. Forward guidance signal extraction
    """
    
    # Hawkish keywords (positive for rate hikes)
    HAWKISH_KEYWORDS = {
        # Inflation concerns
        "inflation": 2.0, "inflationary": 2.0, "price stability": 1.5,
        "elevated inflation": 2.5, "persistent inflation": 2.5,
        "inflation expectations": 1.5, "above target": 2.0,
        "unacceptably high": 2.5, "2 percent": 0.5,
        
        # Tightening language
        "tighten": 2.0, "tightening": 2.0, "restrictive": 2.0,
        "rate increase": 2.0, "raise rates": 2.0, "higher rates": 1.5,
        "remove accommodation": 2.0, "reduce accommodation": 2.0,
        "normalize": 1.0, "normalization": 1.0,
        
        # Economic strength
        "strong labor": 1.0, "tight labor market": 1.5,
        "solid growth": 1.0, "robust": 1.0, "overheating": 2.0,
        "demand exceeds": 1.5, "excess demand": 1.5,
        
        # Balance sheet
        "quantitative tightening": 2.0, "reduce balance sheet": 1.5,
        "runoff": 1.0, "shrink": 1.0,
    }
    
    # Dovish keywords (negative for rate hikes)
    DOVISH_KEYWORDS = {
        # Growth concerns
        "downside risks": -2.0, "slow": -1.0, "slowdown": -1.5,
        "recession": -2.5, "contraction": -2.0, "weakness": -1.5,
        "softening": -1.5, "deteriorating": -2.0,
        
        # Easing language
        "accommodate": 1.5, "accommodative": 1.5, "support": 1.0,
        "rate cut": -2.0, "reduce rates": -2.0, "lower rates": -2.0,
        "pause": -1.0, "patient": -1.5, "gradual": -0.5,
        "data dependent": -0.5,
        
        # Employment concerns
        "unemployment": -1.0, "job losses": -2.0, "layoffs": -2.0,
        "labor market softening": -2.0, "maximum employment": -0.5,
        
        # Crisis language
        "uncertainty": -1.0, "stress": -2.0, "turmoil": -2.5,
        "dislocations": -2.0, "emergency": -3.0, "extraordinary": -2.0,
        "systemic": -2.5, "crisis": -3.0,
        
        # Balance sheet
        "quantitative easing": -2.0, "asset purchases": -2.0,
        "expand balance sheet": -2.0, "liquidity": -1.0,
    }
    
    # Forward guidance indicators
    FORWARD_GUIDANCE = {
        # Rate direction signals
        "continued increases": 2.0,
        "further tightening": 2.0,
        "additional rate increases": 2.0,
        "ongoing increases": 2.0,
        "may be appropriate": 0.5,
        "likely be appropriate": 1.0,
        
        # Dovish forward guidance
        "lower rates": -2.0,
        "rate cuts": -2.0,
        "easing cycle": -2.0,
        "accommodation": 1.0,
        "support the economy": -1.5,
        
        # Uncertainty
        "data dependent": 0.0,
        "evolving outlook": 0.0,
        "assessing": 0.0,
        "monitor": -0.5,
        "prepared to adjust": -0.5,
    }
    
    def __init__(self, use_finbert: bool = True):
        """Initialize the sentiment analyzer."""
        self.use_finbert = use_finbert and TRANSFORMERS_AVAILABLE
        self.tokenizer = None
        self.model = None
        
        if self.use_finbert:
            self._load_finbert()
    
    def _load_finbert(self):
        """Load FinBERT model for financial sentiment."""
        try:
            logger.info("Loading FinBERT model...")
            # Use ProsusAI FinBERT - best for financial text
            self.tokenizer = AutoTokenizer.from_pretrained("ProsusAI/finbert")
            self.model = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")
            self.model.eval()
            logger.info("FinBERT loaded successfully")
        except Exception as e:
            logger.warning(f"Failed to load FinBERT: {e}")
            self.use_finbert = False
    
    def _finbert_sentiment(self, text: str) -> Tuple[float, float]:
        """
        Get FinBERT sentiment for text.
        
        Returns:
            (sentiment_score, confidence) where score is -1 (negative) to 1 (positive)
        """
        if not self.use_finbert or not self.tokenizer or not self.model:
            return 0.0, 0.0
        
        try:
            # Truncate to model's max length
            inputs = self.tokenizer(
                text, 
                return_tensors="pt", 
                truncation=True, 
                max_length=512
            )
            
            with torch.no_grad():
                outputs = self.model(**inputs)
                probs = torch.nn.functional.softmax(outputs.logits, dim=-1)
            
            # FinBERT labels: negative (0), neutral (1), positive (2)
            probs = probs[0].numpy()
            sentiment = probs[2] - probs[0]  # positive - negative
            confidence = max(probs)
            
            return float(sentiment), float(confidence)
            
        except Exception as e:
            logger.warning(f"FinBERT error: {e}")
            return 0.0, 0.0
    
    def _keyword_analysis(self, text: str) -> Dict[str, Any]:
        """
        Analyze text for hawkish/dovish keywords.
        
        Returns dict with scores and detected keywords.
        """
        text_lower = text.lower()
        
        hawkish_score = 0.0
        dovish_score = 0.0
        hawkish_found = []
        dovish_found = []
        
        # Count hawkish keywords
        for keyword, weight in self.HAWKISH_KEYWORDS.items():
            count = text_lower.count(keyword.lower())
            if count > 0:
                hawkish_score += weight * count
                hawkish_found.append(keyword)
        
        # Count dovish keywords (note: weights are negative)
        for keyword, weight in self.DOVISH_KEYWORDS.items():
            count = text_lower.count(keyword.lower())
            if count > 0:
                dovish_score += abs(weight) * count
                dovish_found.append(keyword)
        
        # Forward guidance
        rate_direction = 0.0
        for phrase, weight in self.FORWARD_GUIDANCE.items():
            if phrase.lower() in text_lower:
                rate_direction += weight
        
        return {
            "hawkish_score": hawkish_score,
            "dovish_score": dovish_score,
            "net_score": hawkish_score - dovish_score,
            "hawkish_keywords": hawkish_found,
            "dovish_keywords": dovish_found,
            "rate_direction": rate_direction,
        }
    
    def _extract_concerns(self, text: str) -> Dict[str, float]:
        """Extract specific concern levels from text."""
        text_lower = text.lower()
        
        # Inflation concern indicators
        inflation_terms = [
            "inflation", "prices", "price stability", "cpi", "pce",
            "cost of living", "purchasing power"
        ]
        inflation_concern = sum(
            text_lower.count(term) for term in inflation_terms
        ) / max(len(text_lower.split()), 1) * 100
        
        # Growth concern indicators
        growth_terms = [
            "growth", "gdp", "output", "recession", "slowdown",
            "economic activity", "expansion", "contraction"
        ]
        growth_concern = sum(
            text_lower.count(term) for term in growth_terms
        ) / max(len(text_lower.split()), 1) * 100
        
        # Employment focus
        employment_terms = [
            "employment", "unemployment", "jobs", "labor market",
            "workers", "hiring", "layoffs", "wages"
        ]
        employment_focus = sum(
            text_lower.count(term) for term in employment_terms
        ) / max(len(text_lower.split()), 1) * 100
        
        return {
            "inflation_concern": min(inflation_concern, 1.0),
            "growth_concern": min(growth_concern, 1.0),
            "employment_focus": min(employment_focus, 1.0),
        }
    
    def analyze(
        self, 
        text: str, 
        comm_date: date, 
        doc_type: str = "unknown"
    ) -> FedSentimentScore:
        """
        Analyze a Fed communication for sentiment.
        
        Args:
            text: The communication text
            comm_date: Date of the communication
            doc_type: Type (statement, minutes, speech)
            
        Returns:
            FedSentimentScore with all sentiment indicators
        """
        # FinBERT sentiment
        finbert_score, finbert_conf = self._finbert_sentiment(text[:5000])
        
        # Keyword analysis
        keyword_results = self._keyword_analysis(text)
        
        # Concern extraction
        concerns = self._extract_concerns(text)
        
        # Combine scores
        # Weight keyword analysis more heavily for Fed communications
        # because domain-specific keywords are very informative
        if finbert_conf > 0.5:
            # High confidence FinBERT - blend with keywords
            keyword_norm = keyword_results["net_score"] / 50.0  # Normalize
            keyword_norm = np.clip(keyword_norm, -1, 1)
            hawkish_score = 0.4 * finbert_score + 0.6 * keyword_norm
        else:
            # Low confidence or no FinBERT - use keywords only
            keyword_norm = keyword_results["net_score"] / 50.0
            hawkish_score = np.clip(keyword_norm, -1, 1)
        
        # Uncertainty from keyword density
        total_keywords = (
            keyword_results["hawkish_score"] + keyword_results["dovish_score"]
        )
        if total_keywords > 0:
            uncertainty = abs(
                keyword_results["hawkish_score"] - keyword_results["dovish_score"]
            ) / total_keywords
            uncertainty = 1.0 - uncertainty  # Higher when scores are close
        else:
            uncertainty = 0.5
        
        return FedSentimentScore(
            date=comm_date,
            doc_type=doc_type,
            hawkish_score=hawkish_score,
            uncertainty_score=uncertainty,
            inflation_concern=concerns["inflation_concern"],
            growth_concern=concerns["growth_concern"],
            employment_focus=concerns["employment_focus"],
            rate_direction=keyword_results["rate_direction"] / 10.0,  # Normalize
            hawkish_keywords=keyword_results["hawkish_keywords"],
            dovish_keywords=keyword_results["dovish_keywords"],
        )
    
    def analyze_batch(
        self, 
        documents: List[Tuple[str, date, str]]
    ) -> List[FedSentimentScore]:
        """
        Analyze multiple documents.
        
        Args:
            documents: List of (text, date, doc_type) tuples
            
        Returns:
            List of FedSentimentScore objects
        """
        results = []
        for text, comm_date, doc_type in documents:
            try:
                score = self.analyze(text, comm_date, doc_type)
                results.append(score)
            except Exception as e:
                logger.warning(f"Failed to analyze document from {comm_date}: {e}")
        
        return results
    
    def to_dataframe(self, scores: List[FedSentimentScore]) -> pd.DataFrame:
        """Convert sentiment scores to DataFrame."""
        data = []
        for s in scores:
            data.append({
                "date": s.date,
                "doc_type": s.doc_type,
                "hawkish_score": s.hawkish_score,
                "sentiment_type": s.sentiment_type.value,
                "uncertainty_score": s.uncertainty_score,
                "inflation_concern": s.inflation_concern,
                "growth_concern": s.growth_concern,
                "employment_focus": s.employment_focus,
                "rate_direction": s.rate_direction,
            })
        
        return pd.DataFrame(data)


# =============================================================================
# CLI / Demo
# =============================================================================

if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    
    print("=" * 60)
    print("FED SENTIMENT ANALYZER")
    print("=" * 60)
    
    # Initialize analyzer (without FinBERT for quick demo)
    analyzer = FedSentimentAnalyzer(use_finbert=False)
    
    # Sample FOMC texts for testing
    test_texts = [
        # Hawkish example (Dec 2022 style)
        ("""
        The Committee is strongly committed to returning inflation to its 2 percent 
        objective. Inflation remains elevated, reflecting supply and demand imbalances 
        related to the pandemic, higher food and energy prices, and broader price 
        pressures. The labor market remains tight. The Committee anticipates that 
        ongoing increases in the target range will be appropriate in order to attain 
        a stance of monetary policy that is sufficiently restrictive to return 
        inflation to 2 percent over time.
        """, date(2022, 12, 14), "fomc_statement"),
        
        # Dovish example (Mar 2020 style)
        ("""
        The coronavirus outbreak has harmed communities and disrupted economic 
        activity in many countries. Global financial conditions have also been 
        significantly affected. Available economic data show that the U.S. economy 
        came into this period on a strong footing. The Committee is prepared to 
        use its full range of tools to support the flow of credit to households 
        and businesses and thereby promote its maximum employment and price 
        stability goals.
        """, date(2020, 3, 15), "fomc_statement"),
        
        # Neutral/data-dependent example
        ("""
        Recent indicators suggest that economic activity has been expanding at a 
        moderate pace. Job gains have been solid in recent months, and the 
        unemployment rate has remained low. The Committee seeks to achieve 
        maximum employment and inflation at the rate of 2 percent over the 
        longer run. In determining the extent of future increases in the target 
        range, the Committee will take into account cumulative tightening of 
        monetary policy and the lags with which monetary policy affects economic 
        activity and inflation.
        """, date(2023, 6, 14), "fomc_statement"),
    ]
    
    print("\nAnalyzing sample Fed communications...\n")
    
    for text, comm_date, doc_type in test_texts:
        score = analyzer.analyze(text.strip(), comm_date, doc_type)
        
        print(f"Date: {comm_date}")
        print(f"Type: {doc_type}")
        print(f"Sentiment: {score.sentiment_type.value.upper()}")
        print(f"  Hawkish Score: {score.hawkish_score:+.3f}")
        print(f"  Rate Direction: {score.rate_direction:+.3f}")
        print(f"  Inflation Concern: {score.inflation_concern:.3f}")
        print(f"  Growth Concern: {score.growth_concern:.3f}")
        print(f"  Hawkish Keywords: {', '.join(score.hawkish_keywords[:5])}")
        print(f"  Dovish Keywords: {', '.join(score.dovish_keywords[:5])}")
        print()
    
    # Convert to DataFrame
    all_scores = [analyzer.analyze(t, d, dt) for t, d, dt in test_texts]
    df = analyzer.to_dataframe(all_scores)
    
    print("=" * 60)
    print("SENTIMENT SUMMARY")
    print("=" * 60)
    print(df.to_string(index=False))
    
    print("\n" + "=" * 60)
    print("Done! Sentiment analyzer is ready for Fed communications.")
    print("=" * 60)

