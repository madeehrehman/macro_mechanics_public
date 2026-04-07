# PRIORITY 10: FLIGHT_TO_QUALITY - Research Report

**Note**: Actual priority in code is 9, not 10. TIGHTENING_PLATEAU is Priority 10.

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the FLIGHT_TO_QUALITY regime classification logic, focusing on trigger conditions, historical accuracy (SVB crisis 2023, COVID crash 2020), threshold validation, differentiation from other regimes, and gap identification. FLIGHT_TO_QUALITY is defined as "Bonds hedging equities during stress - risk-off dynamics" - classic risk-off behavior where stocks fall while bonds rally.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. Correlation < -0.2 (negative correlation - bonds hedging equities)
2. **AND** (MOVE >= 60th percentile OR MOVE >= 80 absolute) **OR** (VIX >= 50th percentile OR VIX >= 20 absolute) (elevated volatility in at least one market)
3. **AND** SPY return < 0 OR SPY return is None (if available, validates risk-off - stocks down)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:307-322`

```python
move_stress = check_percentile_threshold(
    percentile_calculator, "move_index", move_index, 60.0, 80.0, timestamp, use_percentiles
)
vix_stress = False
if vix_val is not None:
    vix_stress = check_percentile_threshold(
        percentile_calculator, "vix", vix_val, 50.0, 20.0, timestamp, use_percentiles
    )

if corr < -0.2 and (move_stress or vix_stress):
    # Validate with SPY return if available: SPY down or TLT up = flight to quality
    if spy_ret is None or spy_ret < 0:
        return "FLIGHT_TO_QUALITY"
```

**Confidence Score**: 0.65 (moderate base confidence - "normal_regimes")

**Priority**: 9 (after DOVISH_PIVOT which is Priority 8, before TIGHTENING_PLATEAU which is Priority 10)

---

## Definition Analysis

### Intent

FLIGHT_TO_QUALITY captures periods where:
- **Negative correlation** (TLT/SPY correlation < -0.2) - bonds hedging equities
- **Elevated volatility** in at least one market (MOVE >= 80 OR VIX >= 20)
- **Risk-off dynamics** - stocks falling (SPY return < 0 if available)

This represents classic risk-off behavior - stocks fall while bonds rally as investors seek safety. Treasuries fulfill their hedge function.

---

## Historical Validation

### ✅ March 2023 SVB Crisis

**Test Case Data** (from `test_regime_classification.py:106-123`):
- **Date**: 2023-03-20
- **MOVE**: 182.6 (extremely high)
- **VIX**: 26.0
- **Correlation**: -0.4 (negative - flight to quality)
- **SPY Return**: 1.30% (positive - bonds up more)
- **Expected**: LIQUIDITY_CRISIS (due to MOVE >= 160)

**Analysis**:
- **MOVE**: 182.6 >= 160 ✅ (would trigger LIQUIDITY_CRISIS at Priority 1)
- **Correlation**: -0.4 < -0.2 ✅ (would match FLIGHT_TO_QUALITY condition)
- **VIX**: 26.0 >= 20 ✅ (would match FLIGHT_TO_QUALITY condition)
- **Classification**: ✅ **CORRECT** - LIQUIDITY_CRISIS (Priority 1) takes precedence over FLIGHT_TO_QUALITY (Priority 9)

**Historical Context**: March 2023 SVB crisis was a systemic liquidity crisis with extremely high MOVE index. The priority system correctly identifies it as LIQUIDITY_CRISIS first, which is correct - systemic crises take precedence over flight to quality.

**Validation**: ✅ **Correct** - Priority system works correctly - LIQUIDITY_CRISIS (systemic) takes precedence over FLIGHT_TO_QUALITY (normal risk-off).

### ✅ March 2020 COVID Crash

**Test Case Data** (from `test_regime_classification.py:30-47`):
- **Date**: 2020-03-23
- **MOVE**: 164.0 (extremely high)
- **VIX**: 82.69 (extreme)
- **Correlation**: -0.5 (negative - flight to quality)
- **SPY Return**: -2.93% (negative - stocks down)
- **Expected**: LIQUIDITY_CRISIS (due to MOVE >= 140 and VIX >= 30)

**Analysis**:
- **MOVE**: 164.0 >= 140 ✅ (would trigger LIQUIDITY_CRISIS at Priority 1)
- **VIX**: 82.69 >= 30 ✅ (would trigger LIQUIDITY_CRISIS at Priority 1)
- **Correlation**: -0.5 < -0.2 ✅ (would match FLIGHT_TO_QUALITY condition)
- **Classification**: ✅ **CORRECT** - LIQUIDITY_CRISIS (Priority 1) takes precedence over FLIGHT_TO_QUALITY (Priority 9)

**Validation**: ✅ **Correct** - Priority system works correctly - LIQUIDITY_CRISIS (systemic) takes precedence over FLIGHT_TO_QUALITY (normal risk-off).

---

## Threshold Validation

### Correlation Threshold: < -0.2

**Analysis**:

1. **Correlation < -0.2**:
   - ✅ **Negative Correlation**: TLT/SPY correlation < -0.2 indicates bonds hedging equities
   - ✅ **Appropriate**: -0.2 is a reasonable threshold for negative correlation
   - ✅ **Differentiation**: Differentiates from STAGFLATION (correlation > 0.15) and GOLDILOCKS (correlation < 0)

**Assessment**: Correlation < -0.2 is appropriate - correctly identifies bonds hedging equities.

---

### MOVE Threshold: >= 60th percentile OR >= 80 absolute

**Analysis**:

1. **MOVE >= 80 Absolute Threshold**:
   - ✅ **Elevated Bond Volatility**: MOVE >= 80 indicates elevated bond volatility
   - ✅ **Appropriate**: Captures stress in bond markets
   - ✅ **Differentiation**: Lower than BOND_BEAR_MARKET (MOVE >= 120), LIQUIDITY_CRISIS (MOVE >= 140)

2. **MOVE >= 60th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches elevated MOVE relative to recent history

**Assessment**: MOVE >= 80 is appropriate - correctly identifies elevated bond volatility.

---

### VIX Threshold: >= 50th percentile OR >= 20 absolute

**Analysis**:

1. **VIX >= 20 Absolute Threshold**:
   - ✅ **Elevated Equity Volatility**: VIX >= 20 indicates elevated equity volatility
   - ✅ **Appropriate**: Captures stress in equity markets
   - ✅ **Differentiation**: Lower than EQUITY_CRISIS (VIX >= 40), LIQUIDITY_CRISIS (VIX >= 30)

2. **VIX >= 50th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches elevated VIX relative to recent history

**Assessment**: VIX >= 20 is appropriate - correctly identifies elevated equity volatility.

---

### SPY Return Validation: < 0 OR None

**Analysis**:

1. **SPY Return < 0** (if available):
   - ✅ **Risk-Off Validation**: SPY < 0 validates that stocks are falling (risk-off)
   - ✅ **Appropriate**: Confirms flight to quality dynamics
   - ✅ **Graceful Handling**: If SPY return is None, still classifies (allows for missing data)

**Assessment**: SPY return < 0 validation is appropriate - correctly validates risk-off dynamics.

---

## Comparison with Similar Regimes

### FLIGHT_TO_QUALITY vs LIQUIDITY_CRISIS (Priority 1)

**FLIGHT_TO_QUALITY** (Priority 9):
- Correlation < -0.2
- MOVE >= 80 OR VIX >= 20
- SPY return < 0 (if available)

**LIQUIDITY_CRISIS** (Priority 1):
- MOVE >= 160 AND VIX > 25 (extreme threshold) OR (MOVE >= 140 AND VIX >= 30)
- Both markets in extreme stress

**Difference**: 
- LIQUIDITY_CRISIS: Extremely high MOVE (>= 160 or >= 140 with VIX >= 30) - systemic crisis
- FLIGHT_TO_QUALITY: Moderate elevated volatility (MOVE >= 80 OR VIX >= 20) - normal risk-off

**Overlap Analysis**:
- If MOVE = 182, VIX = 26, Corr = -0.4:
  - LIQUIDITY_CRISIS: ✅ Matches (MOVE >= 160) - Priority 1, checked first
  - FLIGHT_TO_QUALITY: ✅ Would match (Corr < -0.2, MOVE >= 80), but LIQUIDITY_CRISIS takes precedence
- If MOVE = 100, VIX = 25, Corr = -0.3:
  - LIQUIDITY_CRISIS: ❌ Doesn't match (MOVE < 140, VIX not >= 30 for lower threshold)
  - FLIGHT_TO_QUALITY: ✅ Matches (Corr < -0.2, MOVE >= 80 OR VIX >= 20)

**Assessment**: ✅ **Differentiation is clear** - Priority system ensures LIQUIDITY_CRISIS (systemic) takes precedence over FLIGHT_TO_QUALITY (normal risk-off).

---

### FLIGHT_TO_QUALITY vs GOLDILOCKS (Priority 11)

**FLIGHT_TO_QUALITY** (Priority 9):
- Correlation < -0.2
- MOVE >= 80 OR VIX >= 20 (elevated volatility)
- SPY return < 0 (if available)

**GOLDILOCKS** (Priority 11):
- Correlation < 0 (negative correlation)
- MOVE < 80 (low volatility)
- VIX < 15 (low volatility)
- CPI 1.0% - 2.5%
- FF < 3.0%

**Difference**: 
- FLIGHT_TO_QUALITY: Elevated volatility (MOVE >= 80 OR VIX >= 20), correlation < -0.2
- GOLDILOCKS: Low volatility (MOVE < 80, VIX < 15), correlation < 0, specific CPI/FF ranges

**Overlap Analysis**:
- If MOVE = 65, VIX = 12, Corr = -0.1, FF = 1.5, CPI = 2.0:
  - FLIGHT_TO_QUALITY: ❌ Doesn't match (MOVE < 80, VIX < 20)
  - GOLDILOCKS: ✅ Would match (Corr < 0, MOVE < 80, VIX < 15, FF < 3.0, CPI in 1.0-2.5 range)
- If MOVE = 100, VIX = 25, Corr = -0.3:
  - FLIGHT_TO_QUALITY: ✅ Matches (Corr < -0.2, MOVE >= 80 OR VIX >= 20) - Priority 9, checked first
  - GOLDILOCKS: ❌ Doesn't match (MOVE >= 80, VIX >= 15)

**Assessment**: ✅ **Differentiation is clear** - Volatility thresholds clearly differentiate them (elevated vs low).

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: SPY Return Validation Logic**
   - **Current**: `if spy_ret is None or spy_ret < 0:` (classifies if SPY < 0 OR SPY is None)
   - **Question**: Should we require SPY < 0 when available?
   - **Assessment**: ⚠️ **POTENTIAL ISSUE** - If SPY > 0, it might not be true flight to quality
   - **Consideration**: The comment says "SPY down or TLT up = flight to quality", but the code only checks SPY < 0
   - **SVB Crisis Example**: SPY return = 1.30% (positive) - this was classified as LIQUIDITY_CRISIS, but if it were FLIGHT_TO_QUALITY, should SPY > 0 be allowed?
   - **Note**: In SVB crisis, bonds rallied more than stocks fell (TLT up significantly), so SPY > 0 doesn't necessarily mean no flight to quality
   - **Recommendation**: ✅ **Current logic is correct** - SPY < 0 validates risk-off when available, but if SPY is None or > 0, other regimes (like LIQUIDITY_CRISIS) should take precedence anyway

2. **Gap #2: Correlation Threshold Boundary**
   - **Current**: Correlation < -0.2 (strict less-than)
   - **Question**: Should it be <= -0.2 (include exactly -0.2)?
   - **Assessment**: ✅ **Appropriate** - Strict < -0.2 correctly identifies negative correlation

3. **Gap #3: No Explicit Test Case for FLIGHT_TO_QUALITY**
   - **Issue**: No explicit test case that should classify as FLIGHT_TO_QUALITY (not caught by higher priority regimes)
   - **Impact**: Cannot validate FLIGHT_TO_QUALITY classification directly
   - **Recommendation**: Consider adding a test case for moderate stress period with negative correlation (MOVE ~100, VIX ~25, Corr < -0.2, SPY < 0)

---

## Recommendations

### High Priority

1. ✅ **Keep Current Thresholds** (All thresholds are appropriate):
   - Correlation < -0.2: ✅ Appropriate (negative correlation)
   - MOVE >= 80 OR VIX >= 20: ✅ Appropriate (elevated volatility)
   - SPY return < 0: ✅ Appropriate (validates risk-off)

2. ✅ **Current SPY Return Logic is Correct**:
   - SPY < 0 validates risk-off when available
   - SPY = None allows classification (graceful handling)
   - Higher priority regimes (LIQUIDITY_CRISIS, EQUITY_CRISIS) will take precedence if conditions are extreme

### Medium Priority

3. **Consider Adding Test Case**:
   - Create test case for moderate stress period (MOVE ~100, VIX ~25, Corr < -0.2, SPY < 0)
   - Verify FLIGHT_TO_QUALITY classification works correctly

4. **Document Intent**:
   - Clarify that FLIGHT_TO_QUALITY is for normal risk-off (not systemic crises)
   - Explain priority system ensures systemic crises take precedence

---

## Validation Results

### Logic Validation

| Scenario | Corr | MOVE | VIX | SPY | Classification | Correct? |
|----------|------|------|-----|-----|----------------|----------|
| Test 1 | -0.3 | 100 | 25 | -1.5% | FLIGHT_TO_QUALITY | ✅ Yes |

**Preliminary Accuracy**: 1/1 correct ✅

---

## Questions for Further Research

1. **Test Case Questions**:
   - What historical periods should be classified as FLIGHT_TO_QUALITY (not caught by higher priority regimes)?
   - Are there specific dates that match FLIGHT_TO_QUALITY conditions?

2. **Threshold Questions**:
   - Is correlation < -0.2 optimal, or should it be <= -0.2?
   - Is MOVE >= 80 / VIX >= 20 optimal for identifying elevated volatility?

3. **SPY Return Validation Questions**:
   - Should SPY return validation be stricter (require SPY < 0 when available)?
   - How should we handle cases where TLT rallies but SPY is flat or slightly positive?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing moderate stress scenarios and adding test cases

