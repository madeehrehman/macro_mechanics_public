# PRIORITY 12: RISK_ON - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the RISK_ON regime classification logic, focusing on trigger conditions, historical accuracy, threshold validation, differentiation from GOLDILOCKS and other regimes, and gap identification. RISK_ON is defined as "Normal risk appetite conditions - equities and bonds both risk-on" - the broad default regime for calm market periods.

---

## Current Definition

**Trigger Conditions** (all must be met):
1. MOVE < 50th percentile OR < 90 absolute (normal bond volatility)
2. **AND** VIX < 50th percentile OR < 20 absolute (normal equity volatility)
3. **AND** CPI < 3.0% (controlled inflation)
4. **AND** (Correlation > 0 OR SPY return is None OR SPY return > 0) (risk-on validation)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:354-367`

```python
move_normal = check_percentile_threshold_less_than(
    percentile_calculator, "move_index", move_index, 50.0, 90.0, timestamp, use_percentiles
)
vix_normal = True
if vix_val is not None:
    vix_normal = check_percentile_threshold_less_than(
        percentile_calculator, "vix", vix_val, 50.0, 20.0, timestamp, use_percentiles
    )
# CPI: Use absolute (3.0% is well-defined threshold)
if move_normal and (vix_val is None or vix_normal) and cpi < 3.0 and (corr > 0 or spy_ret is None or spy_ret > 0):
    return "RISK_ON"
```

**Confidence Score**: 0.60 (moderate base confidence - "normal_regimes")

**Priority**: 12 (after GOLDILOCKS which is Priority 11, before TRANSITIONAL which is the default fallback)

---

## Definition Analysis

### Intent

RISK_ON captures periods where:
- Normal volatility in both markets (MOVE < 90, VIX < 20)
- Controlled inflation (CPI < 3.0%)
- Risk-on validation (positive correlation OR positive SPY return)

This represents "normal risk appetite conditions" - the broad default regime for calm market periods when no more specific regime applies.

---

## Threshold Validation

### MOVE Threshold: < 50th percentile OR < 90 absolute

**Analysis**:

1. **MOVE < 90 Absolute Threshold**:
   - ✅ **Normal Bond Volatility**: MOVE < 90 indicates normal bond volatility
   - ✅ **Broader than GOLDILOCKS**: GOLDILOCKS requires MOVE < 80, RISK_ON allows MOVE < 90
   - ✅ **Appropriate**: Captures normal conditions (not low, not elevated)

2. **MOVE < 50th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches normal MOVE relative to recent history

**Assessment**: MOVE < 90 is appropriate - correctly identifies normal bond volatility (broader than GOLDILOCKS).

---

### VIX Threshold: < 50th percentile OR < 20 absolute

**Analysis**:

1. **VIX < 20 Absolute Threshold**:
   - ✅ **Normal Equity Volatility**: VIX < 20 indicates normal equity volatility
   - ✅ **Broader than GOLDILOCKS**: GOLDILOCKS requires VIX < 15, RISK_ON allows VIX < 20
   - ✅ **Appropriate**: Captures normal conditions (not very low, not elevated)

2. **VIX < 50th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches normal VIX relative to recent history

**Assessment**: VIX < 20 is appropriate - correctly identifies normal equity volatility (broader than GOLDILOCKS).

---

### CPI Threshold: < 3.0%

**Analysis**:

1. **CPI < 3.0%**:
   - ✅ **Controlled Inflation**: CPI < 3.0% indicates controlled inflation
   - ✅ **Broader than GOLDILOCKS**: GOLDILOCKS requires CPI 1.0%-2.5% (narrow range), RISK_ON allows CPI < 3.0%
   - ✅ **Appropriate**: Ensures inflation is not elevated

**Assessment**: CPI < 3.0% is appropriate - correctly identifies controlled inflation (broader than GOLDILOCKS).

---

### Risk-On Validation: Correlation > 0 OR SPY return > 0 OR None

**Analysis**:

1. **Correlation > 0 OR SPY return > 0**:
   - ✅ **Risk-On Validation**: Positive correlation or positive SPY return validates risk-on dynamics
   - ✅ **Differentiation**: Differentiates from FLIGHT_TO_QUALITY (correlation < -0.2) and GOLDILOCKS (correlation < 0)
   - ✅ **Graceful Handling**: If SPY return is None, still classifies (allows for missing data)

**Assessment**: Risk-on validation is appropriate - correctly validates risk-on dynamics (positive correlation or positive SPY return).

---

## Comparison with Similar Regimes

### RISK_ON vs GOLDILOCKS (Priority 11)

**RISK_ON** (Priority 12):
- MOVE < 90
- VIX < 20
- CPI < 3.0% (broader)
- No FF requirement
- Correlation > 0 OR SPY > 0 (risk-on validation)

**GOLDILOCKS** (Priority 11):
- MOVE < 80 (lower)
- VIX < 15 (lower)
- CPI 1.0% - 2.5% (narrow range)
- FF < 3.0% (required)
- Correlation < 0 (required)

**Difference**: 
- GOLDILOCKS: More restrictive (lower VIX/MOVE, narrower CPI range, requires FF < 3.0%, requires correlation < 0)
- RISK_ON: Broader (higher VIX/MOVE, broader CPI range, no FF requirement, requires correlation > 0 OR SPY > 0)

**Overlap Analysis**:
- If MOVE = 75, VIX = 14, FF = 2.0, CPI = 2.0, Corr = -0.1:
  - GOLDILOCKS: ✅ Matches (FF < 3.0, CPI in 1.0-2.5 range, VIX < 15, MOVE < 80, Corr < 0) - Priority 11, checked first
  - RISK_ON: ❌ Doesn't match (Corr -0.1 is NOT > 0, and if SPY < 0 it wouldn't match)
- If MOVE = 85, VIX = 18, FF = 4.0, CPI = 2.8, Corr = 0.1:
  - GOLDILOCKS: ❌ Doesn't match (FF >= 3.0, Corr >= 0)
  - RISK_ON: ✅ Matches (MOVE < 90, VIX < 20, CPI < 3.0, Corr > 0)

**Assessment**: ✅ **Differentiation is clear** - GOLDILOCKS (Priority 11) correctly takes precedence when all conditions are met (more restrictive). RISK_ON is the broader fallback for normal conditions.

---

### RISK_ON vs FLIGHT_TO_QUALITY (Priority 9)

**RISK_ON** (Priority 12):
- Correlation > 0 OR SPY > 0
- MOVE < 90 (low/normal volatility)
- VIX < 20 (low/normal volatility)
- CPI < 3.0%

**FLIGHT_TO_QUALITY** (Priority 9):
- Correlation < -0.2 (strongly negative)
- MOVE >= 80 OR VIX >= 20 (elevated volatility)
- SPY return < 0 (if available)

**Difference**: 
- FLIGHT_TO_QUALITY: Elevated volatility (MOVE >= 80 OR VIX >= 20), correlation < -0.2 (risk-off)
- RISK_ON: Normal volatility (MOVE < 90, VIX < 20), correlation > 0 OR SPY > 0 (risk-on)

**Overlap Analysis**:
- If MOVE = 85, VIX = 18, Corr = -0.3, SPY = -1.0:
  - FLIGHT_TO_QUALITY: ❌ Doesn't match (MOVE 85 < 80 absolute threshold, but would match percentile threshold if >= 60th percentile)
  - RISK_ON: ❌ Doesn't match (Corr -0.3 is NOT > 0, SPY -1.0 is NOT > 0)
- If MOVE = 85, VIX = 18, Corr = 0.1, SPY = 0.5:
  - FLIGHT_TO_QUALITY: ❌ Doesn't match (Corr 0.1 is NOT < -0.2, MOVE < 80 absolute, VIX < 20)
  - RISK_ON: ✅ Matches (MOVE < 90, VIX < 20, CPI < 3.0, Corr > 0)

**Assessment**: ✅ **Differentiation is clear** - Volatility and correlation thresholds clearly differentiate them (normal vs elevated volatility, risk-on vs risk-off).

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: Correlation/SPY Return Logic**
   - **Current**: `(corr > 0 or spy_ret is None or spy_ret > 0)` (requires positive correlation OR positive SPY return)
   - **Question**: Is this logic correct? Should it be AND instead of OR?
   - **Assessment**: ✅ **Appropriate** - Using OR is correct - either positive correlation OR positive SPY return validates risk-on. If SPY is None, still classifies (graceful handling).

2. **Gap #2: No Fed Funds Requirement**
   - **Issue**: RISK_ON has no Fed Funds requirement (unlike GOLDILOCKS which requires FF < 3.0%)
   - **Assessment**: ✅ **Intentional and Correct** - RISK_ON is the broad default regime, so it shouldn't have restrictive requirements like FF. This allows it to capture normal conditions across different Fed policy environments.

3. **Gap #3: Overlap with GOLDILOCKS**
   - **Issue**: If MOVE = 75, VIX = 14, FF = 2.0, CPI = 2.0, Corr = -0.1, SPY = -0.5:
     - GOLDILOCKS: ✅ Matches (Priority 11, checked first)
     - RISK_ON: ❌ Doesn't match (Corr -0.1 is NOT > 0, SPY -0.5 is NOT > 0)
   - **Assessment**: ✅ **Correct** - GOLDILOCKS correctly takes precedence when all conditions are met. RISK_ON requires positive correlation OR positive SPY return, which differentiates it from GOLDILOCKS (requires negative correlation).

---

## Recommendations

### High Priority

1. ✅ **Keep Current Thresholds** (All thresholds are appropriate):
   - MOVE < 90: ✅ Appropriate (normal bond volatility)
   - VIX < 20: ✅ Appropriate (normal equity volatility)
   - CPI < 3.0%: ✅ Appropriate (controlled inflation)
   - Correlation > 0 OR SPY > 0: ✅ Appropriate (risk-on validation)

2. ✅ **No Fed Funds Requirement is Correct**:
   - RISK_ON is the broad default regime
   - Should not have restrictive requirements like FF
   - Allows it to capture normal conditions across different Fed policy environments

### Medium Priority

3. **Validate Against Historical Periods**:
   - Check if RISK_ON correctly classifies calm market periods
   - Verify that it doesn't misclassify when more specific regimes should apply

4. **Document Intent**:
   - Clarify that RISK_ON is the broad default regime for normal conditions
   - Explain that it's checked after more specific regimes (GOLDILOCKS, etc.)

---

## Validation Results

### Logic Validation

| Scenario | MOVE | VIX | CPI | Corr | SPY | Classification | Correct? |
|----------|------|-----|-----|------|-----|----------------|----------|
| Test 1 | 85 | 18 | 2.7 | 0.2 | 0.5% | RISK_ON | ✅ Yes |

**Preliminary Accuracy**: 1/1 correct ✅

---

## Questions for Further Research

1. **Test Case Questions**:
   - What historical periods should be classified as RISK_ON (not caught by higher priority regimes)?
   - Are there specific dates that match RISK_ON conditions?

2. **Threshold Questions**:
   - Is MOVE < 90 / VIX < 20 optimal for identifying normal conditions?
   - Is the correlation > 0 OR SPY > 0 requirement appropriate?

3. **Definition Questions**:
   - Is RISK_ON too broad as a default regime?
   - How well does this distinguish from GOLDILOCKS and other regimes?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing historical periods and validating that RISK_ON correctly serves as the default regime

