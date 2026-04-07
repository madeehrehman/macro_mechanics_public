# PRIORITY 9: DOVISH_PIVOT - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the DOVISH_PIVOT regime classification logic, focusing on trigger conditions, historical accuracy (2020-2021 ZIRP era, 2017-2019), threshold validation, differentiation from RATE_NORMALIZATION and GOLDILOCKS, and gap identification. DOVISH_PIVOT is defined as "Accommodative policy - growth support, low volatility" - accommodative Fed policy with low volatility.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. Fed Funds < 2.5% (accommodative)
2. **AND** CPI < 3.0% (controlled inflation)
3. **AND** VIX < 40th percentile OR < 20 absolute
4. **AND** MOVE < 30th percentile OR < 80 absolute
5. **NO correlation requirement**
6. **NO curve requirement**

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:292-305`

```python
move_low_dov = check_percentile_threshold_less_than(
    percentile_calculator, "move_index", move_index, 30.0, 80.0, timestamp, use_percentiles
)
vix_low_dov = True
if vix_val is not None:
    vix_low_dov = check_percentile_threshold_less_than(
        percentile_calculator, "vix", vix_val, 40.0, 20.0, timestamp, use_percentiles
    )
# Fed Funds, CPI: Use absolute
if ff < 2.5 and cpi < 3.0 and (vix_val is None or vix_low_dov) and move_low_dov:
    return "DOVISH_PIVOT"
```

**Confidence Score**: 0.70 (moderate base confidence)

**Priority**: 8 (after RATE_NORMALIZATION which is Priority 7, before GOLDILOCKS which is Priority 11)

---

## Definition Analysis

### Intent

DOVISH_PIVOT captures periods where:
- Fed is at accommodative levels (FF < 2.5%)
- Inflation is controlled (CPI < 3.0%)
- Low volatility in both markets (VIX < 20, MOVE < 80)
- Growth-supportive environment

This represents accommodative monetary policy with low volatility - the "risk-on" environment where low rates encourage risk-taking.

---

## Historical Validation

### ✅ January 2018 (Goldilocks Period)

**Test Case Data** (from `test_regime_classification.py:124-142`):
- **Date**: 2018-01-15
- **MOVE**: 65.0
- **VIX**: 12.0
- **Fed Funds**: 1.50%
- **CPI Headline**: 2.0%
- **CPI Core**: 1.8%
- **CPI Blended**: (2.0 + 1.8) / 2 = **1.9%**
- **Expected**: DOVISH_PIVOT ✅

**Analysis**:
- **MOVE**: 65.0 < 80 ✅ (meets absolute threshold)
- **VIX**: 12.0 < 20 ✅ (meets absolute threshold)
- **Fed Funds**: 1.50 < 2.5 ✅ (meets threshold)
- **CPI**: 1.9 < 3.0 ✅ (meets threshold)
- **Classification**: ✅ CORRECT - DOVISH_PIVOT

**Historical Context**: January 2018 was during the "Goldilocks" period - low volatility, accommodative policy, controlled inflation. Both DOVISH_PIVOT and GOLDILOCKS would match, but DOVISH_PIVOT (Priority 8) correctly takes precedence.

**Validation**: ✅ Correctly identifies January 2018 as DOVISH_PIVOT

---

## Threshold Validation

### Fed Funds Threshold: < 2.5%

**Analysis**:

1. **Fed Funds < 2.5%**:
   - ✅ **Accommodative**: 2.5% is clearly accommodative policy
   - ✅ **Differentiation**: RATE_NORMALIZATION requires FF >= 2.5%, DOVISH_PIVOT requires FF < 2.5%
   - ✅ **No Gap**: After RATE_NORMALIZATION fix (FF >= 2.5), there's no gap - FF < 2.5 matches DOVISH_PIVOT

**Assessment**: Fed Funds < 2.5% is appropriate.

---

### CPI Threshold: < 3.0%

**Analysis**:

1. **CPI < 3.0%**:
   - ✅ **Controlled Inflation**: CPI < 3.0% indicates controlled inflation
   - ✅ **Consistent**: Same threshold as GOLDILOCKS
   - ✅ **Appropriate**: Ensures inflation is not elevated

**Assessment**: CPI < 3.0% is appropriate.

---

### VIX Threshold: < 40th percentile OR < 20 absolute

**Analysis**:

1. **VIX < 20 Absolute Threshold**:
   - ✅ **Low Volatility**: VIX < 20 indicates low equity volatility
   - ✅ **Consistent**: Same threshold as RATE_NORMALIZATION
   - ✅ **Appropriate**: Ensures markets are calm

2. **VIX < 40th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches low VIX relative to recent history

**Assessment**: VIX < 20 is appropriate - correctly identifies low volatility.

---

### MOVE Threshold: < 30th percentile OR < 80 absolute

**Analysis**:

1. **MOVE < 80 Absolute Threshold**:
   - ✅ **Low Bond Volatility**: MOVE < 80 indicates low bond volatility
   - ✅ **Differentiation**: Lower than RATE_NORMALIZATION (MOVE < 90), GOLDILOCKS (MOVE < 80)
   - ✅ **Appropriate**: Ensures bond markets are very calm

2. **MOVE < 30th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches very low MOVE relative to recent history

**Assessment**: MOVE < 80 is appropriate - correctly identifies very low bond volatility.

---

## Comparison with Similar Regimes

### DOVISH_PIVOT vs RATE_NORMALIZATION (Priority 7)

**DOVISH_PIVOT** (Priority 8):
- FF < 2.5%
- CPI < 3.0%
- VIX < 20
- MOVE < 80
- No curve requirement

**RATE_NORMALIZATION** (Priority 7):
- FF >= 2.5% AND < 4.5%
- CPI < 3.5%
- **Inverted curve** (2Y-10Y < 0)
- VIX < 20
- MOVE < 90

**Difference**: 
- RATE_NORMALIZATION: FF >= 2.5% (cutting from restrictive), inverted curve required
- DOVISH_PIVOT: FF < 2.5% (accommodative), no curve requirement

**Overlap Analysis**:
- If MOVE = 75, VIX = 15, FF = 2.0, CPI = 2.5, Curve = -0.2:
  - RATE_NORMALIZATION: ❌ Doesn't match (FF 2.0 is NOT >= 2.5)
  - DOVISH_PIVOT: ✅ Matches (FF < 2.5, CPI < 3.0, VIX < 20, MOVE < 80)
- If MOVE = 85, VIX = 18, FF = 3.0, CPI = 2.8, Curve = -0.3:
  - RATE_NORMALIZATION: ✅ Matches (FF 3.0 in 2.5-4.5 range, CPI < 3.5, Curve < 0) - Priority 7, checked first
  - DOVISH_PIVOT: ❌ Doesn't match (FF 3.0 is NOT < 2.5)

**Assessment**: ✅ **Differentiation is clear** - FF threshold (< 2.5% vs >= 2.5%) differentiates them. Priority system ensures RATE_NORMALIZATION (higher FF) is checked first. **No gap** after RATE_NORMALIZATION fix.

---

### DOVISH_PIVOT vs GOLDILOCKS (Priority 11)

**DOVISH_PIVOT** (Priority 8):
- FF < 2.5%
- CPI < 3.0%
- VIX < 20
- MOVE < 80
- No correlation requirement

**GOLDILOCKS** (Priority 11):
- FF < 3.0%
- CPI 1.0% - 2.5% (range)
- VIX < 15
- MOVE < 80
- **Correlation < 0** (negative correlation)

**Difference**: 
- DOVISH_PIVOT: CPI < 3.0% (broader), no correlation requirement
- GOLDILOCKS: CPI 1.0% - 2.5% (narrower range), requires negative correlation

**Overlap Analysis**:
- If MOVE = 65, VIX = 12, FF = 1.5, CPI = 1.9, Corr = -0.1:
  - DOVISH_PIVOT: ✅ Matches (FF < 2.5, CPI < 3.0, VIX < 20, MOVE < 80) - Priority 8, checked first
  - GOLDILOCKS: ✅ Would match (FF < 3.0, CPI in 1.0-2.5 range, VIX < 15, MOVE < 80, Corr < 0), but DOVISH_PIVOT takes precedence
- If MOVE = 70, VIX = 18, FF = 1.5, CPI = 1.9, Corr = 0.1:
  - DOVISH_PIVOT: ✅ Matches (FF < 2.5, CPI < 3.0, VIX < 20, MOVE < 80) - Priority 8, checked first
  - GOLDILOCKS: ❌ Doesn't match (Corr 0.1 is NOT < 0)

**Assessment**: ✅ **Differentiation is clear** - DOVISH_PIVOT (Priority 8) correctly takes precedence over GOLDILOCKS (Priority 11) when both match. This is correct behavior - DOVISH_PIVOT is broader (no correlation requirement), so it should be checked first.

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: No Correlation Requirement**
   - **Issue**: DOVISH_PIVOT has no correlation requirement (unlike GOLDILOCKS which requires correlation < 0)
   - **Assessment**: ✅ **Intentional and Correct** - This is the key differentiator from GOLDILOCKS
   - **Rationale**: DOVISH_PIVOT captures accommodative policy broadly, not just when bonds hedge equities

2. **Gap #2: No Curve Requirement**
   - **Issue**: DOVISH_PIVOT has no curve requirement (unlike RATE_NORMALIZATION which requires inverted curve)
   - **Assessment**: ✅ **Intentional and Correct** - DOVISH_PIVOT is broader, captures accommodative policy regardless of curve shape

3. **Gap #3: CPI Threshold Boundary**
   - **Current**: CPI < 3.0% (strict less-than)
   - **Question**: Should CPI = 3.0% be included?
   - **Assessment**: ✅ **Appropriate** - CPI < 3.0% correctly identifies controlled inflation

4. **Gap #4: Fed Funds Threshold Boundary**
   - **Current**: FF < 2.5% (strict less-than)
   - **Question**: Should FF = 2.5% be included?
   - **Assessment**: ✅ **Appropriate** - FF < 2.5% correctly identifies accommodative policy. FF = 2.5% matches RATE_NORMALIZATION (FF >= 2.5%), which is correct.

---

## Recommendations

### High Priority

1. ✅ **Keep Current Thresholds** (All thresholds are appropriate):
   - Fed Funds < 2.5%: ✅ Appropriate (accommodative)
   - CPI < 3.0%: ✅ Appropriate (controlled inflation)
   - VIX < 20: ✅ Appropriate (low volatility)
   - MOVE < 80: ✅ Appropriate (very low bond volatility)
   - No correlation requirement: ✅ Intentional (differentiates from GOLDILOCKS)

### Medium Priority

2. **Validate Against Other Historical Periods**:
   - Check 2020-2021 ZIRP era periods
   - Verify classification is correct

3. **Document Intent**:
   - Clarify that DOVISH_PIVOT is for accommodative policy broadly (no correlation requirement)
   - Explain that it takes precedence over GOLDILOCKS when both match

---

## Validation Results

### Historical Accuracy

| Event | Date | MOVE | VIX | FF | CPI | Classification | Correct? |
|-------|------|------|-----|----|----|----------------|----------|
| January 2018 | 2018-01-15 | 65.0 | 12.0 | 1.50% | 1.9% | DOVISH_PIVOT | ✅ Yes |

**Preliminary Accuracy**: 1/1 correct ✅

---

## Questions for Further Research

1. **Test Case Questions**:
   - Are there 2020-2021 ZIRP era periods that should be classified as DOVISH_PIVOT?
   - Should we add more test cases for accommodative policy periods?

2. **Threshold Questions**:
   - Is FF < 2.5% optimal, or should it be <= 2.5%?
   - Is CPI < 3.0% optimal, or should it be <= 3.0%?

3. **Definition Questions**:
   - Is the lack of correlation requirement correct?
   - How well does this distinguish from GOLDILOCKS?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing 2020-2021 ZIRP era periods

