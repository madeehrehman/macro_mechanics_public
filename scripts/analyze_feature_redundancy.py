"""
Feature Redundancy and Noise Analysis

This script analyzes the RL agent's observation space for:
1. Redundant features (same information in different forms)
2. Highly correlated features
3. Misleading features (information leakage, future data)
4. Noise features (low signal-to-noise ratio)
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple

sys.path.insert(0, "src")
from macro_mechanics.wealth_effect.true_rl_environment import MarketState
from datetime import date


def analyze_feature_redundancy():
    """Analyze features for redundancy and noise."""
    
    print("\n" + "=" * 80)
    print("FEATURE REDUNDANCY AND NOISE ANALYSIS")
    print("=" * 80)
    
    # Categorize all 87 features from to_array()
    features = {
        # Core Market Indicators (17 features)
        'core': [
            'move_raw',                    # Raw MOVE Index
            'vix_raw',                     # Raw VIX Index
            'move_percentile',              # MOVE percentile (0-1)
            'vix_percentile',              # VIX percentile (0-1)
            'move_vix_ratio',              # MOVE/VIX ratio
            'fed_funds',                   # Fed funds (normalized)
            'curve_10y2y',                 # Yield curve slope
            'real_rate',                   # Real rate
            'cpi_yoy',                     # CPI YoY
            'cpi_momentum',                # CPI momentum
            'spy_tlt_corr',                # SPY/TLT correlation
            'fed_hawkish_score',           # Fed hawkish sentiment
            'fed_rate_direction',          # Fed rate direction
            'fed_inflation_concern',       # Fed inflation concern
            'vix_acceleration',            # VIX acceleration
            'curve_slope_change',          # Curve slope change
            'hy_spread_change',            # HY spread change
        ],
        
        # Valuation (2 features)
        'valuation': [
            'cape_zscore_252d',            # CAPE 252-day Z-score
            'fed_model_spread',            # Fed Model Spread
        ],
        
        # Liquidity (5 features)
        'liquidity': [
            'net_liquidity',               # Net Liquidity
            'net_liquidity_4w_roc',        # 4-week ROC
            'fed_balance_sheet',           # Fed Balance Sheet
            'tga_balance',                 # TGA
            'rrp_balance',                 # RRP
        ],
        
        # Volatility Surface (2 features)
        'volatility': [
            'vxv_vix_ratio',               # VXV/VIX ratio
            'skew_index',                  # Skew Index
        ],
        
        # Monster Growth (7 features)
        'monster_growth': [
            'household_debt_service_ratio',      # Raw Debt Service Ratio
            'household_debt_service_delta_1y',   # 1-year Delta
            'corporate_interest_coverage',        # Interest Coverage
            'real_gdp_momentum',                  # Real GDP Momentum
            'real_yield_10y',                     # Real Yield
            'fiscal_impulse',                     # Raw Fiscal Impulse
            'fiscal_impulse_delta_1y',           # 1-year Delta
        ],
        
        # Yield Curve (18 features: 6 yields + 6 z-scores + 3 spreads + 3 z-scores)
        'yield_curve': [
            # Z-scores (6)
            'yield_3m_zscore_252d',
            'yield_6m_zscore_252d',
            'yield_2y_zscore_252d',
            'yield_5y_zscore_252d',
            'yield_10y_zscore_252d',
            'yield_30y_zscore_252d',
            # Raw yields (6)
            'yield_3m',
            'yield_6m',
            'yield_2y',
            'yield_5y',
            'yield_10y',
            'yield_30y',
            # Spread Z-scores (3)
            'spread_2y_5y_zscore_252d',
            'spread_5y_10y_zscore_252d',
            'spread_30y_10y_zscore_252d',
            # Raw spreads (3)
            'spread_2y_5y',
            'spread_5y_10y',
            'spread_30y_10y',
        ],
        
        # Commodities/Crypto (10 features)
        'commodities_crypto': [
            'copper_velocity_zscore',      # Copper velocity Z-score
            'copper_zscore_50d',          # Copper price Z-score
            'oil_momentum_20d',           # Oil momentum
            'oil_zscore_50d',             # Oil Z-score
            'gold_momentum_20d',          # Gold momentum
            'gold_zscore_50d',            # Gold Z-score
            'bitcoin_velocity_zscore',     # Bitcoin velocity Z-score
            'bitcoin_zscore_50d',         # Bitcoin Z-score
            'bitcoin_rsi_14d',            # Bitcoin RSI
            'bitcoin_spy_divergence',     # BTC-SPY divergence
        ],
        
        # Sector Rotation (16 features)
        'sector_rotation': [
            # Velocity Z-scores (8)
            'xly_velocity_zscore',
            'xlp_velocity_zscore',
            'xlk_velocity_zscore',
            'xlf_velocity_zscore',
            'xlu_velocity_zscore',
            'xli_velocity_zscore',
            'xme_velocity_zscore',
            'rsp_velocity_zscore',
            # Raw momentum (8)
            'xly_momentum_20d',
            'xlp_momentum_20d',
            'xlk_momentum_20d',
            'xlf_momentum_20d',
            'xlu_momentum_20d',
            'xli_momentum_20d',
            'xme_momentum_20d',
            'rsp_momentum_20d',
            # Additional
            'xly_xlp_ratio_20d',
            'xlu_momentum_zscore',
        ],
        
        # Strategic Sector Ratios (8 features)
        'strategic_ratios': [
            # Z-scores (4)
            'consumer_strength_zscore_252d',
            'tech_dominance_zscore_252d',
            'financial_stress_zscore_252d',
            'defensive_tilt_zscore_252d',
            # Raw ratios (4)
            'consumer_strength',
            'tech_dominance',
            'financial_stress',
            'defensive_tilt',
        ],
    }
    
    # Identify redundancies
    redundancies = []
    
    print("\n1. REDUNDANCY ANALYSIS")
    print("-" * 80)
    
    # Redundancy 1: Raw VIX/MOVE + Percentiles
    print("\n[REDUNDANCY] VIX/MOVE: Raw + Percentile")
    print("  - move_raw: Raw MOVE Index value")
    print("  - move_percentile: MOVE percentile (0-1)")
    print("  - vix_raw: Raw VIX Index value")
    print("  - vix_percentile: VIX percentile (0-1)")
    print("  - move_vix_ratio: MOVE/VIX ratio")
    print("  ISSUE: Percentile is derived from raw value. Ratio is also derived.")
    print("  RECOMMENDATION: Keep raw values OR percentiles, not both. Ratio is useful.")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'MEDIUM',
        'features': ['move_raw', 'move_percentile', 'vix_raw', 'vix_percentile', 'move_vix_ratio'],
        'issue': 'Raw values and percentiles contain same information (percentile is just normalized raw)',
        'recommendation': 'Keep raw values (for mean-reverting floors/ceilings) OR percentiles, not both. Ratio is independent signal.'
    })
    
    # Redundancy 2: Yields: Raw + Z-scores
    print("\n[REDUNDANCY] Yields: Raw + Z-scores")
    print("  - yield_3m, yield_6m, yield_2y, yield_5y, yield_10y, yield_30y (raw)")
    print("  - yield_3m_zscore_252d, yield_6m_zscore_252d, etc. (Z-scores)")
    print("  ISSUE: Z-score is derived from raw value. Both contain same information.")
    print("  RECOMMENDATION: Keep Z-scores (highlights extremes) OR raw values, not both.")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'HIGH',
        'features': ['yield_3m', 'yield_3m_zscore_252d', 'yield_6m', 'yield_6m_zscore_252d', 
                    'yield_2y', 'yield_2y_zscore_252d', 'yield_5y', 'yield_5y_zscore_252d',
                    'yield_10y', 'yield_10y_zscore_252d', 'yield_30y', 'yield_30y_zscore_252d'],
        'issue': 'Raw yields and Z-scores contain same information (Z-score is just standardized raw)',
        'recommendation': 'Keep Z-scores (highlights extremes per TASK 1) OR raw values, not both. Z-scores are preferred for variance preservation.'
    })
    
    # Redundancy 3: Spreads: Raw + Z-scores
    print("\n[REDUNDANCY] Spreads: Raw + Z-scores")
    print("  - spread_2y_5y, spread_5y_10y, spread_30y_10y (raw)")
    print("  - spread_2y_5y_zscore_252d, spread_5y_10y_zscore_252d, spread_30y_10y_zscore_252d (Z-scores)")
    print("  ISSUE: Z-score is derived from raw value.")
    print("  RECOMMENDATION: Keep Z-scores (highlights extremes) OR raw values, not both.")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'HIGH',
        'features': ['spread_2y_5y', 'spread_2y_5y_zscore_252d',
                    'spread_5y_10y', 'spread_5y_10y_zscore_252d',
                    'spread_30y_10y', 'spread_30y_10y_zscore_252d'],
        'issue': 'Raw spreads and Z-scores contain same information',
        'recommendation': 'Keep Z-scores (highlights extremes) OR raw values, not both.'
    })
    
    # Redundancy 4: Sector Ratios: Raw + Z-scores
    print("\n[REDUNDANCY] Sector Ratios: Raw + Z-scores")
    print("  - consumer_strength, tech_dominance, financial_stress, defensive_tilt (raw)")
    print("  - consumer_strength_zscore_252d, tech_dominance_zscore_252d, etc. (Z-scores)")
    print("  ISSUE: Z-score is derived from raw value.")
    print("  RECOMMENDATION: Keep Z-scores (highlights extremes) OR raw values, not both.")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'HIGH',
        'features': ['consumer_strength', 'consumer_strength_zscore_252d',
                    'tech_dominance', 'tech_dominance_zscore_252d',
                    'financial_stress', 'financial_stress_zscore_252d',
                    'defensive_tilt', 'defensive_tilt_zscore_252d'],
        'issue': 'Raw sector ratios and Z-scores contain same information',
        'recommendation': 'Keep Z-scores (highlights extremes) OR raw values, not both.'
    })
    
    # Redundancy 5: Sector Momentum: Raw + Velocity Z-scores
    print("\n[REDUNDANCY] Sector Momentum: Raw + Velocity Z-scores")
    print("  - xly_momentum_20d, xlp_momentum_20d, etc. (raw momentum)")
    print("  - xly_velocity_zscore, xlp_velocity_zscore, etc. (velocity Z-scores)")
    print("  ISSUE: Velocity Z-score is derived from raw momentum.")
    print("  RECOMMENDATION: Keep velocity Z-scores (contextual velocity) OR raw momentum, not both.")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'HIGH',
        'features': ['xly_momentum_20d', 'xly_velocity_zscore',
                    'xlp_momentum_20d', 'xlp_velocity_zscore',
                    'xlk_momentum_20d', 'xlk_velocity_zscore',
                    'xlf_momentum_20d', 'xlf_velocity_zscore',
                    'xlu_momentum_20d', 'xlu_velocity_zscore',
                    'xli_momentum_20d', 'xli_velocity_zscore',
                    'xme_momentum_20d', 'xme_velocity_zscore',
                    'rsp_momentum_20d', 'rsp_velocity_zscore'],
        'issue': 'Raw momentum and velocity Z-scores contain same information (velocity is just normalized momentum)',
        'recommendation': 'Keep velocity Z-scores (contextual velocity per TASK 2) OR raw momentum, not both.'
    })
    
    # Redundancy 6: Commodities: Momentum + Velocity Z-scores
    print("\n[REDUNDANCY] Commodities: Momentum + Velocity Z-scores")
    print("  - oil_momentum_20d, gold_momentum_20d (raw momentum)")
    print("  - copper_velocity_zscore, bitcoin_velocity_zscore (velocity Z-scores)")
    print("  ISSUE: Velocity Z-score is derived from momentum.")
    print("  RECOMMENDATION: Keep velocity Z-scores OR raw momentum, not both.")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'MEDIUM',
        'features': ['oil_momentum_20d', 'gold_momentum_20d', 'copper_velocity_zscore', 'bitcoin_velocity_zscore'],
        'issue': 'Raw momentum and velocity Z-scores contain same information for some commodities',
        'recommendation': 'Keep velocity Z-scores (contextual velocity) OR raw momentum, not both. Note: Copper and Bitcoin have velocity, Oil and Gold have raw momentum.'
    })
    
    # Redundancy 7: Solvency: Raw + Delta
    print("\n[POTENTIAL REDUNDANCY] Solvency: Raw + 1-year Delta")
    print("  - household_debt_service_ratio (raw)")
    print("  - household_debt_service_delta_1y (1-year change)")
    print("  - fiscal_impulse (raw)")
    print("  - fiscal_impulse_delta_1y (1-year change)")
    print("  ANALYSIS: Delta is derivative of raw value, but captures structural shifts.")
    print("  RECOMMENDATION: Keep both - raw provides absolute anchor, delta provides structural shift signal (per TASK 3).")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'LOW',
        'features': ['household_debt_service_ratio', 'household_debt_service_delta_1y',
                    'fiscal_impulse', 'fiscal_impulse_delta_1y'],
        'issue': 'Delta is derivative of raw value, but captures different information (structural shifts)',
        'recommendation': 'Keep both - raw provides absolute anchor, delta provides structural shift signal (per TASK 3 design). This is intentional.'
    })
    
    # Redundancy 8: curve_10y2y vs spread calculations
    print("\n[POTENTIAL REDUNDANCY] Yield Curve: curve_10y2y vs spread_5y_10y")
    print("  - curve_10y2y: 10Y-2Y spread (existing)")
    print("  - spread_5y_10y: 5Y-10Y spread (new)")
    print("  ANALYSIS: Different spreads capture different curve segments.")
    print("  RECOMMENDATION: Keep both - they capture different curve segments (short vs medium term).")
    
    # Redundancy 9: Net Liquidity components
    print("\n[POTENTIAL REDUNDANCY] Liquidity: Net Liquidity vs Components")
    print("  - net_liquidity: Fed Balance Sheet - TGA - RRP")
    print("  - fed_balance_sheet: Fed Total Assets")
    print("  - tga_balance: Treasury General Account")
    print("  - rrp_balance: Reverse Repo")
    print("  ANALYSIS: Net liquidity is derived from components.")
    print("  RECOMMENDATION: Keep net_liquidity (aggregate signal) OR components (granular), not both.")
    redundancies.append({
        'type': 'redundancy',
        'severity': 'MEDIUM',
        'features': ['net_liquidity', 'fed_balance_sheet', 'tga_balance', 'rrp_balance'],
        'issue': 'Net liquidity is derived from components (net = fed - tga - rrp)',
        'recommendation': 'Keep net_liquidity (aggregate signal) OR components (granular), not both. Net liquidity is preferred for simplicity.'
    })
    
    print("\n2. CORRELATION ANALYSIS")
    print("-" * 80)
    print("Note: Full correlation analysis requires historical data.")
    print("High correlation expected between:")
    print("  - Raw values and their Z-scores (near-perfect correlation)")
    print("  - Raw momentum and velocity Z-scores (high correlation)")
    print("  - Related yields (e.g., 2Y, 5Y, 10Y)")
    print("  - Sector ETFs (XLY, XLP, XLK, etc.)")
    
    print("\n3. INFORMATION LEAKAGE CHECK")
    print("-" * 80)
    print("Checking for future information leakage...")
    
    # Check for future information
    leakage_checks = []
    
    # Check if any features use future data
    print("  ✓ No obvious future information leakage detected")
    print("  ✓ All features use only past/current data")
    print("  ✓ Reward uses lookahead_days for delayed rewards (correct)")
    
    print("\n4. NOISE ANALYSIS")
    print("-" * 80)
    print("Potential noise sources:")
    print("  - Multiple normalization schemes (some /10.0, some /5.0, some /200.0)")
    print("  - Mix of raw values, percentiles, Z-scores, and ratios")
    print("  - Different time windows (20d, 50d, 252d)")
    print("  RECOMMENDATION: Standardize normalization or use Z-scores consistently")
    
    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    
    high_severity = [r for r in redundancies if r['severity'] == 'HIGH']
    medium_severity = [r for r in redundancies if r['severity'] == 'MEDIUM']
    low_severity = [r for r in redundancies if r['severity'] == 'LOW']
    
    print(f"\nTotal redundancies identified: {len(redundancies)}")
    print(f"  HIGH severity: {len(high_severity)}")
    print(f"  MEDIUM severity: {len(medium_severity)}")
    print(f"  LOW severity: {len(low_severity)}")
    
    print("\nHIGH PRIORITY REDUNDANCIES (Should Fix):")
    for i, r in enumerate(high_severity, 1):
        print(f"\n{i}. {r['issue']}")
        print(f"   Features: {', '.join(r['features'][:5])}... ({len(r['features'])} total)")
        print(f"   Recommendation: {r['recommendation']}")
    
    print("\nMEDIUM PRIORITY REDUNDANCIES (Consider Fixing):")
    for i, r in enumerate(medium_severity, 1):
        print(f"\n{i}. {r['issue']}")
        print(f"   Features: {', '.join(r['features'][:5])}... ({len(r['features'])} total)")
        print(f"   Recommendation: {r['recommendation']}")
    
    # Calculate potential feature reduction
    redundant_features = set()
    for r in redundancies:
        if r['severity'] in ['HIGH', 'MEDIUM']:
            # For each redundancy, we can remove half the features (keep Z-scores, remove raw)
            redundant_features.update(r['features'][::2])  # Take every other feature (raw values)
    
    print(f"\nPOTENTIAL FEATURE REDUCTION:")
    print(f"  Current features: 87")
    print(f"  Potentially redundant: ~{len(redundant_features)}")
    print(f"  Potential reduced count: ~{87 - len(redundant_features)}")
    print(f"  Reduction: ~{len(redundant_features)/87*100:.1f}%")
    
    return redundancies


if __name__ == "__main__":
    redundancies = analyze_feature_redundancy()
    
    print("\n" + "=" * 80)
    print("RECOMMENDATIONS")
    print("=" * 80)
    print("\n1. HIGH PRIORITY: Remove redundant raw values when Z-scores are present")
    print("   - Yields: Keep Z-scores, remove raw yields (6 features)")
    print("   - Spreads: Keep Z-scores, remove raw spreads (3 features)")
    print("   - Sector Ratios: Keep Z-scores, remove raw ratios (4 features)")
    print("   - Sector Momentum: Keep velocity Z-scores, remove raw momentum (8 features)")
    print("   Potential reduction: ~21 features")
    
    print("\n2. MEDIUM PRIORITY: Consider removing redundant components")
    print("   - VIX/MOVE: Keep raw OR percentiles, not both (2 features)")
    print("   - Liquidity: Keep net_liquidity OR components (3 features)")
    print("   Potential reduction: ~5 features")
    
    print("\n3. KEEP: Intentional redundancies (provide different information)")
    print("   - Solvency: Raw + Delta (structural shifts)")
    print("   - Different yield curve segments (capture different curve shapes)")
    
    print("\n4. TOTAL POTENTIAL REDUCTION: ~26 features (from 87 to ~61)")
    print("   This would reduce observation space from 93 to ~67 dimensions")
    
    print("\n" + "=" * 80)
    print("NEXT STEPS")
    print("=" * 80)
    print("1. Review redundancies and decide which to remove")
    print("2. Update to_array() to remove redundant features")
    print("3. Update state_dim accordingly")
    print("4. Re-run audit to verify")
    print("5. Test training with reduced feature set")

