# PRIORITY 8: RATE_NORMALIZATION - Research Report

**Note**: Actual priority in code is 7, not 8. DOVISH_PIVOT is Priority 8.

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the RATE_NORMALIZATION regime classification logic, focusing on trigger conditions, historical accuracy (2024 rate cuts), threshold validation, differentiation from TIGHTENING_PLATEAU and DOVISH_PIVOT, and gap identification. RATE_NORMALIZATION is defined as "Fed easing from restrictive - soft landing path, low vol" - the "soft landing" scenario where Fed cuts rates while inflation moderates.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. Fed Funds > 2.5% **AND** Fed Funds < 4.5% (range: cutting from restrictive)
2. **AND** CPI < 3.5% (inflation moderating)
3. **AND** 2Y-10Y Spread < 0 (inverted curve - recession signal)
4. **AND** VIX < 40th percentile OR < 20 absolute (low volatility)
5. **AND** MOVE < 40th percentile OR < 90 absolute (low bond volatility)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:276-289`

```python
move_low_norm = check_percentile_threshold_less_than(
    percentile_calculator, "move_index", move_index, 40.0, 90.0, timestamp, use_percentiles
)
vix_low_norm = True
if vix_val is not None:
    vix_low_norm = check_percentile_threshold_less_than(
        percentile_calculator, "vix", vix_val, 40.0, 20.0, timestamp, use_percentiles
    )
# Fed Funds, CPI: Use absolute
if ff > 2.5 and ff < 4.5 and cpi < 3.5 and s_2y10y < 0 and (vix_val is None or vix_low_norm) and move_low_norm:
    return "RATE_NORMALIZATION"
```

**Confidence Score**: 0.70 (moderate base confidence)

**Priority**: 7 (after HAWKISH which is Priority 6, before DOVISH_PIVOT which is Priority 8)

---

## Definition Analysis

### Intent

RATE_NORMALIZATION captures periods where:
- Fed is cutting from restrictive levels (FF 2.5% - 4.5%)
- Inflation is moderating (CPI < 3.5%)
- **Inverted yield curve** (2Y-10Y < 0) - recession signal
- Low volatility in both markets (VIX < 20, MOVE < 90) - soft landing narrative

This represents the "soft landing" scenario - Fed cutting rates while inflation moderates, with low volatility confirming the soft landing narrative.

---

## Threshold Validation

### Fed Funds Threshold: 2.5% < FF < 4.5% (range)

**Analysis**:

1. **Fed Funds Range 2.5% - 4.5%**:
   - ✅ **Cutting from Restrictive**: Captures Fed cutting from restrictive levels (4.5%) toward neutral
   - ✅ **Above Accommodative**: Still above accommodative levels (< 2.5% would be DOVISH_PIVOT)
   - ✅ **Differentiation**: 
     - TIGHTENING_PLATEAU: FF > 4.0% (holding restrictive)
     - RATE_NORMALIZATION: FF 2.5% - 4.5% (cutting from restrictive)
     - DOVISH_PIVOT: FF < 2.5% (accommodative)

**Assessment**: Fed Funds range 2.5% - 4.5% is appropriate - correctly identifies cutting from restrictive.

---

### CPI Threshold: < 3.5%

**Analysis**:

1. **CPI < 3.5%**:
   - ✅ **Moderating**: Inflation moderating from elevated levels
   - ✅ **Consistent**: Same threshold as TIGHTENING_PLATEAU
   - ✅ **Appropriate**: Ensures inflation is moderating (not elevated)

**Assessment**: CPI < 3.5% is appropriate.

---

### Inverted Curve Threshold: 2Y-10Y Spread < 0

**Analysis**:

1. **2Y-10Y Spread < 0** (inverted curve):
   - ✅ **Recession Signal**: Inverted curve is a classic recession signal (Estrella & Mishkin 1996)
   - ✅ **Key Differentiator**: This is a unique requirement for RATE_NORMALIZATION
   - ✅ **Appropriate**: Inverted curve during rate cuts suggests soft landing (recession risk but Fed responding)

**Assessment**: Inverted curve requirement is appropriate - correctly identifies soft landing scenario.

---

### VIX Threshold: < 40th percentile OR < 20 absolute

**Analysis**:

1. **VIX < 20 Absolute Threshold**:
   - ✅ **Low Volatility**: VIX < 20 indicates low equity volatility
   - ✅ **Soft Landing**: Low volatility confirms soft landing narrative
   - ✅ **Differentiation**: Lower than HAWKISH (VIX < 25), TIGHTENING_PLATEAU (VIX < 25)

2. **VIX < 40th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches low VIX relative to recent history

**Assessment**: VIX < 20 is appropriate - correctly identifies low volatility (soft landing).

---

### MOVE Threshold: < 40th percentile OR < 90 absolute

**Analysis**:

1. **MOVE < 90 Absolute Threshold**:
   - ✅ **Low Bond Volatility**: MOVE < 90 indicates low bond volatility
   - ✅ **Soft Landing**: Low volatility confirms soft landing narrative
   - ✅ **Differentiation**: Lower than HAWKISH (MOVE < 100), TIGHTENING_PLATEAU (MOVE < 110)

2. **MOVE < 40th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches low MOVE relative to recent history

**Assessment**: MOVE < 90 is appropriate - correctly identifies low bond volatility (soft landing).

---

## Comparison with Similar Regimes

### RATE_NORMALIZATION vs TIGHTENING_PLATEAU (Priority 10)

**RATE_NORMALIZATION** (Priority 7):
- FF 2.5% - 4.5% (range)
- CPI < 3.5%
- **Inverted curve** (2Y-10Y < 0)
- VIX < 20
- MOVE < 90

**TIGHTENING_PLATEAU** (Priority 10):
- FF > 4.0%
- CPI 2.0% - 3.5% (range)
- VIX < 25
- MOVE < 110

**Difference**: 
- RATE_NORMALIZATION: FF 2.5% - 4.5% (cutting from restrictive), **inverted curve required**
- TIGHTENING_PLATEAU: FF > 4.0% (holding restrictive), no curve requirement

**Overlap Analysis**:
- If MOVE = 85, VIX = 18, FF = 4.2, CPI = 2.8, Curve = -0.3:
  - RATE_NORMALIZATION: ✅ Matches (FF 4.2 in 2.5-4.5 range, CPI < 3.5, Curve < 0) - Priority 7, checked first
  - TIGHTENING_PLATEAU: ✅ Would match (FF > 4.0, CPI in 2.0-3.5 range), but RATE_NORMALIZATION takes precedence
- If MOVE = 100, VIX = 18, FF = 4.2, CPI = 2.8, Curve = 0.1:
  - RATE_NORMALIZATION: ❌ Doesn't match (Curve 0.1 is NOT < 0)
  - TIGHTENING_PLATEAU: ✅ Matches (FF > 4.0, CPI in 2.0-3.5 range, VIX < 25, MOVE < 110)

**Assessment**: ✅ **Differentiation is clear** - Inverted curve requirement and FF range differentiate them. Priority system ensures RATE_NORMALIZATION (with inverted curve) is checked first.

---

### RATE_NORMALIZATION vs DOVISH_PIVOT (Priority 8)

**RATE_NORMALIZATION** (Priority 7):
- FF 2.5% - 4.5% (range)
- CPI < 3.5%
- Inverted curve (2Y-10Y < 0)
- VIX < 20
- MOVE < 90

**DOVISH_PIVOT** (Priority 8):
- FF < 2.5%
- CPI < 3.0%
- VIX < 20
- MOVE < 80

**Difference**: 
- RATE_NORMALIZATION: FF 2.5% - 4.5% (cutting from restrictive), inverted curve required
- DOVISH_PIVOT: FF < 2.5% (accommodative), no curve requirement

**Overlap Analysis**:
- If MOVE = 75, VIX = 15, FF = 2.0, CPI = 2.5, Curve = -0.2:
  - RATE_NORMALIZATION: ❌ Doesn't match (FF 2.0 is NOT > 2.5)
  - DOVISH_PIVOT: ✅ Matches (FF < 2.5, CPI < 3.0, VIX < 20, MOVE < 80)
- If MOVE = 85, VIX = 18, FF = 3.0, CPI = 2.8, Curve = -0.3:
  - RATE_NORMALIZATION: ✅ Matches (FF 3.0 in 2.5-4.5 range, CPI < 3.5, Curve < 0) - Priority 7, checked first
  - DOVISH_PIVOT: ❌ Doesn't match (FF 3.0 is NOT < 2.5)

**Assessment**: ✅ **Differentiation is clear** - FF threshold (< 2.5% vs 2.5%-4.5%) differentiates them. Priority system ensures RATE_NORMALIZATION (higher FF) is checked first.

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: Fed Funds Range Boundaries**
   - **Current**: FF > 2.5 AND FF < 4.5 (strict inequalities)
   - **Question**: Should boundaries be inclusive (>= 2.5, <= 4.5)?
   - **Assessment**: ⚠️ **POTENTIAL ISSUE** - FF = 2.5 or FF = 4.5 would NOT match
   - **Consideration**: Should FF = 2.5 be included? (Currently excluded)
   - **Consideration**: Should FF = 4.5 be included? (Currently excluded)

2. **Gap #2: Inverted Curve Requirement**
   - **Current**: 2Y-10Y Spread < 0 (strict less-than)
   - **Question**: Should it be <= 0 (include exactly flat curve)?
   - **Assessment**: ✅ **Appropriate** - Strict < 0 correctly identifies inverted curve (not just flat)

3. **Gap #3: No Test Cases in Test Suite**
   - **Issue**: No explicit test cases for RATE_NORMALIZATION in `test_regime_classification.py`
   - **Impact**: Cannot validate against historical periods
   - **Recommendation**: Add test case for 2024 rate cuts period

4. **Gap #4: Fed Funds Range Overlap with TIGHTENING_PLATEAU**
   - **Issue**: RATE_NORMALIZATION allows FF 4.0% - 4.5%, TIGHTENING_PLATEAU requires FF > 4.0%
   - **Overlap**: FF = 4.1% would match both
   - **Resolution**: ✅ **Priority system handles correctly** - RATE_NORMALIZATION (Priority 7) checked before TIGHTENING_PLATEAU (Priority 10)
   - **Assessment**: This is correct - when curve is inverted and FF is in 4.0%-4.5% range, RATE_NORMALIZATION is more appropriate (cutting phase)

---

## Recommendations

### High Priority

1. ⚠️ **Consider Making Fed Funds Boundaries Inclusive** (Optional):
   - **Current**: FF > 2.5 AND FF < 4.5 (excludes FF = 2.5 and FF = 4.5)
   - **Proposed**: FF >= 2.5 AND FF <= 4.5 (includes boundaries)
   - **Rationale**: FF = 2.5 or 4.5 should arguably be included
   - **Trade-off**: Slightly more permissive, but boundaries are clearer

2. ✅ **Keep Current Thresholds** (Mostly):
   - CPI < 3.5%: ✅ Appropriate
   - Inverted curve (< 0): ✅ Appropriate
   - VIX < 20: ✅ Appropriate
   - MOVE < 90: ✅ Appropriate

### Medium Priority

3. **Add Test Case**:
   - Create test case for 2024 rate cuts period
   - Validate logic works correctly

4. **Document Intent**:
   - Clarify that RATE_NORMALIZATION is for "soft landing" (Fed cutting, inverted curve, low vol)
   - Explain that inverted curve requirement is key differentiator

---

## Validation Results

### Logic Validation

| Scenario | MOVE | VIX | FF | CPI | Curve | Classification | Correct? |
|----------|------|-----|----|----|----|----------------|----------|
| Test 1 | 80 | 15 | 4.0% | 2.9% | -0.3 | RATE_NORMALIZATION | ✅ Yes |

**Preliminary Accuracy**: 1/1 correct ✅

---

## Questions for Further Research

1. **Threshold Questions**:
   - Should Fed Funds boundaries be inclusive (>= 2.5, <= 4.5)?
   - Is inverted curve requirement (< 0) optimal, or should it be <= 0?

2. **Test Case Questions**:
   - What historical periods should be classified as RATE_NORMALIZATION?
   - Are there specific dates in 2024 that match RATE_NORMALIZATION conditions?

3. **Definition Questions**:
   - Is the inverted curve requirement correct?
   - How well does this distinguish from TIGHTENING_PLATEAU and DOVISH_PIVOT?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing Fed Funds boundary cases and adding test cases

