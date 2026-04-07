# PRIORITY 5: INFLATION_STRESS - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the INFLATION_STRESS regime classification logic, focusing on trigger conditions, historical accuracy (2022 period), threshold validation, differentiation from STAGFLATION and HAWKISH, and gap identification. INFLATION_STRESS is defined as "high rates + positive correlation + inflation, but equity vol moderate" - inflation stress without extreme volatility.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. Fed Funds > 4.0%
2. **AND** Correlation (20d) > 0.15 (positive)
3. **AND** CPI > 3.0% (blended headline + core)
4. **AND** VIX < 70th percentile OR < 30 absolute (moderate, not extreme)
5. **NO MOVE requirement** (key difference from STAGFLATION)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:249-259`

```python
vix_moderate_inf = True
if vix_val is not None:
    vix_moderate_inf = check_percentile_threshold_less_than(
        percentile_calculator, "vix", vix_val, 70.0, 30.0, timestamp, use_percentiles
    )
# Fed Funds, CPI: Use absolute (well-defined levels)
if ff > 4.0 and corr > 0.15 and cpi > 3.0 and (vix_val is None or vix_moderate_inf):
    return "INFLATION_STRESS"
```

**Confidence Score**: 0.75 (moderate base confidence)

**Priority**: 5 (after LIQUIDITY_CRISIS, EQUITY_CRISIS, STAGFLATION, BOND_BEAR_MARKET)

---

## Definition Analysis

### Intent

INFLATION_STRESS captures periods where:
- Inflation is elevated (CPI > 3.0%)
- Fed is restrictive (FF > 4.0%)
- Bonds don't hedge equities (positive correlation > 0.15)
- **But equity volatility is moderate** (VIX < 30) - not as extreme as STAGFLATION
- **No MOVE requirement** - bond volatility can be low or high (unlike STAGFLATION which requires MOVE >= 100)

This is distinct from STAGFLATION, which requires elevated volatility in **both** markets.

---

## Comparison with Similar Regimes

### INFLATION_STRESS vs STAGFLATION (Priority 3)

**INFLATION_STRESS** (Priority 5):
- FF > 4.0%
- Correlation > 0.15
- CPI > 3.0%
- VIX < 30 (moderate equity vol)
- **NO MOVE requirement**

**STAGFLATION** (Priority 3):
- FF > 4.0%
- Correlation > 0.15
- CPI > 3.0%
- MOVE >= 100 (elevated bond vol)
- VIX >= 20 (elevated equity vol)

**Difference**: 
- STAGFLATION: Elevated vol in **BOTH** markets (MOVE >= 100 AND VIX >= 20)
- INFLATION_STRESS: Moderate equity vol (VIX < 30), **NO MOVE requirement**

**Overlap Analysis**:
- If MOVE < 100, VIX = 22, FF = 4.5, CPI = 5.0, Corr = 0.3:
  - STAGFLATION: ❌ Doesn't match (MOVE < 100)
  - INFLATION_STRESS: ✅ Matches (all conditions met)
- If MOVE = 110, VIX = 22, FF = 4.5, CPI = 5.0, Corr = 0.3:
  - STAGFLATION: ✅ Matches (MOVE >= 100, VIX >= 20) - Priority 3, checked first
  - INFLATION_STRESS: ✅ Would match, but STAGFLATION takes precedence

**Assessment**: ✅ **Differentiation is clear** - Priority system ensures STAGFLATION (elevated vol in both markets) is checked first, so INFLATION_STRESS correctly captures periods with moderate equity vol and no MOVE requirement.

---

### INFLATION_STRESS vs HAWKISH (Priority 6)

**INFLATION_STRESS** (Priority 5):
- FF > 4.0%
- Correlation > 0.15
- CPI > 3.0%
- VIX < 30
- NO MOVE requirement

**HAWKISH** (Priority 6):
- FF > 3.5%
- CPI > 3.0%
- VIX < 25
- MOVE < 100

**Difference**:
- INFLATION_STRESS: Requires positive correlation (> 0.15), FF > 4.0%
- HAWKISH: No correlation requirement, FF > 3.5%, MOVE < 100

**Overlap Analysis**:
- If MOVE = 90, VIX = 22, FF = 4.5, CPI = 4.0, Corr = 0.2:
  - INFLATION_STRESS: ✅ Matches (FF > 4.0, Corr > 0.15, CPI > 3.0, VIX < 30) - Priority 5, checked first
  - HAWKISH: ✅ Would match, but INFLATION_STRESS takes precedence
- If MOVE = 90, VIX = 22, FF = 4.5, CPI = 4.0, Corr = 0.1:
  - INFLATION_STRESS: ❌ Doesn't match (Corr 0.1 < 0.15)
  - HAWKISH: ✅ Matches (FF > 3.5, CPI > 3.0, VIX < 25, MOVE < 100)

**Assessment**: ✅ **Differentiation is clear** - INFLATION_STRESS requires positive correlation, HAWKISH does not. Priority system ensures INFLATION_STRESS (with correlation requirement) is checked first.

---

## Threshold Validation

### Fed Funds Threshold: > 4.0%

**Analysis**:

1. **Fed Funds > 4.0%**:
   - ✅ **Appropriate**: 4.0% is clearly restrictive policy
   - ✅ **Consistent**: Same threshold as STAGFLATION
   - ✅ **Differentiation**: HAWKISH uses FF > 3.5%, so INFLATION_STRESS is more restrictive

**Assessment**: Fed Funds > 4.0% is appropriate.

---

### Correlation Threshold: > 0.15 (positive)

**Analysis**:

1. **Correlation > 0.15**:
   - ✅ **Meaningful**: Positive correlation means bonds don't hedge equities
   - ✅ **Consistent**: Same threshold as STAGFLATION
   - ✅ **Key Differentiator**: Distinguishes from HAWKISH (no correlation requirement)

**Assessment**: Correlation > 0.15 is appropriate.

---

### CPI Threshold: > 3.0%

**Analysis**:

1. **CPI > 3.0%**:
   - ✅ **Above Target**: Fed target is 2%, so > 3.0% indicates elevated inflation
   - ✅ **Consistent**: Same threshold as STAGFLATION and HAWKISH
   - ✅ **Appropriate**: Ensures inflation is meaningfully above target

**Assessment**: CPI > 3.0% is appropriate.

---

### VIX Threshold: < 70th percentile OR < 30 absolute

**Analysis**:

1. **VIX < 30 Absolute Threshold**:
   - ✅ **Moderate**: VIX < 30 indicates moderate equity volatility (not extreme)
   - ✅ **Differentiation**: STAGFLATION requires VIX >= 20, so INFLATION_STRESS captures moderate vol
   - ✅ **Appropriate**: Ensures equity stress is not extreme (unlike STAGFLATION)

2. **VIX < 70th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches moderate VIX relative to recent history

**Assessment**: VIX < 30 is appropriate - correctly identifies moderate equity volatility.

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: No MOVE Requirement - Is This Correct?**
   - **Current**: No MOVE requirement (unlike STAGFLATION which requires MOVE >= 100)
   - **Rationale**: INFLATION_STRESS captures inflation stress without extreme bond volatility
   - **Assessment**: ✅ **Acceptable** - The lack of MOVE requirement is intentional and differentiates from STAGFLATION
   - **Consideration**: Could add MOVE < threshold to ensure bond volatility is not extreme, but this might be too restrictive

2. **Gap #2: No Test Cases in Test Suite**
   - **Issue**: No explicit test cases for INFLATION_STRESS in `test_regime_classification.py`
   - **Impact**: Cannot validate against historical periods
   - **Recommendation**: Add test case for period that should match INFLATION_STRESS

3. **Gap #3: VIX Threshold Boundary**
   - **Current**: VIX < 30 (strict less-than)
   - **Question**: Should VIX = 30 be included? (Currently excluded)
   - **Assessment**: ⚠️ **Minor** - VIX = 30 is borderline, but < 30 is appropriate for "moderate" vol

4. **Gap #4: Differentiation from HAWKISH**
   - **Current**: INFLATION_STRESS requires correlation > 0.15, HAWKISH does not
   - **Assessment**: ✅ **Clear differentiation** - Correlation requirement is the key differentiator

---

## Historical Validation

### ❓ No Explicit Test Cases

**Status**: No test cases found in `test_regime_classification.py` for INFLATION_STRESS

**Research Needed**:
- [ ] Identify historical period that should be classified as INFLATION_STRESS
- [ ] Create test case with expected INFLATION_STRESS classification
- [ ] Validate against known historical events

**Potential Historical Periods**:
- 2022-2023: High inflation, high rates, but periods with moderate VIX and low MOVE
- Need to find specific date where: FF > 4.0%, CPI > 3.0%, Corr > 0.15, VIX < 30, MOVE < 100

---

## Recommendations

### High Priority

1. ✅ **Keep Current Thresholds** (All thresholds are appropriate):
   - Fed Funds > 4.0%: ✅ Appropriate
   - Correlation > 0.15: ✅ Appropriate (key differentiator)
   - CPI > 3.0%: ✅ Appropriate
   - VIX < 30: ✅ Appropriate (moderate vol)

2. **Add Test Case** (Medium Priority):
   - Create test case for historical period that should match INFLATION_STRESS
   - Validate logic works correctly

### Medium Priority

3. **Document Intent**:
   - Clarify that INFLATION_STRESS is for inflation stress without extreme volatility
   - Explain that no MOVE requirement is intentional (differs from STAGFLATION)

4. **Validate Against Historical Periods**:
   - Identify 2022-2023 periods that should be classified as INFLATION_STRESS
   - Verify classification is correct

### Low Priority

5. **Consider VIX Threshold Boundary** (Optional):
   - Current: VIX < 30 (excludes VIX = 30)
   - Could consider: VIX <= 30 (includes VIX = 30)
   - Assessment: Current < 30 is appropriate for "moderate" vol

---

## Validation Results

### Historical Accuracy

| Event | Date | Classification | Status |
|-------|------|----------------|--------|
| (No test cases) | - | - | ⚠️ Need test cases |

**Preliminary Accuracy**: ⚠️ **CANNOT VALIDATE** - No test cases available

---

## Questions for Further Research

1. **Test Case Questions**:
   - What historical periods should be classified as INFLATION_STRESS?
   - Are there specific dates in 2022-2023 that match INFLATION_STRESS conditions?

2. **Threshold Questions**:
   - Is VIX < 30 optimal, or should it be <= 30?
   - Should there be a MOVE < threshold to ensure bond volatility is not extreme?

3. **Definition Questions**:
   - Is the lack of MOVE requirement correct?
   - How well does this distinguish from STAGFLATION and HAWKISH?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After adding test cases and validating against historical periods

