# PRIORITY 6: HAWKISH - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the HAWKISH regime classification logic, focusing on trigger conditions, historical accuracy (2022-2023, 2024), threshold validation, differentiation from INFLATION_STRESS and TIGHTENING_PLATEAU, and gap identification. HAWKISH is defined as "Fed tightening cycle - inflation fight, markets not yet stressed" - restrictive policy with calm markets.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. Fed Funds > 3.5%
2. **AND** CPI > 3.0% (blended headline + core)
3. **AND** VIX < 60th percentile OR < 25 absolute
4. **AND** MOVE < 60th percentile OR < 100 absolute
5. **NO correlation requirement** (key difference from INFLATION_STRESS)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:261-274`

```python
move_calm = check_percentile_threshold_less_than(
    percentile_calculator, "move_index", move_index, 60.0, 100.0, timestamp, use_percentiles
)
vix_calm = True
if vix_val is not None:
    vix_calm = check_percentile_threshold_less_than(
        percentile_calculator, "vix", vix_val, 60.0, 25.0, timestamp, use_percentiles
    )
# Fed Funds, CPI: Use absolute
if ff > 3.5 and cpi > 3.0 and (vix_val is None or vix_calm) and move_calm:
    return "HAWKISH"
```

**Confidence Score**: (default confidence, not specified in code)

**Priority**: 6 (after LIQUIDITY_CRISIS, EQUITY_CRISIS, STAGFLATION, BOND_BEAR_MARKET, INFLATION_STRESS)

---

## Definition Analysis

### Intent

HAWKISH captures periods where:
- Fed is in restrictive mode (FF > 3.5%)
- Inflation is elevated (CPI > 3.0%)
- **But markets are calm** (VIX < 25, MOVE < 100) - not yet stressed
- **No correlation requirement** - unlike INFLATION_STRESS which requires positive correlation

This represents the "orderly" phase of Fed tightening - restrictive policy but markets haven't reacted with stress yet.

---

## Historical Validation

### ✅ May 2024 (Tightening Plateau Period)

**Test Case Data** (from `test_regime_classification.py:143-161`):
- **Date**: 2024-05-15
- **MOVE**: 95.0
- **VIX**: 15.0
- **Fed Funds**: 5.25%
- **CPI Headline**: 3.2%
- **CPI Core**: 3.4%
- **CPI Blended**: (3.2 + 3.4) / 2 = **3.3%**
- **Correlation**: 0.1 (weak positive, < 0.15 to avoid INFLATION_STRESS)
- **Expected**: HAWKISH ✅

**Analysis**:
- **MOVE**: 95.0 < 100 ✅ (meets absolute threshold)
- **VIX**: 15.0 < 25 ✅ (meets absolute threshold)
- **Fed Funds**: 5.25 > 3.5 ✅ (meets threshold)
- **CPI**: 3.3 > 3.0 ✅ (meets threshold)
- **Classification**: ✅ CORRECT - HAWKISH

**Historical Context**:
- May 2024: Fed Funds at 5.25% (peak of hiking cycle)
- Inflation moderating but still above target (CPI 3.3%)
- Markets calm (VIX 15, MOVE 95)
- This was during the "plateau" phase - Fed holding rates high

**Validation**: ✅ Correctly identifies May 2024 as HAWKISH

---

## Threshold Validation

### Fed Funds Threshold: > 3.5%

**Analysis**:

1. **Fed Funds > 3.5%**:
   - ✅ **Appropriate**: 3.5% is clearly restrictive policy
   - ✅ **Differentiation**: Lower than INFLATION_STRESS (FF > 4.0%), captures earlier phase of tightening
   - ✅ **Consistent**: Same as BOND_BEAR_MARKET threshold (before we changed it to 3.0%)

**Assessment**: Fed Funds > 3.5% is appropriate.

---

### CPI Threshold: > 3.0%

**Analysis**:

1. **CPI > 3.0%**:
   - ✅ **Above Target**: Fed target is 2%, so > 3.0% indicates elevated inflation
   - ✅ **Consistent**: Same threshold as INFLATION_STRESS, STAGFLATION
   - ✅ **Appropriate**: Ensures inflation is meaningfully above target

**Assessment**: CPI > 3.0% is appropriate.

---

### VIX Threshold: < 60th percentile OR < 25 absolute

**Analysis**:

1. **VIX < 25 Absolute Threshold**:
   - ✅ **Calm Markets**: VIX < 25 indicates calm/moderate equity volatility
   - ✅ **Differentiation**: INFLATION_STRESS allows VIX < 30, HAWKISH is stricter (< 25)
   - ✅ **Appropriate**: Ensures markets are not stressed

2. **VIX < 60th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches calm VIX relative to recent history

**Assessment**: VIX < 25 is appropriate - correctly identifies calm equity markets.

---

### MOVE Threshold: < 60th percentile OR < 100 absolute

**Analysis**:

1. **MOVE < 100 Absolute Threshold**:
   - ✅ **Calm Bond Market**: MOVE < 100 indicates calm bond volatility
   - ✅ **Differentiation**: BOND_BEAR_MARKET requires MOVE >= 120, HAWKISH requires < 100
   - ✅ **Appropriate**: Ensures bond markets are not stressed

2. **MOVE < 60th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches calm MOVE relative to recent history

**Assessment**: MOVE < 100 is appropriate - correctly identifies calm bond markets.

---

## Comparison with Similar Regimes

### HAWKISH vs INFLATION_STRESS (Priority 5)

**HAWKISH** (Priority 6):
- FF > 3.5%
- CPI > 3.0%
- VIX < 25
- MOVE < 100
- **NO correlation requirement**

**INFLATION_STRESS** (Priority 5):
- FF > 4.0%
- CPI > 3.0%
- Correlation > 0.15 (positive)
- VIX < 30
- **NO MOVE requirement**

**Difference**: 
- INFLATION_STRESS: Requires positive correlation (> 0.15), higher FF (4.0%), no MOVE requirement
- HAWKISH: No correlation requirement, lower FF (3.5%), requires MOVE < 100

**Overlap Analysis**:
- If MOVE = 90, VIX = 22, FF = 4.5, CPI = 4.0, Corr = 0.1:
  - INFLATION_STRESS: ❌ Doesn't match (Corr 0.1 < 0.15)
  - HAWKISH: ✅ Matches (all conditions met)
- If MOVE = 90, VIX = 22, FF = 4.5, CPI = 4.0, Corr = 0.2:
  - INFLATION_STRESS: ✅ Matches (Priority 5, checked first)
  - HAWKISH: ✅ Would match, but INFLATION_STRESS takes precedence

**Assessment**: ✅ **Differentiation is clear** - Correlation requirement and FF threshold differentiate them. Priority system ensures INFLATION_STRESS (with correlation) is checked first.

---

### HAWKISH vs TIGHTENING_PLATEAU (Priority 7)

**HAWKISH** (Priority 6):
- FF > 3.5%
- CPI > 3.0%
- VIX < 25
- MOVE < 100

**TIGHTENING_PLATEAU** (Priority 7):
- FF > 4.0%
- CPI 2.0% - 3.5% (range)
- VIX < 25
- MOVE < 110

**Difference**:
- HAWKISH: CPI > 3.0% (elevated inflation)
- TIGHTENING_PLATEAU: CPI 2.0% - 3.5% (moderating inflation, in range)

**Overlap Analysis**:
- If MOVE = 95, VIX = 15, FF = 5.25, CPI = 3.2, Corr = 0.1:
  - HAWKISH: ✅ Matches (CPI 3.2 > 3.0) - Priority 6, checked first
  - TIGHTENING_PLATEAU: ✅ Would match (CPI 3.2 in 2.0-3.5 range), but HAWKISH takes precedence

**Assessment**: ✅ **Differentiation is clear** - CPI threshold (> 3.0% vs 2.0-3.5% range) differentiates them. Priority system ensures HAWKISH (higher CPI) is checked first.

**Note**: Test case comment says "Both HAWKISH and TIGHTENING_PLATEAU match, but HAWKISH (priority 6) takes precedence" - this is correct behavior.

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: VIX Threshold Boundary**
   - **Current**: VIX < 25 (strict less-than)
   - **Question**: Should VIX = 25 be included? (Currently excluded)
   - **Assessment**: ✅ **Appropriate** - VIX < 25 correctly identifies calm markets
   - **Note**: Similar to BOND_BEAR_MARKET which we changed to allow VIX <= 25, but HAWKISH threshold of < 25 is appropriate for "calm" markets

2. **Gap #2: No Correlation Requirement**
   - **Issue**: HAWKISH has no correlation requirement (unlike INFLATION_STRESS)
   - **Assessment**: ✅ **Intentional and Correct** - This is the key differentiator from INFLATION_STRESS
   - **Rationale**: HAWKISH captures "orderly" tightening, not necessarily positive correlation

3. **Gap #3: CPI Threshold Boundary**
   - **Current**: CPI > 3.0%
   - **Question**: Is this the right threshold?
   - **Assessment**: ✅ **Appropriate** - 3.0% is clearly above Fed target of 2%

---

## Recommendations

### High Priority

1. ✅ **Keep Current Thresholds** (All thresholds are appropriate):
   - Fed Funds > 3.5%: ✅ Appropriate
   - CPI > 3.0%: ✅ Appropriate
   - VIX < 25: ✅ Appropriate (calm markets)
   - MOVE < 100: ✅ Appropriate (calm bond markets)
   - No correlation requirement: ✅ Intentional (differentiates from INFLATION_STRESS)

### Medium Priority

2. **Validate Against Other Historical Periods**:
   - Check other 2022-2023 periods that should be classified as HAWKISH
   - Verify classification is correct

3. **Document Intent**:
   - Clarify that HAWKISH is for "orderly" tightening (calm markets)
   - Explain that no correlation requirement is intentional

---

## Validation Results

### Historical Accuracy

| Event | Date | MOVE | VIX | FF | CPI | Classification | Correct? |
|-------|------|------|-----|----|----|----------------|----------|
| May 2024 | 2024-05-15 | 95.0 | 15.0 | 5.25% | 3.3% | HAWKISH | ✅ Yes |

**Preliminary Accuracy**: 1/1 correct ✅

---

## Questions for Further Research

1. **Test Case Questions**:
   - Are there other historical periods that should be classified as HAWKISH?
   - Should we add more test cases for 2022-2023 periods?

2. **Threshold Questions**:
   - Is VIX < 25 optimal, or should it be <= 25?
   - Is Fed Funds > 3.5% optimal, or should it match INFLATION_STRESS threshold (4.0%)?

3. **Definition Questions**:
   - Is the lack of correlation requirement correct?
   - How well does this distinguish from INFLATION_STRESS and TIGHTENING_PLATEAU?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing additional scenarios

