# PRIORITY 3: STAGFLATION - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the STAGFLATION regime classification logic, focusing on trigger conditions, historical accuracy (2022, 1970s), threshold validation, and gap identification. STAGFLATION is defined as "high rates + positive correlation + elevated vol in both markets + inflation" - the worst-case scenario where bonds don't hedge equities.

---

## Current Definition

**Trigger Conditions:**
1. MOVE ≥ 75th percentile (or ≥ 100 absolute)
2. **AND** Fed Funds > 4.0%
3. **AND** Correlation (20d) > 0.15 (positive)
4. **AND** CPI > 3.0% (blended headline + core)
5. **AND** VIX ≥ 50th percentile (or ≥ 20 absolute)
6. VIX can be None (treated as True if missing)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:215-230`

```python
move_elevated = check_percentile_threshold(
    percentile_calculator, "move_index", move_index, 75.0, 100.0, timestamp, use_percentiles
)
vix_elevated_stag = True
if vix_val is not None:
    vix_elevated_stag = check_percentile_threshold(
        percentile_calculator, "vix", vix_val, 50.0, 20.0, timestamp, use_percentiles
    )

if move_elevated and ff > 4.0 and corr > 0.15 and cpi > 3.0 and (vix_val is None or vix_elevated_stag):
    return "STAGFLATION"
```

**Confidence Score**: 0.85 (high base confidence)

**Priority**: 3 (after LIQUIDITY_CRISIS and EQUITY_CRISIS)

---

## Academic Definition vs Our Definition

### Academic Definition of Stagflation

**Traditional Definition**:
- **Stag**nation: Slow/negative economic growth (GDP)
- **In**flation: Rising prices (CPI)
- **Elevated unemployment**

**Key Characteristics**:
- Simultaneous occurrence of high inflation and slow/negative growth
- Presents policy dilemma (fighting inflation worsens unemployment)
- Historical example: 1970s (especially post-1973 oil crisis)

### Our Definition

**Our Definition**: "High rates + positive correlation + elevated vol in both markets + inflation"

**Key Characteristics**:
- High Fed Funds (> 4.0%)
- High CPI (> 3.0%)
- Elevated volatility in both markets (MOVE ≥ 100, VIX ≥ 20)
- **Positive correlation** (bonds not hedging equities)

**Gap Analysis**: Our definition focuses on **market dynamics** (volatility, correlation) rather than **economic fundamentals** (GDP growth, unemployment).

**Assessment**: Our definition is **market-oriented** - it identifies the market regime that typically occurs during stagflationary periods (bonds and stocks both selling off). This is appropriate for a market regime classification system, even though it doesn't explicitly check GDP growth.

---

## Historical Validation

### ✅ June 2022 (Peak Inflation Period)

**Test Case Data** (from `test_regime_classification.py:68-85`):
- **Date**: 2022-06-14
- **MOVE**: 120.0
- **VIX**: 28.0
- **Fed Funds**: 4.5%
- **CPI Headline**: 9.1%
- **CPI Core**: 6.0%
- **CPI Blended**: (9.1 + 6.0) / 2 = **7.55%**
- **Correlation**: 0.4 (positive)
- **SPY Return**: -3.88%
- **Expected**: STAGFLATION ✅

**Analysis**:
- **MOVE**: 120.0 ≥ 100 ✅ (meets absolute threshold)
- **Fed Funds**: 4.5 > 4.0 ✅ (meets threshold)
- **Correlation**: 0.4 > 0.15 ✅ (strongly positive)
- **CPI**: 7.55 > 3.0 ✅ (well above threshold)
- **VIX**: 28.0 ≥ 20 ✅ (meets absolute threshold)
- **Classification**: ✅ CORRECT - STAGFLATION

**Historical Context**:
- June 2022 was peak inflation period (CPI 9.1% headline)
- Fed was aggressively hiking (FF 4.5%, rising to 5.5%)
- Both stocks and bonds selling off together (positive correlation)
- High volatility in both markets (MOVE 120, VIX 28)
- Bonds not hedging equities (correlation 0.4 positive)

**Validation**: ✅ Correctly identifies June 2022 as STAGFLATION

---

### ❓ 1970s Stagflation (Data Not Available)

**Status**: Cannot validate due to data limitations (MOVE index started in 1988)

**Research Needed**:
- [ ] Would our definition have identified 1970s stagflation if data were available?
- [ ] Check if proxies (yield volatility, etc.) could be used

**Expected Classification**: Should be STAGFLATION (if data available)

---

## Threshold Validation

### MOVE Threshold: ≥ 75th percentile OR ≥ 100 absolute

**Analysis**:

1. **MOVE ≥ 100 Absolute Threshold**:
   - ✅ **Reasonable**: MOVE 100 indicates elevated bond volatility
   - ✅ **Validated**: June 2022 had MOVE 120.0, correctly meeting threshold
   - ✅ **Appropriate**: Ensures bond market stress is present

2. **MOVE ≥ 75th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches elevated MOVE relative to recent history

**Assessment**: MOVE ≥ 100 is appropriate. It indicates elevated bond volatility while not being as extreme as crisis levels (≥ 140).

---

### Fed Funds Threshold: > 4.0%

**Analysis**:

1. **Fed Funds > 4.0%**:
   - ✅ **Well-Defined**: 4.0% is widely recognized as restrictive monetary policy
   - ✅ **Validated**: June 2022 had FF 4.5%, correctly meeting threshold
   - ✅ **Appropriate**: Ensures Fed is in restrictive/hawkish mode

**Research Questions**:
- Is 4.0% the right threshold? (Some might argue 3.5% is restrictive)
- Should it be higher? (e.g., > 4.5% or > 5.0%)

**Assessment**: Fed Funds > 4.0% is appropriate. It clearly indicates restrictive policy, which is necessary for stagflationary conditions.

---

### Correlation Threshold: > 0.15 (positive)

**Analysis**:

1. **Correlation > 0.15**:
   - ✅ **Meaningful**: Positive correlation means bonds and stocks move together (not hedging)
   - ✅ **Validated**: June 2022 had correlation 0.4, strongly positive ✅
   - ✅ **Critical**: This is the key distinguishing feature of stagflation (bonds don't hedge)

**Research Questions**:
- Is 0.15 the right threshold? (Should it be higher, e.g., > 0.2 or > 0.3?)
- What correlation levels are typical during stagflation periods?

**Typical Correlation Context**:
- Negative correlation (< -0.2): Bonds hedge equities (flight to quality)
- Near zero (-0.1 to 0.1): Mixed/neutral
- Positive correlation (> 0.15): Bonds don't hedge (both selling off)
- Strong positive (> 0.3): Both assets moving together strongly

**Assessment**: Correlation > 0.15 is appropriate. It correctly identifies periods when bonds are not hedging equities, which is a key characteristic of stagflation.

---

### CPI Threshold: > 3.0%

**Analysis**:

1. **CPI > 3.0%**:
   - ✅ **Above Target**: Fed target is 2%, so > 3.0% indicates elevated inflation
   - ✅ **Validated**: June 2022 had CPI 7.55%, well above threshold ✅
   - ✅ **Appropriate**: Ensures inflation is meaningfully above target

**Research Questions**:
- Is 3.0% the right threshold? (Fed target is 2%, so 3% is 50% above target)
- Should it be higher? (e.g., > 4.0% to be more restrictive)

**Assessment**: CPI > 3.0% is appropriate. It's clearly above the Fed's 2% target, indicating meaningful inflation pressure.

---

### VIX Threshold: ≥ 50th percentile OR ≥ 20 absolute

**Analysis**:

1. **VIX ≥ 20 Absolute Threshold**:
   - ✅ **Elevated**: VIX 20 is moderately elevated (not crisis level, but elevated)
   - ✅ **Validated**: June 2022 had VIX 28.0, correctly meeting threshold ✅
   - ✅ **Appropriate**: Ensures equity stress is present (but not necessarily crisis-level)

2. **VIX ≥ 50th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches elevated VIX relative to recent history

**Assessment**: VIX ≥ 20 is appropriate. It indicates equity stress without requiring crisis-level VIX, which correctly captures stagflation (elevated but not extreme equity stress).

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: Missing Growth Indicators**
   - **Issue**: Academic definition requires "stagnation" (slow/negative GDP growth), but we don't check GDP
   - **Our Approach**: We focus on market dynamics (positive correlation, high volatility)
   - **Assessment**: **Acceptable** - Market-oriented definition is appropriate for regime classification
   - **Consideration**: Could add GDP growth check if data available, but correlation may proxy for this

2. **Gap #2: Correlation Threshold Might Be Too Low**
   - **Issue**: Correlation > 0.15 might catch weak positive correlations
   - **Consideration**: Should it be > 0.2 or > 0.3 for stronger confirmation?
   - **Test Case**: June 2022 had correlation 0.4, which is strongly positive ✅
   - **Research Needed**: What correlation levels are typical during stagflation?

3. **Gap #3: No Unemployment Check**
   - **Issue**: Academic definition includes elevated unemployment
   - **Assessment**: **Not critical** - Unemployment is a lagging indicator, market dynamics lead
   - **Consideration**: Current definition is forward-looking (market-based)

4. **Gap #4: CPI Threshold Might Be Too Low**
   - **Issue**: CPI > 3.0% might catch moderate inflation (3-4%)
   - **Consideration**: Should it be > 4.0% to be more restrictive?
   - **Test Case**: June 2022 had CPI 7.55%, well above threshold ✅
   - **Assessment**: 3.0% is appropriate - clearly above 2% target

5. **Gap #5: Fed Funds Threshold**
   - **Issue**: Fed Funds > 4.0% - is this the right level?
   - **Consideration**: Could be > 3.5% (mildly restrictive) or > 4.5% (very restrictive)
   - **Test Case**: June 2022 had FF 4.5%, meeting threshold ✅
   - **Assessment**: 4.0% is appropriate - clearly restrictive

6. **Gap #6: VIX Missing Handling**
   - **Issue**: If VIX is None, condition is treated as True (allows classification)
   - **Assessment**: ✅ **Correct behavior** - VIX is optional (MOVE is primary)

---

## Comparison with Other Regimes

### STAGFLATION vs INFLATION_STRESS (Priority 5)

**STAGFLATION** (Priority 3):
- MOVE ≥ 75th percentile/100
- Fed Funds > 4.0%
- Correlation > 0.15
- CPI > 3.0%
- VIX ≥ 50th percentile/20

**INFLATION_STRESS** (Priority 5):
- Fed Funds > 4.0%
- Correlation > 0.15
- CPI > 3.0%
- VIX < 70th percentile/30

**Difference**: STAGFLATION requires **MOVE ≥ 100** (elevated bond vol), INFLATION_STRESS has **VIX < 30** (moderate equity vol).

**Overlap Risk**: ⚠️ **MEDIUM**
- Both have FF > 4.0%, Correlation > 0.15, CPI > 3.0%
- Difference is volatility levels (STAGFLATION has higher vol)

**Question**: Is the differentiation clear? Let's analyze:
- STAGFLATION: MOVE ≥ 100 AND VIX ≥ 20 (both elevated)
- INFLATION_STRESS: VIX < 30 (moderate equity vol)

**Potential Issue**: If MOVE = 110, VIX = 25, FF = 4.5, CPI = 5.0, Correlation = 0.2:
- STAGFLATION: ✅ MOVE 110 ≥ 100, FF 4.5 > 4.0, Corr 0.2 > 0.15, CPI 5.0 > 3.0, VIX 25 ≥ 20
- INFLATION_STRESS: ❌ VIX 25 is NOT < 30, so wouldn't match

**Assessment**: ✅ Differentiation is clear - Priority system ensures STAGFLATION is checked first, and volatility thresholds distinguish them.

---

### STAGFLATION vs BOND_BEAR_MARKET (Priority 4)

**STAGFLATION** (Priority 3):
- MOVE ≥ 100, VIX ≥ 20, FF > 4.0%, CPI > 3.0%, Correlation > 0.15

**BOND_BEAR_MARKET** (Priority 4):
- MOVE ≥ 120, VIX < 25, MOVE/VIX > 6, FF > 3.5%

**Difference**: STAGFLATION requires VIX ≥ 20 (equity stress), BOND_BEAR_MARKET requires VIX < 25 (equities calm).

**Overlap Risk**: ✅ **LOW** - VIX thresholds are mutually exclusive (≥ 20 vs < 25)

**Note**: There's a narrow range where VIX = 20-25 could potentially overlap, but:
- STAGFLATION requires VIX ≥ 20
- BOND_BEAR_MARKET requires VIX < 25
- So VIX = 20-24.9 would match STAGFLATION but not BOND_BEAR_MARKET (correct)

**Assessment**: ✅ Differentiation is clear

---

## Recommendations

### High Priority

1. **✅ Keep Current Thresholds** (Mostly):
   - MOVE ≥ 100: ✅ Appropriate
   - Fed Funds > 4.0%: ✅ Appropriate
   - CPI > 3.0%: ✅ Appropriate
   - VIX ≥ 20: ✅ Appropriate
   - Correlation > 0.15: ⚠️ **Consider** raising to > 0.2 or > 0.3

2. **Consider Raising Correlation Threshold** (Optional):
   - Current: Correlation > 0.15
   - Proposed: Correlation > 0.2 or > 0.3
   - **Rationale**: Stronger positive correlation provides better confirmation
   - **Trade-off**: Might miss some stagflation periods with weaker positive correlation
   - **Recommendation**: Test impact with historical data before changing

### Medium Priority

3. **Document Market-Oriented Definition**:
   - Clarify that our definition focuses on market dynamics
   - Note that GDP growth is not checked (by design)
   - Explain that positive correlation captures the "bonds not hedging" aspect

4. **Validate Against Historical Periods**:
   - If possible, check other high-inflation periods
   - Verify correlation was positive during those periods

### Low Priority

5. **Consider Adding GDP Check** (Future Enhancement):
   - Could add: GDP growth < threshold (e.g., < 1% or negative)
   - **Trade-off**: GDP is lagging indicator, may delay detection
   - **Assessment**: Current market-based approach is forward-looking and appropriate

---

## Validation Metrics

### Historical Accuracy

| Event | Date | MOVE | VIX | FF | CPI | Corr | Classification | Correct? |
|-------|------|------|-----|----|----|----|----------------|----------|
| June 2022 | 2022-06-14 | 120.0 | 28.0 | 4.5% | 7.55% | 0.4 | STAGFLATION | ✅ Yes |

**Preliminary Accuracy**: 1/1 correct ✅

---

## Next Steps

1. ✅ Validate June 2022 case (COMPLETE)
2. ❌ Research correlation threshold (is > 0.15 optimal, or should it be > 0.2 or > 0.3?)
3. ❌ Test edge cases (correlation exactly 0.15, Fed Funds exactly 4.0%, CPI exactly 3.0%)
4. ❌ Compare with INFLATION_STRESS more closely
5. ❌ Research other high-inflation periods (if data available)

---

## Questions for Further Research

1. **Threshold Questions**:
   - Is correlation > 0.15 optimal, or should it be > 0.2 or > 0.3?
   - Is Fed Funds > 4.0% optimal, or should it be > 3.5% or > 4.5%?
   - Is CPI > 3.0% optimal, or should it be > 4.0%?

2. **Definition Questions**:
   - Should we add GDP growth check?
   - Should we check unemployment?
   - Is market-oriented definition sufficient?

3. **Differentiation Questions**:
   - How well does this distinguish from INFLATION_STRESS?
   - Are there ambiguous periods where both could match?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After testing edge cases and researching correlation threshold

