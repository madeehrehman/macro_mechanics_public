# PRIORITY 4: BOND_BEAR_MARKET - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the BOND_BEAR_MARKET regime classification logic, focusing on trigger conditions, historical accuracy (2022 bond bear market), threshold validation, and gap identification. BOND_BEAR_MARKET is defined as "bond-specific stress without equity participation" - high MOVE, low VIX, indicating bond stress dominates.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. MOVE ≥ 80th percentile OR ≥ 120 absolute
2. **AND** VIX < 50th percentile OR < 25 absolute (strict less-than)
3. **AND** MOVE/VIX ratio > 6 (optional if ratio unavailable)
4. **AND** Fed Funds > 3.5%

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:232-245`

```python
move_high = check_percentile_threshold(
    percentile_calculator, "move_index", move_index, 80.0, 120.0, timestamp, use_percentiles
)
vix_low = True
if vix_val is not None:
    vix_low = check_percentile_threshold_less_than(
        percentile_calculator, "vix", vix_val, 50.0, 25.0, timestamp, use_percentiles
    )

if move_high and (vix_val is None or vix_low) and (move_vix_ratio is None or move_vix_ratio > 6) and ff > 3.5:
    return "BOND_BEAR_MARKET"
```

**Confidence Score**: 0.85 (high base confidence)

**Priority**: 4 (after LIQUIDITY_CRISIS, EQUITY_CRISIS, STAGFLATION)

---

## Historical Validation

### ❓ October 2022 (Peak Bond Bear Market Period)

**Test Case Data** (from `test_regime_classification.py:49-66`):
- **Date**: 2022-10-12
- **MOVE**: 160.7 (peak MOVE)
- **VIX**: 25.0
- **Fed Funds**: 3.25%
- **MOVE/VIX Ratio**: 160.7 / 25.0 = **6.43**
- **Expected**: TRANSITIONAL (not BOND_BEAR_MARKET)
- **Reason**: "Falls through to TRANSITIONAL (doesn't match BOND_BEAR_MARKET due to VIX threshold and Fed Funds level)"

**Analysis**:
- **MOVE**: 160.7 ≥ 120 ✅ (meets absolute threshold)
- **VIX**: 25.0 < 25 ❌ **FAILS** (strict less-than, VIX=25.0 does NOT satisfy `vix < 25.0`)
- **MOVE/VIX Ratio**: 6.43 > 6 ✅ (meets threshold)
- **Fed Funds**: 3.25 > 3.5 ❌ **FAILS** (Fed Funds 3.25% does NOT satisfy `ff > 3.5`)

**Classification**: ❌ Does NOT match BOND_BEAR_MARKET (correctly falls through to TRANSITIONAL)

**Issues Identified**:
1. **VIX Threshold**: VIX=25.0 is exactly at the boundary (`vix < 25.0` is False)
2. **Fed Funds Threshold**: FF=3.25% does NOT meet `ff > 3.5%` requirement

**Historical Context**:
- October 2022 was peak of 2022 bond bear market (MOVE 160.7)
- VIX was moderate (25.0), not elevated
- Fed Funds was 3.25% (hiking cycle, but not yet > 3.5%)

**Research Question**: Should October 2022 be classified as BOND_BEAR_MARKET?

**Answer**: ⚠️ **POTENTIALLY YES** - This was the peak of the 2022 bond bear market. The current thresholds may be too restrictive:
- VIX=25.0 is exactly at the boundary (should VIX threshold be `<= 25` instead of `< 25`?)
- Fed Funds 3.25% was during aggressive hiking cycle (should threshold be `>= 3.25` or `> 3.0` instead of `> 3.5`?)

---

## Threshold Validation

### MOVE Threshold: ≥ 80th percentile OR ≥ 120 absolute

**Analysis**:

1. **MOVE ≥ 120 Absolute Threshold**:
   - ✅ **Reasonable**: MOVE 120 indicates elevated bond volatility
   - ✅ **Validated**: October 2022 had MOVE 160.7, correctly meets threshold
   - ✅ **Appropriate**: Catches bond stress periods

2. **MOVE ≥ 80th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches elevated MOVE relative to recent history

**Assessment**: MOVE ≥ 120 is appropriate.

---

### VIX Threshold: < 50th percentile OR < 25 absolute (strict less-than)

**Analysis**:

1. **VIX < 25 Absolute Threshold**:
   - ⚠️ **STRICT LESS-THAN**: `vix < 25.0` means VIX=25.0 does NOT match
   - ❓ **Question**: Should it be `vix <= 25` instead?
   - **Context**: VIX=25.0 is moderate (not elevated), but exactly at boundary
   - **October 2022**: VIX=25.0 fails the condition (does not match BOND_BEAR_MARKET)

2. **VIX < 50th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches periods where equity vol is below median

**Research Question**: Is `vix < 25` too strict? Should it be `vix <= 25`?

**Assessment**: ⚠️ **POTENTIALLY TOO STRICT** - VIX=25.0 is moderate (not elevated), and this was during a bond bear market. Consider changing to `vix <= 25` to include VIX=25.0.

---

### MOVE/VIX Ratio Threshold: > 6

**Analysis**:

1. **MOVE/VIX Ratio > 6**:
   - ✅ **Meaningful**: Ratio > 6 indicates bond stress exceeds equity stress significantly
   - ✅ **Validated**: October 2022 had ratio 6.43, meets threshold ✅
   - ✅ **Appropriate**: Ensures bond stress dominates

**Typical Ratio Context**:
- Normal: MOVE/VIX ratio ~4-6x (bonds less volatile than equities normally)
- Elevated: Ratio > 6 indicates bond stress exceeding equity stress
- October 2022: Ratio 6.43 indicates bond stress dominant

**Assessment**: MOVE/VIX ratio > 6 is appropriate.

---

### Fed Funds Threshold: > 3.5%

**Analysis**:

1. **Fed Funds > 3.5%**:
   - ❓ **Question**: Is 3.5% the right threshold?
   - **October 2022**: FF=3.25% does NOT meet threshold (fails condition)
   - **Historical Context**: October 2022 was during aggressive Fed hiking cycle (FF was 3.25%, rising to 5.5% by early 2023)

**Research Question**: Should threshold be lower? (e.g., `> 3.0%` or `> 3.25%`)

**Assessment**: ⚠️ **POTENTIALLY TOO HIGH** - Fed Funds 3.25% was during aggressive hiking cycle. Consider lowering to `> 3.0%` or `> 3.25%` to capture 2022 bond bear market.

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: VIX Threshold Too Strict**
   - **Issue**: `vix < 25` excludes VIX=25.0, which is still moderate (not elevated)
   - **Impact**: October 2022 (VIX=25.0) does not match BOND_BEAR_MARKET
   - **Consideration**: Change to `vix <= 25` to include VIX=25.0

2. **Gap #2: Fed Funds Threshold Potentially Too High**
   - **Issue**: `ff > 3.5%` excludes FF=3.25%, which was during aggressive hiking cycle
   - **Impact**: October 2022 (FF=3.25%) does not match BOND_BEAR_MARKET
   - **Consideration**: Lower to `ff > 3.0%` or `ff > 3.25%` to capture 2022 bond bear market

3. **Gap #3: October 2022 Not Classified as BOND_BEAR_MARKET**
   - **Issue**: Peak of 2022 bond bear market (MOVE 160.7) is not classified as BOND_BEAR_MARKET
   - **Impact**: Misses key historical bond bear market period
   - **Consideration**: Adjust thresholds to capture this period

---

## Comparison with Similar Regimes

### BOND_BEAR_MARKET vs STAGFLATION (Priority 3)

**BOND_BEAR_MARKET** (Priority 4):
- MOVE ≥ 120
- VIX < 25
- MOVE/VIX > 6
- Fed Funds > 3.5%

**STAGFLATION** (Priority 3):
- MOVE ≥ 100
- VIX ≥ 20
- Fed Funds > 4.0%
- CPI > 3.0%
- Correlation > 0.15

**Difference**: 
- BOND_BEAR_MARKET: VIX < 25 (equities calm)
- STAGFLATION: VIX ≥ 20 (equities stressed)

**Overlap Risk**: ✅ **LOW** - VIX thresholds are mutually exclusive (< 25 vs ≥ 20)

**Note**: There's a narrow gap (VIX 20-25) where:
- STAGFLATION requires VIX ≥ 20
- BOND_BEAR_MARKET requires VIX < 25
- So VIX 20-24.9 could match STAGFLATION (if other conditions met) but not BOND_BEAR_MARKET
- This is acceptable - STAGFLATION has priority (checked first)

**Assessment**: ✅ Differentiation is clear

---

### BOND_BEAR_MARKET vs LIQUIDITY_CRISIS (Priority 1)

**BOND_BEAR_MARKET** (Priority 4):
- MOVE ≥ 120
- VIX < 25
- MOVE/VIX > 6
- Fed Funds > 3.5%

**LIQUIDITY_CRISIS** (Priority 1):
- MOVE ≥ 90th percentile/140 OR (MOVE ≥ 160 AND VIX > 25)
- VIX ≥ 75th percentile/30

**Difference**: 
- BOND_BEAR_MARKET: VIX < 25 (equities calm)
- LIQUIDITY_CRISIS: VIX > 25 (equities stressed) OR (MOVE ≥ 160 AND VIX > 25)

**Overlap Risk**: ✅ **NONE** - VIX thresholds are mutually exclusive (< 25 vs > 25)

**Assessment**: ✅ Differentiation is clear

---

## Recommendations

### High Priority

1. **⚠️ Consider Changing VIX Threshold to `<= 25`**:
   - **Current**: `vix < 25` (excludes VIX=25.0)
   - **Proposed**: `vix <= 25` (includes VIX=25.0)
   - **Rationale**: VIX=25.0 is moderate (not elevated), and October 2022 should be classified as BOND_BEAR_MARKET
   - **Trade-off**: Slightly more permissive, but appropriate for bond bear markets

2. **⚠️ Consider Lowering Fed Funds Threshold to `> 3.0%` or `> 3.25%`**:
   - **Current**: `ff > 3.5%`
   - **Proposed**: `ff > 3.0%` or `ff > 3.25%`
   - **Rationale**: October 2022 (FF=3.25%) was during aggressive hiking cycle, should be classified as BOND_BEAR_MARKET
   - **Trade-off**: More permissive, but captures 2022 bond bear market

### Medium Priority

3. **Validate Against Other Bond Bear Market Periods**:
   - Check other historical bond bear market periods
   - Verify thresholds work correctly across different eras

4. **Test Edge Cases**:
   - VIX exactly 25.0
   - Fed Funds exactly 3.5%
   - MOVE/VIX ratio exactly 6.0

---

## Validation Results

### Historical Accuracy

| Event | Date | MOVE | VIX | FF | Ratio | Classification | Correct? |
|-------|------|------|-----|----|-------|----------------|----------|
| October 2022 | 2022-10-12 | 160.7 | 25.0 | 3.25% | 6.43 | TRANSITIONAL | ❓ Should be BOND_BEAR_MARKET? |

**Preliminary Accuracy**: ⚠️ **UNCLEAR** - October 2022 should arguably be BOND_BEAR_MARKET, but current thresholds exclude it.

---

## Questions for Further Research

1. **Threshold Questions**:
   - Should VIX threshold be `<= 25` instead of `< 25`?
   - Should Fed Funds threshold be `> 3.0%` or `> 3.25%` instead of `> 3.5%`?
   - Is MOVE/VIX ratio > 6 optimal, or should it be > 5 or > 7?

2. **Definition Questions**:
   - Should October 2022 (peak 2022 bond bear market) be classified as BOND_BEAR_MARKET?
   - What other historical periods should be classified as BOND_BEAR_MARKET?

3. **Differentiation Questions**:
   - How well does this distinguish from STAGFLATION?
   - Are there ambiguous periods where both could match?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing threshold adjustments

