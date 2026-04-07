# PRIORITY 1: LIQUIDITY_CRISIS - Research Report

**Date**: 2025-01-15  
**Researcher**: AI Research Assistant  
**Status**: In Progress

---

## Executive Summary

This report validates the LIQUIDITY_CRISIS regime classification logic, focusing on trigger conditions, historical accuracy, threshold validation, and gap identification.

---

## Current Definition

**Trigger Conditions:**
1. **Option A**: MOVE ≥ 90th percentile (or ≥ 140 absolute) **AND** VIX ≥ 75th percentile (or ≥ 30 absolute)
2. **Option B**: MOVE ≥ 160 (absolute threshold, always applies)

**Code Location**: `src/macro_mechanics/wealth_effect/models.py:166-188`

```python
move_crisis_percentile = check_percentile_threshold(
    percentile_calculator, "move_index", move_index, 90.0, 140.0, timestamp, use_percentiles
)
move_crisis_absolute = move_index >= 160  # Extreme threshold always absolute

vix_elevated = False
if vix_val is not None:
    vix_elevated = check_percentile_threshold(
        percentile_calculator, "vix", vix_val, 75.0, 30.0, timestamp, use_percentiles
    )

if (move_crisis_percentile and vix_elevated) or move_crisis_absolute:
    return "LIQUIDITY_CRISIS"
```

**Confidence Score**: 0.95 (highest base confidence)

---

## Historical Validation

### ✅ March 2020 COVID Crash

**Test Case Data** (from `test_regime_classification.py:30-46`):
- **Date**: 2020-03-23
- **MOVE**: 164.0
- **VIX**: 82.69
- **Fed Funds**: 0.25%
- **Expected**: LIQUIDITY_CRISIS ✅

**Analysis**:
- MOVE = 164.0 ≥ 160 → Triggers **Option B** (absolute threshold)
- **Classification**: ✅ CORRECT - LIQUIDITY_CRISIS
- **Validation**: This correctly identifies the March 2020 COVID crash as a systemic liquidity crisis
- Both MOVE and VIX were extremely elevated, indicating systemic stress

**Gap Note**: Even if MOVE were < 160, the combination (MOVE ≥ 140 percentile AND VIX ≥ 75th percentile/30) would also trigger, so the classification is robust.

---

### ✅ March 2023 SVB Crisis

**Test Case Data** (from `test_regime_classification.py:106-123`):
- **Date**: 2023-03-20
- **MOVE**: 182.6
- **VIX**: 26.0
- **Fed Funds**: 4.75%
- **Expected**: LIQUIDITY_CRISIS ✅

**Analysis**:
- MOVE = 182.6 ≥ 160 → Triggers **Option B** (absolute threshold)
- **Classification**: ✅ CORRECT - LIQUIDITY_CRISIS
- **Validation**: This correctly identifies the SVB crisis even though VIX was only 26.0 (below the 30 threshold)
- This demonstrates the importance of the MOVE ≥ 160 absolute threshold for bond market crises

**Key Insight**: The SVB crisis was primarily a bond market/liquidity crisis, not an equity crisis. VIX was moderate (26) but MOVE was extreme (182.6). The absolute threshold correctly captures this.

**Additional Data** (from `REGIME_INDICATOR_RESEARCH_PLAN.md:583`):
- 2023-03-13 SVB: MOVE 173.6, VIX 26.5
- Research noted this was correctly detected by MOVE, not VIX

---

### ⚠️ October 2022 (Peak Bond Bear Market)

**Test Case Data** (from `test_regime_classification.py:49-66`):
- **Date**: 2022-10-12
- **MOVE**: 160.7
- **VIX**: 25.0
- **Fed Funds**: 3.25%
- **Expected**: LIQUIDITY_CRISIS ✅

**Analysis**:
- MOVE = 160.7 ≥ 160 → Triggers **Option B** (absolute threshold)
- **Classification**: ✅ CORRECT - LIQUIDITY_CRISIS (per test case)
- **However**: This was primarily a bond bear market, not a systemic liquidity crisis

**⚠️ POTENTIAL GAP**: Should MOVE ≥ 160 alone trigger LIQUIDITY_CRISIS when:
- VIX < 30 (not elevated)
- Fed Funds < 4.0% (not yet restrictive)
- No systemic stress in equity markets

**Research Question**: Is October 2022 correctly classified as LIQUIDITY_CRISIS, or should it be BOND_BEAR_MARKET?

**Observation**: The priority system means this is classified as LIQUIDITY_CRISIS before checking BOND_BEAR_MARKET. But BOND_BEAR_MARKET has MOVE ≥ 120, which also matches. The question is whether this is truly a systemic crisis or just bond-specific stress.

---

### ❓ 2008 Financial Crisis

**Status**: Not yet validated (data may not be available)

**Research Needed**:
- [ ] Get MOVE/VIX data for September-October 2008
- [ ] Verify if it would be classified as LIQUIDITY_CRISIS
- [ ] Check if thresholds would have detected it

**Expected Classification**: Should be LIQUIDITY_CRISIS (systemic crisis)

---

## Threshold Validation

### MOVE Index Thresholds

**Current Thresholds:**
- Percentile: ≥ 90th percentile
- Absolute: ≥ 140 (for percentile check) OR ≥ 160 (always triggers)

**Analysis:**

1. **MOVE ≥ 160 Absolute Threshold**:
   - ✅ **Justified**: Captures extreme bond market stress (SVB 182.6, Oct 2022 160.7, Mar 2020 164.0)
   - ✅ **Important**: Catches bond market crises even when VIX is moderate
   - ⚠️ **Question**: Should this require VIX to be at least moderately elevated? (e.g., VIX ≥ 20?)

2. **MOVE ≥ 140 Absolute Threshold**:
   - Used in percentile check as fallback
   - Lower than the 160 absolute trigger
   - ⚠️ **Question**: Should this be higher? (e.g., 145 or 150?)

3. **MOVE ≥ 90th Percentile**:
   - Adaptive threshold (adjusts to market conditions)
   - ✅ **Good Design**: Allows for different volatility regimes
   - ✅ **Necessary**: MOVE at 100 might be "high" in 2017 but "normal" in 2022

**Recommendation**: 
- ✅ Keep MOVE ≥ 160 absolute threshold
- ⚠️ **Consider**: Add VIX floor (e.g., VIX ≥ 20) even when MOVE ≥ 160, OR
- ⚠️ **Consider**: Use BOND_BEAR_MARKET classification when MOVE ≥ 160 but VIX < 25 and other conditions don't suggest systemic crisis

---

### VIX Index Thresholds

**Current Thresholds:**
- Percentile: ≥ 75th percentile
- Absolute: ≥ 30

**Analysis:**

1. **VIX ≥ 30 Absolute Threshold**:
   - ✅ **Standard Level**: VIX ≥ 30 is widely recognized as elevated fear
   - ✅ **Appropriate**: Used in combination with MOVE ≥ 140
   - ✅ **Validated**: March 2020 had VIX 82.69 (far above threshold)

2. **VIX ≥ 75th Percentile**:
   - ✅ **Good Design**: Adaptive threshold
   - ✅ **Appropriate**: Catches elevated VIX relative to recent history

**Recommendation**: 
- ✅ Keep VIX ≥ 30 absolute threshold
- ✅ Keep VIX ≥ 75th percentile threshold
- ✅ Current thresholds are appropriate

---

### Combined Threshold Analysis

**Current Logic:**
- **(MOVE ≥ 90th percentile/140 AND VIX ≥ 75th percentile/30)** OR **(MOVE ≥ 160)**

**Analysis:**

1. **Option A (Both Elevated)**: ✅ Well-designed
   - Requires both markets to show stress
   - Good for detecting true systemic crises
   - Validated by March 2020

2. **Option B (MOVE Alone)**: ⚠️ Needs Review
   - Catches bond market crises (SVB, Oct 2022)
   - But may incorrectly classify bond bear markets as systemic crises
   - Should consider VIX level even for MOVE ≥ 160

**Gap**: 
- When MOVE ≥ 160 but VIX < 25, is it truly a LIQUIDITY_CRISIS or BOND_BEAR_MARKET?
- Current system classifies as LIQUIDITY_CRISIS, but BOND_BEAR_MARKET (Priority 4) might be more appropriate

---

## Gap Analysis

### Identified Gaps

1. **Gap #1: MOVE ≥ 160 Without VIX Elevation**
   - **Issue**: MOVE ≥ 160 triggers LIQUIDITY_CRISIS even if VIX < 25
   - **Examples**: October 2022 (MOVE 160.7, VIX 25.0), SVB (MOVE 182.6, VIX 26.0)
   - **Question**: Should these be LIQUIDITY_CRISIS or BOND_BEAR_MARKET?
   - **Research Needed**: Analyze historical bond market crises vs systemic liquidity crises

2. **Gap #2: Duration Requirement**
   - **Issue**: No requirement for sustained elevated levels
   - **Current**: Single-day spike triggers classification
   - **Question**: Should we require MOVE ≥ 160 for X days (e.g., 3 days) to confirm crisis?
   - **Consideration**: Prevents false positives from single-day volatility spikes

3. **Gap #3: Credit Spreads Not Included**
   - **Issue**: Credit spreads (HY spreads, CDS) are not checked
   - **Consideration**: Systemic liquidity crises often show credit stress
   - **Research Needed**: Should we add HY spread ≥ threshold as condition?

4. **Gap #4: Treasury Market Dysfunction**
   - **Issue**: No explicit check for Treasury market dysfunction (bid-ask spreads, trading volumes)
   - **Consideration**: True liquidity crises show Treasury market stress
   - **Research Needed**: Can we proxy this with existing data?

5. **Gap #5: Missing Historical Validation**
   - **Issue**: 2008 Financial Crisis not yet validated
   - **Action**: Get historical data and validate classification

6. **Gap #6: Transition Periods**
   - **Issue**: No handling for transition from normal to crisis
   - **Question**: Should there be a "CRISIS_EMERGING" or "LIQUIDITY_STRESS" regime?
   - **Consideration**: Current system jumps directly to LIQUIDITY_CRISIS

---

## Academic/Research Validation Needed

### Research Questions

1. **MOVE Index Thresholds**:
   - [ ] What MOVE levels historically indicate systemic liquidity crises?
   - [ ] Is 160 an appropriate threshold based on academic research?
   - [ ] Should percentile thresholds be preferred over absolute?

2. **VIX Thresholds**:
   - [ ] What VIX levels indicate systemic equity stress?
   - [ ] Is 30 an appropriate threshold?
   - [ ] Should we require both MOVE and VIX elevated, or is MOVE alone sufficient?

3. **Bond Market vs Systemic Crises**:
   - [ ] How to distinguish bond market crises from systemic liquidity crises?
   - [ ] Should MOVE ≥ 160 with VIX < 25 be classified differently?

4. **Credit Spreads**:
   - [ ] Should HY spreads be included as a condition?
   - [ ] What threshold would indicate systemic stress?

5. **Duration**:
   - [ ] Should we require sustained elevated levels?
   - [ ] What duration (days) would reduce false positives?

---

## Comparison with BOND_BEAR_MARKET Regime

**BOND_BEAR_MARKET Conditions** (Priority 4):
- MOVE ≥ 80th percentile/120
- VIX < 50th percentile/25
- MOVE/VIX ratio > 6
- Fed Funds > 3.5%

**Overlap Analysis**:

**October 2022 Example**:
- MOVE: 160.7 → Matches BOND_BEAR_MARKET (≥ 120) ✅
- VIX: 25.0 → Matches BOND_BEAR_MARKET (< 25) ✅
- MOVE/VIX: 6.4 → Matches BOND_BEAR_MARKET (> 6) ✅
- Fed Funds: 3.25% → Does NOT match BOND_BEAR_MARKET (< 3.5%) ❌

**Current Classification**: LIQUIDITY_CRISIS (Priority 1) takes precedence

**Question**: Should October 2022 be:
1. LIQUIDITY_CRISIS (current) - because MOVE ≥ 160
2. BOND_BEAR_MARKET (alternative) - because it's bond-specific stress
3. Need additional conditions to distinguish

**Research Needed**: Analyze historical data to see if MOVE ≥ 160 with VIX < 30 should be BOND_BEAR_MARKET vs LIQUIDITY_CRISIS

---

## Recommendations

### High Priority

1. **Add VIX Floor for MOVE ≥ 160**:
   - **Option A**: Require VIX ≥ 20 even when MOVE ≥ 160 (reduces false positives)
   - **Option B**: Keep current logic but add note that MOVE ≥ 160 with VIX < 25 may indicate BOND_BEAR_MARKET
   - **Recommendation**: Test Option A - require VIX ≥ 20

2. **Validate 2008 Financial Crisis**:
   - Get historical MOVE/VIX data
   - Verify classification would be correct
   - Document findings

3. **Differentiate Bond Market Crises**:
   - Research when MOVE ≥ 160 indicates systemic crisis vs bond-specific stress
   - Consider adding condition: "MOVE ≥ 160 AND VIX ≥ 20" for LIQUIDITY_CRISIS
   - If VIX < 20, classify as BOND_BEAR_MARKET (if other conditions match)

### Medium Priority

4. **Add Duration Requirement**:
   - Consider requiring MOVE ≥ 140 for 3+ days for Option A (percentile-based)
   - Keep MOVE ≥ 160 as single-day trigger (too extreme to delay)
   - **Research Needed**: Test impact on false positives

5. **Review October 2022 Classification**:
   - Deep dive into whether it was truly systemic crisis or bond bear market
   - Consult academic/practitioner sources
   - Determine if classification should change

### Low Priority

6. **Add Credit Spreads** (if data available):
   - Consider HY spread ≥ threshold as additional condition
   - Research appropriate threshold
   - Test impact on classification

7. **Add Treasury Market Indicators** (if data available):
   - Consider bid-ask spreads or trading volumes
   - Proxy with existing data if possible

---

## Test Cases to Add

1. **2008 Financial Crisis**:
   - Get MOVE/VIX data for September-October 2008
   - Verify classification
   - Add to test suite

2. **Bond Bear Market vs Crisis**:
   - October 2022 (MOVE 160.7, VIX 25.0)
   - Should this be LIQUIDITY_CRISIS or BOND_BEAR_MARKET?
   - Add test case once research complete

3. **False Positive Test**:
   - Single-day MOVE spike ≥ 160 but not sustained
   - Verify if duration requirement needed

4. **MOVE ≥ 160 with Low VIX**:
   - SVB crisis (MOVE 182.6, VIX 26.0)
   - October 2022 (MOVE 160.7, VIX 25.0)
   - Test if VIX floor would change classification

---

## Validation Metrics

### Historical Accuracy (So Far)

| Event | Date | MOVE | VIX | Classification | Correct? |
|-------|------|------|-----|----------------|----------|
| March 2020 COVID | 2020-03-23 | 164.0 | 82.69 | LIQUIDITY_CRISIS | ✅ Yes |
| March 2023 SVB | 2023-03-20 | 182.6 | 26.0 | LIQUIDITY_CRISIS | ✅ Yes* |
| October 2022 | 2022-10-12 | 160.7 | 25.0 | LIQUIDITY_CRISIS | ⚠️ Questionable |

*SVB classification is correct per absolute threshold, but VIX was moderate (26), raising question about whether this should be LIQUIDITY_CRISIS or BOND_BEAR_MARKET.

**Preliminary Accuracy**: 2/3 clearly correct, 1/3 needs further research

---

## Next Steps

1. ✅ Complete historical validation for March 2020 and March 2023 SVB
2. ⚠️ Research October 2022 classification (crisis vs bond bear market)
3. ❌ Get and validate 2008 Financial Crisis data
4. ❌ Research MOVE ≥ 160 threshold with low VIX scenarios
5. ❌ Test impact of adding VIX ≥ 20 floor for MOVE ≥ 160
6. ❌ Research duration requirement for percentile-based trigger
7. ❌ Review academic literature on systemic liquidity crises

---

## Questions for Further Research

1. **Threshold Questions**:
   - Is MOVE ≥ 160 the right absolute threshold?
   - Should we require VIX ≥ 20 even when MOVE ≥ 160?
   - Should percentile thresholds be preferred?

2. **Classification Questions**:
   - How to distinguish systemic liquidity crises from bond bear markets?
   - Should October 2022 be LIQUIDITY_CRISIS or BOND_BEAR_MARKET?
   - Should we add more granular regimes (CRISIS_EMERGING, etc.)?

3. **Data Questions**:
   - Should credit spreads be included?
   - Should Treasury market dysfunction be checked?
   - Can we proxy with existing data?

4. **Implementation Questions**:
   - Should we add duration requirement?
   - Should we smooth regime classifications over time?
   - How to handle transition periods?

---

**Report Status**: Initial Analysis Complete  
**Next Review**: After completing additional historical validation and threshold research

