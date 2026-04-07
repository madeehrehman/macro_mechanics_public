"""Test percentile integration in regime classification."""

from __future__ import annotations

from datetime import datetime, timezone
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from macro_mechanics.wealth_effect.models import calculate_market_regime
from macro_mechanics.wealth_effect.percentile_calculator import HistoricalPercentileCalculator
from macro_mechanics.config import DatabaseSettings


def test_percentile_integration():
    """Test that percentile-based thresholds work correctly."""
    print("=" * 80)
    print("Percentile Integration Test")
    print("=" * 80)
    print()
    
    # Create mock database settings
    database_settings = DatabaseSettings(
        host="localhost",
        port=5432,
        database="test",
        user="test",
        password="test",
    )
    
    # Test 1: Without percentile calculator (absolute thresholds)
    print("Test 1: Without Percentile Calculator (Absolute Thresholds)")
    print("-" * 80)
    
    regime, desc, conf = calculate_market_regime(
        move_index=164.0,
        fed_funds=0.25,
        yield_2y=0.35,
        correlation_20d=-0.5,
        cpi_headline_yoy=1.5,
        cpi_core_yoy=2.1,
        spread_2y_10y=0.8,
        spread_3m_10y=0.95,
        vix=82.69,
        spy_return=-2.93,
        percentile_calculator=None,  # No percentile calculator
        use_percentiles=False,
    )
    
    assert regime == "LIQUIDITY_CRISIS"
    print(f"[PASS] Without percentiles: {regime} (absolute threshold: MOVE >= 160)")
    print()
    
    # Test 2: With percentile calculator (but percentiles disabled)
    print("Test 2: With Percentile Calculator (But Disabled)")
    print("-" * 80)
    
    percentile_calc = HistoricalPercentileCalculator(database_settings)
    
    regime, desc, conf = calculate_market_regime(
        move_index=164.0,
        fed_funds=0.25,
        yield_2y=0.35,
        correlation_20d=-0.5,
        cpi_headline_yoy=1.5,
        cpi_core_yoy=2.1,
        spread_2y_10y=0.8,
        spread_3m_10y=0.95,
        vix=82.69,
        spy_return=-2.93,
        percentile_calculator=percentile_calc,
        use_percentiles=False,  # Disabled
    )
    
    assert regime == "LIQUIDITY_CRISIS"
    print(f"[PASS] Percentiles disabled: {regime} (uses absolute thresholds)")
    print()
    
    # Test 3: With percentile calculator (enabled, but may fallback)
    print("Test 3: With Percentile Calculator (Enabled)")
    print("-" * 80)
    print("Note: Percentile calculation requires historical data.")
    print("If data unavailable, will fallback to absolute thresholds.")
    print()
    
    regime, desc, conf = calculate_market_regime(
        move_index=164.0,
        fed_funds=0.25,
        yield_2y=0.35,
        correlation_20d=-0.5,
        cpi_headline_yoy=1.5,
        cpi_core_yoy=2.1,
        spread_2y_10y=0.8,
        spread_3m_10y=0.95,
        vix=82.69,
        spy_return=-2.93,
        percentile_calculator=percentile_calc,
        use_percentiles=True,  # Enabled
        timestamp=datetime.now(timezone.utc),
    )
    
    # Should still classify correctly (either via percentile or fallback)
    assert regime == "LIQUIDITY_CRISIS"
    print(f"[PASS] With percentiles enabled: {regime}")
    print("      (May use percentile or fallback to absolute)")
    print()
    
    # Test 4: Function signature compatibility
    print("Test 4: Backward Compatibility")
    print("-" * 80)
    
    # Old call (without percentile parameters) should still work
    regime, desc, conf = calculate_market_regime(
        move_index=164.0,
        fed_funds=0.25,
        yield_2y=0.35,
        correlation_20d=-0.5,
        cpi_headline_yoy=1.5,
        cpi_core_yoy=2.1,
        spread_2y_10y=0.8,
        spread_3m_10y=0.95,
        vix=82.69,
        spy_return=-2.93,
        # No percentile_calculator or timestamp - should work
    )
    
    assert regime == "LIQUIDITY_CRISIS"
    print(f"[PASS] Backward compatible: {regime} (works without percentile params)")
    print()
    
    print("=" * 80)
    print("[PASS] All percentile integration tests passed!")
    print("=" * 80)


if __name__ == "__main__":
    test_percentile_integration()

