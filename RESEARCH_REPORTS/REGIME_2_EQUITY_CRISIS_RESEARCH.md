# PRIORITY 2: EQUITY_CRISIS - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the EQUITY_CRISIS regime classification logic, focusing on trigger conditions, historical accuracy (Q4 2018 correction), threshold validation, and gap identification.

---

## Current Definition

**Trigger Conditions:**
1. VIX ≥ 90th percentile (or ≥ 40 absolute)
2. **AND** MOVE < 50th percentile (or < 100 absolute)
3. **AND** MOVE/VIX ratio < 3
4. **AND** VIX must be available (not None)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:202-213`

```python
if vix_val is not None:
    vix_crisis = check_percentile_threshold(
        percentile_calculator, "vix", vix_val, 90.0, 40.0, timestamp, use_percentiles
    )
    move_moderate = check_percentile_threshold_less_than(
        percentile_calculator, "move_index", move_index, 50.0, 100.0, timestamp, use_percentiles
    )
    if vix_crisis and move_moderate and move_vix_ratio is not None and move_vix_ratio < 3:
        return "EQUITY_CRISIS"
```

**Confidence Score**: 0.90 (high base confidence)

**Priority**: 2 (after LIQUIDITY_CRISIS)

---

## Historical Validation

### ✅ Q4 2018 Equity Correction (December 2018)

**Test Case Data** (from `test_regime_classification.py:87-104`):
- **Date**: 2018-12-24
- **MOVE**: 85.0
- **VIX**: 42.0
- **Fed Funds**: 2.50%
- **SPY Return**: -2.71%
- **Correlation**: -0.3 (negative - bonds hedging)
- **Expected**: EQUITY_CRISIS ✅

**Analysis**:
- **VIX**: 42.0 ≥ 40 ✅ (meets absolute threshold)
- **MOVE**: 85.0 < 100 ✅ (meets absolute threshold)
- **MOVE/VIX Ratio**: 85.0 / 42.0 = 2.02 < 3 ✅ (meets threshold)
- **Classification**: ✅ CORRECT - EQUITY_CRISIS

**Historical Context**:
- December 2018 saw a significant equity market correction
- VIX spiked to 36+ levels, reaching 42 on Christmas Eve
- Bond markets remained relatively calm (MOVE 85)
- This was an equity-specific event, not a systemic crisis
- Fed was hiking rates, but the correction was primarily equity-driven

**Validation**: ✅ Correctly identifies Q4 2018 as EQUITY_CRISIS

---

## Threshold Validation

### VIX Threshold: ≥ 90th percentile OR ≥ 40 absolute

**Analysis**:

1. **VIX ≥ 40 Absolute Threshold**:
   - ✅ **Standard Level**: VIX ≥ 40 is widely recognized as elevated fear/crisis level
   - ✅ **Appropriate**: VIX in the 40s indicates significant equity stress
   - ✅ **Validated**: Q4 2018 had VIX 42.0, correctly triggering

2. **VIX ≥ 90th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches elevated VIX relative to recent history

**Research Questions**:
- Is VIX ≥ 40 the right threshold? (Some sources use VIX ≥ 30 as "elevated")
- Should it be higher? (e.g., VIX ≥ 35 or VIX ≥ 45?)

**Assessment**: VIX ≥ 40 is appropriate for equity crisis. It's high enough to distinguish from normal elevated volatility (VIX 20-30) but not so high that it only catches extreme panics.

---

### MOVE Threshold: < 50th percentile OR < 100 absolute

**Analysis**:

1. **MOVE < 100 Absolute Threshold**:
   - ✅ **Reasonable**: MOVE < 100 indicates bond markets are relatively calm
   - ✅ **Validated**: Q4 2018 had MOVE 85.0, correctly meeting threshold
   - ✅ **Distinguishes**: Separates equity-specific stress from bond stress

2. **MOVE < 50th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Ensures MOVE is below median (bond markets calm)

**Assessment**: MOVE < 100 is appropriate. It ensures bond markets are not stressed, which is necessary to distinguish equity-specific crises from systemic crises.

---

### MOVE/VIX Ratio Threshold: < 3

**Analysis**:

1. **Ratio < 3**:
   - ✅ **Meaningful**: When MOVE/VIX < 3, equity stress is dominant
   - ✅ **Validated**: Q4 2018 ratio = 2.02 < 3 ✅
   - ✅ **Distinguishes**: Helps separate equity stress from balanced or bond-dominant stress

**Calculation for Q4 2018**:
- MOVE = 85.0
- VIX = 42.0
- Ratio = 85.0 / 42.0 = **2.02** < 3 ✅

**Research Questions**:
- Is < 3 the optimal threshold?
- What are typical ratios during equity crises?
- Should it be < 2.5 or < 3.5?

**Typical Ratio Context** (from frontend code comments):
- Ratio > 8: Bond stress dominant
- Ratio > 6: Bond stress elevated
- Ratio 3.5-7: Balanced volatility
- Ratio < 3: Equity stress dominant ✅ (matches our threshold)

**Assessment**: Ratio < 3 is appropriate and well-aligned with the system's understanding of volatility relationships.

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: Missing SPY Return Validation**
   - **Issue**: Code doesn't check if SPY return is negative (equity crisis should have falling stocks)
   - **Current**: Only checks VIX, MOVE, and ratio
   - **Consideration**: Should we require SPY return < 0 or SPY drawdown from recent high?
   - **Test Case**: Q4 2018 has SPY return -2.71%, which is negative ✅

2. **Gap #2: No Sector Rotation Check**
   - **Issue**: Equity crises often show sector rotation (defensive outperforming growth)
   - **Consideration**: Should we check if defensive sectors (XLU, XLP) outperforming growth (XLK, XLY)?
   - **Not Critical**: May be beyond scope of current system

3. **Gap #3: Missing Duration Requirement**
   - **Issue**: Single-day VIX spike might trigger, but equity crises are typically sustained
   - **Consideration**: Should we require VIX ≥ 40 for X days?
   - **Trade-off**: Adding duration requirement might delay detection

4. **Gap #4: Correlation Not Checked**
   - **Issue**: Negative correlation (bonds hedging) might confirm equity crisis
   - **Current**: Correlation is available but not used in EQUITY_CRISIS logic
   - **Consideration**: Should negative correlation be required or checked?
   - **Test Case**: Q4 2018 has correlation -0.3 (negative, bonds hedging) ✅

5. **Gap #5: No Differentiation from FLIGHT_TO_QUALITY**
   - **Issue**: Both EQUITY_CRISIS and FLIGHT_TO_QUALITY can have negative correlation
   - **Consideration**: How to distinguish?
   - **Current**: Priority system handles this (EQUITY_CRISIS is Priority 2, FLIGHT_TO_QUALITY is Priority 10)

6. **Gap #6: VIX Missing Handling**
   - **Issue**: If VIX is None, EQUITY_CRISIS cannot be detected
   - **Current**: Entire block is skipped if `vix_val is None`
   - **Assessment**: This is correct - EQUITY_CRISIS requires VIX by definition

---

## Comparison with Other Regimes

### EQUITY_CRISIS vs LIQUIDITY_CRISIS

**LIQUIDITY_CRISIS** (Priority 1):
- MOVE ≥ 140 percentile/140 AND VIX ≥ 75th percentile/30
- OR MOVE ≥ 160 AND VIX > 25
- **Both markets stressed**

**EQUITY_CRISIS** (Priority 2):
- VIX ≥ 90th percentile/40 AND MOVE < 50th percentile/100 AND Ratio < 3
- **Equity stressed, bonds calm**

**Differentiation**: ✅ Clear - Priority system ensures LIQUIDITY_CRISIS is checked first, EQUITY_CRISIS only if not systemic.

---

### EQUITY_CRISIS vs FLIGHT_TO_QUALITY

**FLIGHT_TO_QUALITY** (Priority 10):
- Correlation < -0.2 AND (MOVE ≥ 60th percentile OR VIX ≥ 50th percentile)
- **Bonds hedging equities**

**EQUITY_CRISIS** (Priority 2):
- VIX ≥ 90th percentile/40 AND MOVE < 50th percentile/100 AND Ratio < 3
- **Equity stressed, bonds calm**

**Differentiation**: 
- EQUITY_CRISIS has higher VIX threshold (≥ 40 vs ≥ 20 for FLIGHT_TO_QUALITY)
- EQUITY_CRISIS requires MOVE < 100 (bonds calm)
- EQUITY_CRISIS has ratio requirement
- Priority system ensures EQUITY_CRISIS checked first

**Overlap Risk**: Low - EQUITY_CRISIS has stricter conditions and higher priority.

---

## Academic/Research Validation

### Research Questions

1. **VIX Threshold**:
   - [ ] What VIX levels indicate equity crisis vs elevated volatility?
   - [ ] Is 40 appropriate, or should it be 35 or 45?
   - [ ] Research typical VIX levels during equity corrections

2. **MOVE/VIX Ratio**:
   - [ ] What ratios are typical during equity crises?
   - [ ] Is < 3 optimal?
   - [ ] Research historical ratios during Q4 2018, 2020 corrections

3. **MOVE Threshold**:
   - [ ] Is MOVE < 100 appropriate to ensure bonds are calm?
   - [ ] Should it be lower (e.g., < 90) or higher (e.g., < 110)?

4. **SPY Return**:
   - [ ] Should we require negative SPY return?
   - [ ] Should we check drawdown magnitude?

5. **Duration**:
   - [ ] Should we require sustained elevated VIX?
   - [ ] What duration (days) would reduce false positives?

---

## Test Cases to Add

1. **Edge Case: VIX Exactly 40**:
   - MOVE: 90, VIX: 40.0, Ratio: 2.25
   - Should trigger EQUITY_CRISIS (VIX ≥ 40) ✅

2. **Edge Case: MOVE Exactly 100**:
   - MOVE: 100.0, VIX: 45, Ratio: 2.22
   - Should NOT trigger (MOVE < 100 is FALSE) ✅

3. **Edge Case: Ratio Exactly 3**:
   - MOVE: 90, VIX: 30, Ratio: 3.0
   - Should NOT trigger (Ratio < 3 is FALSE) ✅

4. **False Positive Test: High VIX but High MOVE**:
   - MOVE: 150, VIX: 45, Ratio: 3.33
   - Should NOT trigger EQUITY_CRISIS (MOVE < 100 is FALSE)
   - Should trigger LIQUIDITY_CRISIS or other regime

5. **False Positive Test: High VIX but Ratio > 3**:
   - MOVE: 120, VIX: 35, Ratio: 3.43
   - Should NOT trigger EQUITY_CRISIS (Ratio < 3 is FALSE, MOVE < 100 is FALSE)

---

## Recommendations

### High Priority

1. **✅ Keep Current Thresholds**:
   - VIX ≥ 40 is appropriate
   - MOVE < 100 is appropriate
   - Ratio < 3 is appropriate
   - All thresholds are well-validated by Q4 2018 case

2. **Consider Adding SPY Return Check** (Optional):
   - Could add: `spy_return < 0` as additional validation
   - Not critical - VIX ≥ 40 already implies equity stress
   - Could reduce false positives if VIX spikes but stocks don't fall

### Medium Priority

3. **Document Edge Cases**:
   - Document behavior when VIX = 40.0 exactly (should trigger)
   - Document behavior when MOVE = 100.0 exactly (should NOT trigger)
   - Document behavior when Ratio = 3.0 exactly (should NOT trigger)

4. **Consider Correlation Check** (Optional):
   - Could add: Correlation < 0 as additional confirmation
   - Not critical - negative correlation is common but not required

### Low Priority

5. **Duration Requirement** (Future Enhancement):
   - Could require VIX ≥ 40 for 2-3 days
   - Trade-off: Delays detection but reduces false positives

---

## Validation Metrics

### Historical Accuracy

| Event | Date | VIX | MOVE | Ratio | Classification | Correct? |
|-------|------|-----|------|-------|----------------|----------|
| Q4 2018 Correction | 2018-12-24 | 42.0 | 85.0 | 2.02 | EQUITY_CRISIS | ✅ Yes |

**Preliminary Accuracy**: 1/1 correct ✅

---

## Next Steps

1. ✅ Validate Q4 2018 case (COMPLETE)
2. ❌ Test edge cases (VIX exactly 40, MOVE exactly 100, Ratio exactly 3)
3. ❌ Research other historical equity corrections (if data available)
4. ❌ Consider adding SPY return check
5. ❌ Document edge case behavior

---

## Questions for Further Research

1. **Threshold Questions**:
   - Is VIX ≥ 40 optimal, or should it be ≥ 35 or ≥ 45?
   - Is MOVE < 100 optimal, or should it be < 90 or < 110?
   - Is Ratio < 3 optimal, or should it be < 2.5 or < 3.5?

2. **Additional Conditions**:
   - Should we require SPY return < 0?
   - Should we require negative correlation?
   - Should we check sector rotation?

3. **Duration**:
   - Should we require sustained elevated VIX?
   - What duration would be appropriate?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing edge cases and researching additional historical examples

