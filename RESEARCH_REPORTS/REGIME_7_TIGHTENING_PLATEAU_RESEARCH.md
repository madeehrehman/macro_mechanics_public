# PRIORITY 7: TIGHTENING_PLATEAU - Research Report

**Note**: Actual priority in code is 10, not 7. RATE_NORMALIZATION is Priority 7.

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the TIGHTENING_PLATEAU regime classification logic, focusing on trigger conditions, historical accuracy (late 2023-early 2024), threshold validation, differentiation from HAWKISH, and gap identification. TIGHTENING_PLATEAU is defined as "Rates restrictive, inflation moderating, volatility normalizing" - the "pause" phase before potential pivot.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. Fed Funds > 4.0%
2. **AND** CPI > 2.0% **AND** CPI < 3.5% (range: moderating inflation)
3. **AND** VIX < 60th percentile OR < 25 absolute
4. **AND** MOVE < 70th percentile OR < 110 absolute
5. **NO correlation requirement**

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:323-336`

```python
move_moderate = check_percentile_threshold_less_than(
    percentile_calculator, "move_index", move_index, 70.0, 110.0, timestamp, use_percentiles
)
vix_moderate = True
if vix_val is not None:
    vix_moderate = check_percentile_threshold_less_than(
        percentile_calculator, "vix", vix_val, 60.0, 25.0, timestamp, use_percentiles
    )
# Fed Funds and CPI: Use absolute (well-defined levels)
if ff > 4.0 and cpi < 3.5 and cpi > 2.0 and (vix_val is None or vix_moderate) and move_moderate:
    return "TIGHTENING_PLATEAU"
```

**Confidence Score**: 0.70 (moderate base confidence)

**Priority**: 10 (after HAWKISH which is Priority 6)

---

## Definition Analysis

### Intent

TIGHTENING_PLATEAU captures periods where:
- Fed is at restrictive levels (FF > 4.0%)
- **Inflation is moderating** (CPI 2.0% - 3.5%) - not elevated like HAWKISH
- Markets are calm/normalizing (VIX < 25, MOVE < 110)
- The "pause" phase - Fed holding rates high while waiting for inflation to moderate further

This represents the transition from aggressive tightening (HAWKISH, CPI > 3.0%) to potential easing (CPI moderating toward target).

---

## Historical Validation

### ❓ May 2024 Test Case

**Test Case Data** (from `test_regime_classification.py:143-161`):
- **Date**: 2024-05-15
- **MOVE**: 95.0
- **VIX**: 15.0
- **Fed Funds**: 5.25%
- **CPI Headline**: 3.2%
- **CPI Core**: 3.4%
- **CPI Blended**: (3.2 + 3.4) / 2 = **3.3%**
- **Expected**: HAWKISH (not TIGHTENING_PLATEAU)
- **Reason**: "Both HAWKISH and TIGHTENING_PLATEAU match, but HAWKISH (priority 6) takes precedence"

**Analysis**:
- **HAWKISH**: CPI 3.3 > 3.0 ✅ (matches - Priority 6, checked first)
- **TIGHTENING_PLATEAU**: CPI 3.3 is in 2.0-3.5 range ✅ (would match, but HAWKISH takes precedence)

**Classification**: ✅ CORRECT - HAWKISH (Priority 6) correctly takes precedence

**Note**: This test case demonstrates that when CPI > 3.0%, HAWKISH (Priority 6) correctly takes precedence over TIGHTENING_PLATEAU (Priority 10), even though TIGHTENING_PLATEAU would also match.

---

## Threshold Validation

### Fed Funds Threshold: > 4.0%

**Analysis**:

1. **Fed Funds > 4.0%**:
   - ✅ **Appropriate**: 4.0% is clearly restrictive policy
   - ✅ **Consistent**: Same threshold as INFLATION_STRESS, STAGFLATION
   - ✅ **Differentiation**: Higher than HAWKISH (FF > 3.5%), ensures Fed is at restrictive levels

**Assessment**: Fed Funds > 4.0% is appropriate.

---

### CPI Threshold: 2.0% < CPI < 3.5% (range)

**Analysis**:

1. **CPI Range 2.0% - 3.5%**:
   - ✅ **Moderating**: Captures inflation moderating from elevated levels (> 3.0%) toward target (2%)
   - ✅ **Above Target**: Still above Fed's 2% target, but not elevated like HAWKISH (> 3.0%)
   - ✅ **Differentiation**: 
     - HAWKISH: CPI > 3.0% (elevated inflation)
     - TIGHTENING_PLATEAU: CPI 2.0% - 3.5% (moderating inflation)
   - ✅ **Range is appropriate**: Captures the "moderating" phase

**Assessment**: CPI range 2.0% - 3.5% is appropriate - correctly identifies moderating inflation.

---

### VIX Threshold: < 60th percentile OR < 25 absolute

**Analysis**:

1. **VIX < 25 Absolute Threshold**:
   - ✅ **Calm Markets**: VIX < 25 indicates calm equity volatility
   - ✅ **Consistent**: Same threshold as HAWKISH
   - ✅ **Appropriate**: Ensures markets are calm/normalizing

2. **VIX < 60th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches calm VIX relative to recent history

**Assessment**: VIX < 25 is appropriate - correctly identifies calm equity markets.

---

### MOVE Threshold: < 70th percentile OR < 110 absolute

**Analysis**:

1. **MOVE < 110 Absolute Threshold**:
   - ✅ **Moderate Bond Market**: MOVE < 110 indicates moderate bond volatility
   - ✅ **Differentiation**: HAWKISH requires MOVE < 100, TIGHTENING_PLATEAU allows slightly higher (< 110)
   - ✅ **Appropriate**: Allows for slightly higher bond volatility than HAWKISH (normalizing phase)

2. **MOVE < 70th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches moderate MOVE relative to recent history

**Assessment**: MOVE < 110 is appropriate - correctly identifies moderate/normalizing bond markets.

---

## Comparison with Similar Regimes

### TIGHTENING_PLATEAU vs HAWKISH (Priority 6)

**TIGHTENING_PLATEAU** (Priority 10):
- FF > 4.0%
- CPI 2.0% - 3.5% (range)
- VIX < 25
- MOVE < 110

**HAWKISH** (Priority 6):
- FF > 3.5%
- CPI > 3.0%
- VIX < 25
- MOVE < 100

**Difference**: 
- HAWKISH: CPI > 3.0% (elevated inflation), lower FF threshold (3.5%)
- TIGHTENING_PLATEAU: CPI 2.0% - 3.5% (moderating inflation), higher FF threshold (4.0%)

**Overlap Analysis**:
- If MOVE = 95, VIX = 15, FF = 5.25, CPI = 3.3:
  - HAWKISH: ✅ Matches (CPI 3.3 > 3.0) - Priority 6, checked first
  - TIGHTENING_PLATEAU: ✅ Would match (CPI 3.3 in 2.0-3.5 range), but HAWKISH takes precedence
- If MOVE = 100, VIX = 18, FF = 5.0, CPI = 2.5:
  - HAWKISH: ❌ Doesn't match (CPI 2.5 is NOT > 3.0)
  - TIGHTENING_PLATEAU: ✅ Matches (CPI 2.5 in 2.0-3.5 range, FF > 4.0, VIX < 25, MOVE < 110)

**Assessment**: ✅ **Differentiation is clear** - CPI threshold (> 3.0% vs 2.0-3.5% range) differentiates them. Priority system ensures HAWKISH (higher CPI) is checked first, which is correct.

**Issue Identified**: ⚠️ **CPI OVERLAP** - When CPI = 3.0% to 3.5%, both regimes would match:
- HAWKISH: CPI > 3.0% (would match if CPI = 3.0% to 3.5%)
- TIGHTENING_PLATEAU: CPI < 3.5% and CPI > 2.0% (would match if CPI = 2.0% to 3.5%)

**Resolution**: ✅ **Priority system handles this correctly** - HAWKISH (Priority 6) is checked first, so it takes precedence when CPI > 3.0%. This is correct behavior - when CPI is elevated (> 3.0%), HAWKISH is the appropriate classification.

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: CPI Overlap Zone (3.0% - 3.5%)**
   - **Issue**: When CPI is between 3.0% and 3.5%, both HAWKISH and TIGHTENING_PLATEAU would match
   - **Resolution**: ✅ **Priority system handles correctly** - HAWKISH (Priority 6) takes precedence, which is correct (elevated inflation should be HAWKISH, not TIGHTENING_PLATEAU)
   - **Assessment**: Not a bug - this is correct behavior

2. **Gap #2: CPI Range Boundaries**
   - **Current**: CPI > 2.0% AND CPI < 3.5% (strict inequalities)
   - **Question**: Should boundaries be inclusive (>= 2.0, <= 3.5)?
   - **Assessment**: ✅ **Current boundaries are appropriate** - Strict inequalities work correctly with priority system

3. **Gap #3: No Test Case for Pure TIGHTENING_PLATEAU**
   - **Issue**: The May 2024 test case matches both HAWKISH and TIGHTENING_PLATEAU, but HAWKISH wins
   - **Impact**: No test case that ONLY matches TIGHTENING_PLATEAU (without matching HAWKISH)
   - **Recommendation**: Could add test case with CPI in 2.0% - 3.0% range (not > 3.0%)

---

## Recommendations

### High Priority

1. ✅ **Keep Current Thresholds** (All thresholds are appropriate):
   - Fed Funds > 4.0%: ✅ Appropriate
   - CPI 2.0% - 3.5% (range): ✅ Appropriate (moderating inflation)
   - VIX < 25: ✅ Appropriate (calm markets)
   - MOVE < 110: ✅ Appropriate (moderate/normalizing bond markets)

2. **Consider Adding Test Case** (Medium Priority):
   - Add test case with CPI in 2.0% - 3.0% range (pure TIGHTENING_PLATEAU, doesn't match HAWKISH)
   - Validate that TIGHTENING_PLATEAU correctly classifies when CPI is moderating but still above target

### Medium Priority

3. **Document Priority Behavior**:
   - Clarify that when CPI > 3.0%, HAWKISH (Priority 6) correctly takes precedence
   - Explain that TIGHTENING_PLATEAU captures CPI moderating from > 3.0% toward 2.0%

---

## Validation Results

### Historical Accuracy

| Event | Date | CPI | Classification | Correct? |
|-------|------|-----|----------------|----------|
| May 2024 | 2024-05-15 | 3.3% | HAWKISH | ✅ Yes (Priority 6 takes precedence) |

**Preliminary Accuracy**: 1/1 correct ✅ (though HAWKISH takes precedence, which is correct)

---

## Questions for Further Research

1. **Test Case Questions**:
   - Are there historical periods with CPI 2.0% - 3.0% that should be classified as TIGHTENING_PLATEAU?
   - Should we add test case for pure TIGHTENING_PLATEAU (CPI in 2.0% - 3.0% range)?

2. **Threshold Questions**:
   - Is CPI range 2.0% - 3.5% optimal, or should it be narrower (e.g., 2.0% - 3.0%)?
   - Should boundaries be inclusive (>= 2.0, <= 3.5)?

3. **Definition Questions**:
   - Is the priority ordering correct? (HAWKISH Priority 6, TIGHTENING_PLATEAU Priority 10)
   - How well does this distinguish from HAWKISH?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing pure TIGHTENING_PLATEAU scenario (CPI 2.0% - 3.0%)

