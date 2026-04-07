"""Regime persistence tracker for preventing whipsaws.

Regimes should persist for weeks/months, not flip daily. This module
implements hysteresis logic to ensure stable regime classifications.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from loguru import logger


@dataclass
class RegimeState:
    """Represents a regime state at a point in time."""
    
    regime_name: str
    confidence: float  # 0.0-1.0
    timestamp: datetime
    indicators_snapshot: Optional[dict] = None  # For debugging/analysis
    
    def __repr__(self) -> str:
        return (
            f"RegimeState(regime={self.regime_name}, "
            f"confidence={self.confidence:.2f}, "
            f"timestamp={self.timestamp.strftime('%Y-%m-%d')})"
        )


class RegimePersistenceTracker:
    """
    Tracks regime history and applies smoothing/hysteresis to prevent whipsaws.
    
    Key features:
    1. Minimum persistence: Regime must persist for N days before switching
    2. Hysteresis: Once in a regime, require stronger evidence to leave
    3. Confidence averaging: Use EMA of confidence scores
    4. Transition detection: Identify when regime is changing
    """
    
    def __init__(
        self,
        min_persistence_days: int = 5,
        confidence_ema_alpha: float = 0.3,
        hysteresis_factor: float = 0.1,
    ):
        """
        Initialize persistence tracker.
        
        Args:
            min_persistence_days: Minimum days regime must persist before switching
            confidence_ema_alpha: EMA smoothing factor for confidence (0-1, lower = more smoothing)
            hysteresis_factor: Hysteresis strength (0-1, higher = more stickiness)
        """
        self.min_persistence_days = min_persistence_days
        self.confidence_ema_alpha = confidence_ema_alpha
        self.hysteresis_factor = hysteresis_factor
        
        # Regime history (most recent first)
        self.regime_history: List[RegimeState] = []
        
        # Current smoothed regime
        self.current_regime: Optional[str] = None
        self.current_confidence: float = 0.0
        self.regime_start_date: Optional[datetime] = None
    
    def update(
        self,
        new_regime: str,
        confidence: float,
        timestamp: datetime,
        indicators_snapshot: Optional[dict] = None,
    ) -> RegimeState:
        """
        Update with new regime classification and apply persistence logic.
        
        Args:
            new_regime: Newly classified regime
            confidence: Confidence score (0.0-1.0)
            timestamp: Timestamp of classification
            indicators_snapshot: Optional snapshot of indicators for debugging
        
        Returns:
            RegimeState after applying persistence logic
        """
        # Add to history
        new_state = RegimeState(
            regime_name=new_regime,
            confidence=confidence,
            timestamp=timestamp,
            indicators_snapshot=indicators_snapshot,
        )
        self.regime_history.append(new_state)
        
        # Keep only recent history (last 90 days)
        cutoff = timestamp - timedelta(days=90)
        self.regime_history = [
            s for s in self.regime_history if s.timestamp >= cutoff
        ]
        
        # Apply persistence logic
        smoothed_regime, smoothed_confidence = self._apply_persistence(
            new_regime, confidence, timestamp
        )
        
        # Update current state
        if smoothed_regime != self.current_regime:
            # Regime changed
            self.current_regime = smoothed_regime
            self.regime_start_date = timestamp
            logger.info(
                f"Regime changed: {self._get_previous_regime()} -> {smoothed_regime} "
                f"(confidence={smoothed_confidence:.2f})"
            )
        else:
            # Same regime, update confidence
            self.current_confidence = smoothed_confidence
        
        return RegimeState(
            regime_name=smoothed_regime,
            confidence=smoothed_confidence,
            timestamp=timestamp,
            indicators_snapshot=indicators_snapshot,
        )
    
    def _apply_persistence(
        self,
        new_regime: str,
        confidence: float,
        timestamp: datetime,
    ) -> tuple[str, float]:
        """
        Apply persistence logic to regime classification.
        
        Returns:
            (smoothed_regime, smoothed_confidence)
        """
        # If no current regime, accept new one
        if self.current_regime is None:
            return new_regime, confidence
        
        # If same regime, just update confidence with EMA
        if new_regime == self.current_regime:
            # Exponential moving average of confidence
            if self.current_confidence > 0:
                smoothed_confidence = (
                    self.confidence_ema_alpha * confidence
                    + (1 - self.confidence_ema_alpha) * self.current_confidence
                )
            else:
                smoothed_confidence = confidence
            
            return new_regime, smoothed_confidence
        
        # Different regime - check persistence requirements
        days_in_current_regime = self._get_days_in_current_regime(timestamp)
        
        if days_in_current_regime < self.min_persistence_days:
            # Not enough persistence, stick with current regime
            # But reduce confidence to signal uncertainty
            reduced_confidence = self.current_confidence * (1 - self.hysteresis_factor)
            logger.debug(
                f"Regime change blocked: {self.current_regime} -> {new_regime} "
                f"(only {days_in_current_regime:.1f} days in current regime, "
                f"need {self.min_persistence_days} days)"
            )
            return self.current_regime, reduced_confidence
        
        # Check if new regime has high enough confidence
        # Apply hysteresis: require higher confidence to switch
        required_confidence = 0.5 + (self.hysteresis_factor * 0.3)  # 0.5-0.8
        
        if confidence < required_confidence:
            # Not confident enough to switch
            logger.debug(
                f"Regime change blocked: {self.current_regime} -> {new_regime} "
                f"(confidence={confidence:.2f} < required={required_confidence:.2f})"
            )
            return self.current_regime, self.current_confidence * 0.9
        
        # Regime change allowed
        return new_regime, confidence
    
    def _get_days_in_current_regime(self, timestamp: datetime) -> float:
        """Get number of days in current regime."""
        if self.regime_start_date is None:
            return 0.0
        
        delta = timestamp - self.regime_start_date
        return delta.total_seconds() / (24 * 3600)  # Convert to days
    
    def _get_previous_regime(self) -> str:
        """Get previous regime name."""
        if self.current_regime is None:
            return "NONE"
        return self.current_regime
    
    def get_current_regime(self) -> Optional[RegimeState]:
        """Get current smoothed regime state."""
        if self.current_regime is None:
            return None
        
        return RegimeState(
            regime_name=self.current_regime,
            confidence=self.current_confidence,
            timestamp=datetime.now(timezone.utc),
        )
    
    def detect_transition(
        self,
        new_regime: str,
        confidence: float,
        timestamp: datetime,
    ) -> tuple[bool, float]:
        """
        Detect if regime transition is occurring.
        
        Args:
            new_regime: Newly classified regime
            confidence: Confidence score
            timestamp: Timestamp
        
        Returns:
            (is_transitioning, transition_confidence)
        """
        if self.current_regime is None:
            return False, 0.0
        
        if new_regime == self.current_regime:
            return False, 0.0
        
        # Check if we're in transition period
        days_in_current = self._get_days_in_current_regime(timestamp)
        
        # Transition if:
        # 1. New regime different from current
        # 2. New regime has decent confidence (>0.6)
        # 3. We've been in current regime for a while (not just starting)
        is_transitioning = (
            new_regime != self.current_regime
            and confidence > 0.6
            and days_in_current > 1.0
        )
        
        transition_confidence = confidence if is_transitioning else 0.0
        
        return is_transitioning, transition_confidence
    
    def get_regime_history(
        self,
        days: Optional[int] = None,
    ) -> List[RegimeState]:
        """
        Get regime history.
        
        Args:
            days: Number of days to look back (None = all)
        
        Returns:
            List of RegimeState objects (most recent first)
        """
        if days is None:
            return self.regime_history.copy()
        
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        return [
            s for s in self.regime_history if s.timestamp >= cutoff
        ]
    
    def reset(self) -> None:
        """Reset tracker (clear history)."""
        self.regime_history.clear()
        self.current_regime = None
        self.current_confidence = 0.0
        self.regime_start_date = None

