"""Percentile-based threshold helpers for regime classification.

Provides hybrid absolute/percentile threshold checking for adaptive regime classification.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from loguru import logger

from .percentile_calculator import HistoricalPercentileCalculator


def check_percentile_threshold(
    percentile_calculator: Optional[HistoricalPercentileCalculator],
    indicator: str,
    current_value: float,
    percentile_threshold: float,
    absolute_threshold: Optional[float],
    timestamp: datetime,
    use_percentile: bool = True,
) -> bool:
    """
    Check if indicator meets threshold using percentile or absolute value.
    
    Hybrid approach:
    - If percentile_calculator available and use_percentile=True: Use percentile
    - Otherwise: Use absolute threshold
    
    Args:
        percentile_calculator: Percentile calculator instance (optional)
        indicator: Indicator name (e.g., "move_index", "vix")
        current_value: Current indicator value
        percentile_threshold: Percentile threshold (0-100, e.g., 90 for 90th percentile)
        absolute_threshold: Absolute threshold (fallback if percentile unavailable)
        timestamp: Current timestamp
        use_percentile: Whether to prefer percentile over absolute (default: True)
    
    Returns:
        True if threshold met, False otherwise
    """
    # Try percentile first if enabled and calculator available
    if use_percentile and percentile_calculator is not None:
        try:
            percentile = percentile_calculator.calculate_percentile(
                indicator=indicator,
                current_value=current_value,
                timestamp=timestamp,
            )
            
            # Check if percentile meets threshold
            if percentile >= percentile_threshold:
                logger.debug(
                    f"{indicator} percentile check: {percentile:.1f}% >= {percentile_threshold}% "
                    f"(value={current_value:.2f})"
                )
                return True
            else:
                logger.debug(
                    f"{indicator} percentile check: {percentile:.1f}% < {percentile_threshold}% "
                    f"(value={current_value:.2f})"
                )
                return False
        except Exception as e:
            logger.warning(
                f"Percentile calculation failed for {indicator}: {e}. "
                f"Falling back to absolute threshold."
            )
            # Fall through to absolute threshold
    
    # Fallback to absolute threshold
    if absolute_threshold is not None:
        result = current_value >= absolute_threshold
        logger.debug(
            f"{indicator} absolute check: {current_value:.2f} >= {absolute_threshold:.2f} = {result}"
        )
        return result
    
    # No threshold available
    logger.warning(f"No threshold available for {indicator} (percentile or absolute)")
    return False


def check_percentile_threshold_less_than(
    percentile_calculator: Optional[HistoricalPercentileCalculator],
    indicator: str,
    current_value: float,
    percentile_threshold: float,
    absolute_threshold: Optional[float],
    timestamp: datetime,
    use_percentile: bool = True,
) -> bool:
    """
    Check if indicator is less than threshold using percentile or absolute value.
    
    Args:
        percentile_calculator: Percentile calculator instance (optional)
        indicator: Indicator name
        current_value: Current indicator value
        percentile_threshold: Percentile threshold (0-100)
        absolute_threshold: Absolute threshold (fallback)
        timestamp: Current timestamp
        use_percentile: Whether to prefer percentile (default: True)
    
    Returns:
        True if current value is less than threshold, False otherwise
    """
    # Try percentile first if enabled and calculator available
    if use_percentile and percentile_calculator is not None:
        try:
            percentile = percentile_calculator.calculate_percentile(
                indicator=indicator,
                current_value=current_value,
                timestamp=timestamp,
            )
            
            # Check if percentile is less than threshold
            if percentile < percentile_threshold:
                logger.debug(
                    f"{indicator} percentile check: {percentile:.1f}% < {percentile_threshold}% "
                    f"(value={current_value:.2f})"
                )
                return True
            else:
                logger.debug(
                    f"{indicator} percentile check: {percentile:.1f}% >= {percentile_threshold}% "
                    f"(value={current_value:.2f})"
                )
                return False
        except Exception as e:
            logger.warning(
                f"Percentile calculation failed for {indicator}: {e}. "
                f"Falling back to absolute threshold."
            )
    
    # Fallback to absolute threshold
    if absolute_threshold is not None:
        result = current_value < absolute_threshold
        logger.debug(
            f"{indicator} absolute check: {current_value:.2f} < {absolute_threshold:.2f} = {result}"
        )
        return result
    
    # No threshold available
    logger.warning(f"No threshold available for {indicator} (percentile or absolute)")
    return False


def get_indicator_percentile(
    percentile_calculator: Optional[HistoricalPercentileCalculator],
    indicator: str,
    current_value: float,
    timestamp: datetime,
) -> Optional[float]:
    """
    Get percentile rank of indicator value.
    
    Args:
        percentile_calculator: Percentile calculator instance (optional)
        indicator: Indicator name
        current_value: Current indicator value
        timestamp: Current timestamp
    
    Returns:
        Percentile rank (0-100) or None if unavailable
    """
    if percentile_calculator is None:
        return None
    
    try:
        percentile = percentile_calculator.calculate_percentile(
            indicator=indicator,
            current_value=current_value,
            timestamp=timestamp,
        )
        return percentile
    except Exception as e:
        logger.debug(f"Could not calculate percentile for {indicator}: {e}")
        return None

