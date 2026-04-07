"""Ground Truth Market Regime Labels for Supervised Learning.

This module defines hand-labeled historical market regime periods based on
well-documented economic events. These labels serve as training data for
the regime classification system.

Data Range: 2016-2024 (aligned with available MOVE/VIX/FRED data)

Regime Definitions (8-Regime Framework):
1. CRISIS       - Systemic stress (MOVE>140, VIX>35, liquidity breakdown)
2. STAGFLATION  - Growth falling + Inflation rising (worst combo)
3. INFLATION_SHOCK - Unexpected inflation, Fed hawkish, bonds selling off
4. TIGHTENING   - Normal Fed hiking cycle, curve flattening
5. EASING       - Fed cutting cycle, curve steepening
6. RISK_OFF     - Fear/caution (VIX elevated, negative momentum)
7. RISK_ON      - Bull market (low VIX, positive momentum, tight spreads)
8. GOLDILOCKS   - Perfect conditions (low vol, ~2% inflation, growth)

Labeling Methodology:
- Primary sources: Fed minutes, NBER, financial news archives
- Key indicators: VIX levels, MOVE levels, Fed Funds changes, CPI readings
- Transitions: 5-day buffer zones between major regime shifts
"""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import List, Optional, Dict


class MarketRegime(Enum):
    """The 8 primary market regimes."""
    CRISIS = "CRISIS"
    STAGFLATION = "STAGFLATION"
    INFLATION_SHOCK = "INFLATION_SHOCK"
    TIGHTENING = "TIGHTENING"
    EASING = "EASING"
    RISK_OFF = "RISK_OFF"
    RISK_ON = "RISK_ON"
    GOLDILOCKS = "GOLDILOCKS"


@dataclass
class RegimePeriod:
    """A labeled period with a specific market regime."""
    start_date: date
    end_date: date
    regime: MarketRegime
    description: str
    confidence: float = 1.0  # 1.0 = certain, 0.5 = transitional
    
    # Key indicators that justify the label (for documentation)
    vix_range: Optional[str] = None
    move_range: Optional[str] = None
    fed_funds: Optional[str] = None
    cpi_yoy: Optional[str] = None
    notes: Optional[str] = None


# =============================================================================
# GROUND TRUTH LABELS: 2016-2024
# =============================================================================

GROUND_TRUTH_REGIMES: List[RegimePeriod] = [
    
    # -------------------------------------------------------------------------
    # 2016: Late-cycle expansion, post-Fed liftoff (Dec 2015)
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2016, 1, 1),
        end_date=date(2016, 2, 11),
        regime=MarketRegime.RISK_OFF,
        description="China growth fears, oil crash - global risk-off",
        vix_range="20-28",
        move_range="80-100",
        fed_funds="0.25-0.50%",
        cpi_yoy="~1%",
        notes="S&P fell 10%+, China circuit breakers, oil <$30"
    ),
    RegimePeriod(
        start_date=date(2016, 2, 12),
        end_date=date(2016, 6, 23),
        regime=MarketRegime.RISK_ON,
        description="Recovery rally - global central bank support",
        vix_range="13-18",
        move_range="70-85",
        fed_funds="0.25-0.50%",
        cpi_yoy="~1%",
        notes="ECB QE expansion, Fed patient, oil recovery"
    ),
    RegimePeriod(
        start_date=date(2016, 6, 24),
        end_date=date(2016, 7, 8),
        regime=MarketRegime.RISK_OFF,
        description="Brexit shock - UK votes to leave EU",
        vix_range="20-26",
        move_range="85-105",
        fed_funds="0.25-0.50%",
        cpi_yoy="~1%",
        notes="GBP crashed, global equities sold off, flight to quality"
    ),
    RegimePeriod(
        start_date=date(2016, 7, 9),
        end_date=date(2016, 11, 8),
        regime=MarketRegime.RISK_ON,
        description="Post-Brexit recovery, pre-election calm",
        vix_range="11-15",
        move_range="60-75",
        fed_funds="0.25-0.50%",
        cpi_yoy="~1.5%",
        notes="Markets shrugged off Brexit, low vol rally"
    ),
    RegimePeriod(
        start_date=date(2016, 11, 9),
        end_date=date(2016, 12, 31),
        regime=MarketRegime.RISK_ON,
        description="Trump rally - tax cuts, deregulation hopes",
        vix_range="11-14",
        move_range="70-85",
        fed_funds="0.50-0.75%",
        cpi_yoy="~1.7%",
        notes="Reflation trade, banks rallied, Dec rate hike"
    ),
    
    # -------------------------------------------------------------------------
    # 2017: The Goldilocks Year - low vol, low inflation, steady growth
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2017, 1, 1),
        end_date=date(2017, 12, 31),
        regime=MarketRegime.GOLDILOCKS,
        description="Perfect conditions - the 'low vol melt-up'",
        vix_range="9-12",
        move_range="50-65",
        fed_funds="0.75-1.50%",
        cpi_yoy="1.5-2.2%",
        notes="VIX avg ~11 (historic low), S&P up 19%, synchronized global growth"
    ),
    
    # -------------------------------------------------------------------------
    # 2018: Volatility returns, trade war, Fed tightening
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2018, 1, 1),
        end_date=date(2018, 1, 26),
        regime=MarketRegime.RISK_ON,
        description="January melt-up continuation",
        vix_range="9-12",
        move_range="55-65",
        fed_funds="1.25-1.50%",
        cpi_yoy="~2.1%",
        notes="Tax cut euphoria peak, S&P up 7% in Jan alone"
    ),
    RegimePeriod(
        start_date=date(2018, 1, 27),
        end_date=date(2018, 2, 9),
        regime=MarketRegime.RISK_OFF,
        description="Volmageddon - VIX spike, XIV collapse",
        vix_range="17-50",
        move_range="70-95",
        fed_funds="1.25-1.50%",
        cpi_yoy="~2.2%",
        notes="VIX hit 50 intraday, XIV ETF liquidated, fastest 10% drop"
    ),
    RegimePeriod(
        start_date=date(2018, 2, 10),
        end_date=date(2018, 9, 20),
        regime=MarketRegime.TIGHTENING,
        description="Fed hiking cycle - 'gradual normalization'",
        vix_range="12-18",
        move_range="55-75",
        fed_funds="1.50-2.25%",
        cpi_yoy="2.1-2.9%",
        notes="4 rate hikes in 2018, trade war escalation began"
    ),
    RegimePeriod(
        start_date=date(2018, 9, 21),
        end_date=date(2018, 12, 24),
        regime=MarketRegime.RISK_OFF,
        description="Q4 selloff - Fed 'autopilot', trade war, shutdown",
        vix_range="16-36",
        move_range="75-110",
        fed_funds="2.25-2.50%",
        cpi_yoy="~2.2%",
        notes="S&P fell 20%, Powell 'long way from neutral', worst Dec since 1931"
    ),
    
    # -------------------------------------------------------------------------
    # 2019: Fed pivot, rate cuts, repo crisis
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2018, 12, 25),
        end_date=date(2019, 4, 30),
        regime=MarketRegime.RISK_ON,
        description="Powell pivot rally - 'patient' Fed",
        vix_range="13-22",
        move_range="60-85",
        fed_funds="2.25-2.50%",
        cpi_yoy="~1.9%",
        notes="Fed paused hikes in Jan, dovish pivot, S&P recovered"
    ),
    RegimePeriod(
        start_date=date(2019, 5, 1),
        end_date=date(2019, 6, 3),
        regime=MarketRegime.RISK_OFF,
        description="Trade war escalation - May selloff",
        vix_range="15-23",
        move_range="70-90",
        fed_funds="2.25-2.50%",
        cpi_yoy="~1.8%",
        notes="Trump tariff threats, Huawei ban, curve inverted"
    ),
    RegimePeriod(
        start_date=date(2019, 6, 4),
        end_date=date(2019, 7, 30),
        regime=MarketRegime.EASING,
        description="Fed signals rate cuts - 'mid-cycle adjustment'",
        vix_range="12-17",
        move_range="60-80",
        fed_funds="2.25-2.50%",
        cpi_yoy="~1.8%",
        notes="Powell signaled cuts at June FOMC, markets rallied"
    ),
    RegimePeriod(
        start_date=date(2019, 7, 31),
        end_date=date(2019, 10, 30),
        regime=MarketRegime.EASING,
        description="Insurance cuts - 3 rate cuts",
        vix_range="12-21",
        move_range="55-85",
        fed_funds="1.50-2.25%",
        cpi_yoy="~1.7%",
        notes="3 'insurance' cuts (Jul, Sep, Oct), repo crisis in Sep"
    ),
    RegimePeriod(
        start_date=date(2019, 10, 31),
        end_date=date(2019, 12, 31),
        regime=MarketRegime.GOLDILOCKS,
        description="Year-end rally - Phase 1 trade deal optimism",
        vix_range="11-16",
        move_range="55-70",
        fed_funds="1.50-1.75%",
        cpi_yoy="~2.0%",
        notes="VIX back to 12, S&P hit all-time highs, perfect soft landing"
    ),
    
    # -------------------------------------------------------------------------
    # 2020: COVID Crisis and Recovery
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2020, 1, 1),
        end_date=date(2020, 2, 19),
        regime=MarketRegime.RISK_ON,
        description="Pre-COVID complacency",
        vix_range="12-17",
        move_range="55-70",
        fed_funds="1.50-1.75%",
        cpi_yoy="~2.3%",
        notes="Markets ignored Wuhan news, S&P hit ATH on Feb 19"
    ),
    RegimePeriod(
        start_date=date(2020, 2, 20),
        end_date=date(2020, 3, 23),
        regime=MarketRegime.CRISIS,
        description="COVID crash - fastest bear market in history",
        vix_range="25-82",
        move_range="90-164",
        fed_funds="0.00-1.75%",
        cpi_yoy="~1.5%",
        confidence=1.0,
        notes="VIX hit 82, MOVE hit 164, S&P fell 34% in 23 days, circuit breakers"
    ),
    RegimePeriod(
        start_date=date(2020, 3, 24),
        end_date=date(2020, 6, 10),
        regime=MarketRegime.EASING,
        description="Fed bazooka - unlimited QE, markets stabilize",
        vix_range="25-60",
        move_range="80-130",
        fed_funds="0.00-0.25%",
        cpi_yoy="~0.5%",
        notes="Fed cut to zero, launched QE infinity, fiscal stimulus passed"
    ),
    RegimePeriod(
        start_date=date(2020, 6, 11),
        end_date=date(2020, 9, 2),
        regime=MarketRegime.RISK_ON,
        description="Reopening rally - V-shaped recovery narrative",
        vix_range="22-35",
        move_range="55-80",
        fed_funds="0.00-0.25%",
        cpi_yoy="~1.0%",
        notes="Tech-led rally, S&P recovered all losses by Aug"
    ),
    RegimePeriod(
        start_date=date(2020, 9, 3),
        end_date=date(2020, 10, 31),
        regime=MarketRegime.RISK_OFF,
        description="September correction - election uncertainty",
        vix_range="24-38",
        move_range="55-75",
        fed_funds="0.00-0.25%",
        cpi_yoy="~1.2%",
        notes="Tech bubble concerns, election anxiety, stimulus stalemate"
    ),
    RegimePeriod(
        start_date=date(2020, 11, 1),
        end_date=date(2020, 12, 31),
        regime=MarketRegime.RISK_ON,
        description="Post-election + vaccine rally",
        vix_range="20-30",
        move_range="55-75",
        fed_funds="0.00-0.25%",
        cpi_yoy="~1.4%",
        notes="Biden win, Pfizer vaccine 90% effective, rotation to value"
    ),
    
    # -------------------------------------------------------------------------
    # 2021: Stimulus-fueled boom, inflation building
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2021, 1, 1),
        end_date=date(2021, 2, 12),
        regime=MarketRegime.RISK_ON,
        description="Meme stock mania, stimulus checks, reopening",
        vix_range="19-37",
        move_range="55-75",
        fed_funds="0.00-0.25%",
        cpi_yoy="~1.4%",
        notes="GME squeeze, SPAC boom, $1.9T stimulus proposed"
    ),
    RegimePeriod(
        start_date=date(2021, 2, 13),
        end_date=date(2021, 3, 8),
        regime=MarketRegime.RISK_OFF,
        description="Rates tantrum - growth to value rotation",
        vix_range="19-29",
        move_range="60-85",
        fed_funds="0.00-0.25%",
        cpi_yoy="~1.7%",
        notes="10Y yield spiked to 1.6%, growth stocks sold off"
    ),
    RegimePeriod(
        start_date=date(2021, 3, 9),
        end_date=date(2021, 9, 2),
        regime=MarketRegime.RISK_ON,
        description="Everything rally - stimulus, reopening, TINA",
        vix_range="15-22",
        move_range="50-70",
        fed_funds="0.00-0.25%",
        cpi_yoy="2.6-5.4%",
        notes="CPI rising but 'transitory', S&P kept hitting ATHs, VIX fell"
    ),
    RegimePeriod(
        start_date=date(2021, 9, 3),
        end_date=date(2021, 10, 4),
        regime=MarketRegime.RISK_OFF,
        description="September seasonal weakness, Evergrande fears",
        vix_range="17-25",
        move_range="55-75",
        fed_funds="0.00-0.25%",
        cpi_yoy="~5.4%",
        notes="China property crisis, debt ceiling, supply chain woes"
    ),
    RegimePeriod(
        start_date=date(2021, 10, 5),
        end_date=date(2021, 11, 24),
        regime=MarketRegime.RISK_ON,
        description="Q4 rally - earnings strong, Powell reappointed",
        vix_range="15-20",
        move_range="55-70",
        fed_funds="0.00-0.25%",
        cpi_yoy="5.4-6.2%",
        notes="S&P hit ATHs, VIX low teens, inflation dismissed"
    ),
    RegimePeriod(
        start_date=date(2021, 11, 25),
        end_date=date(2021, 12, 31),
        regime=MarketRegime.RISK_OFF,
        description="Omicron scare + Fed pivot hawkish",
        vix_range="17-31",
        move_range="65-95",
        fed_funds="0.00-0.25%",
        cpi_yoy="~7.0%",
        notes="Powell retired 'transitory', accelerated taper, Omicron variant"
    ),
    
    # -------------------------------------------------------------------------
    # 2022: The Great Inflation Shock - Fed's fastest hike cycle in 40 years
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2022, 1, 1),
        end_date=date(2022, 3, 15),
        regime=MarketRegime.INFLATION_SHOCK,
        description="Russia invasion, inflation surging, Fed behind curve",
        vix_range="20-37",
        move_range="80-140",
        fed_funds="0.00-0.50%",
        cpi_yoy="7.0-8.5%",
        confidence=1.0,
        notes="Ukraine war, oil spiked to $130, CPI exploded, first hike Mar 16"
    ),
    RegimePeriod(
        start_date=date(2022, 3, 16),
        end_date=date(2022, 6, 15),
        regime=MarketRegime.TIGHTENING,
        description="Aggressive Fed - 50bp then 75bp hikes",
        vix_range="22-35",
        move_range="100-135",
        fed_funds="0.50-1.75%",
        cpi_yoy="8.3-9.1%",
        notes="50bp May, 75bp June (first since 1994), bonds crashed"
    ),
    RegimePeriod(
        start_date=date(2022, 6, 16),
        end_date=date(2022, 8, 16),
        regime=MarketRegime.RISK_ON,
        description="Bear market rally - 'Fed pivot' hopium",
        vix_range="19-27",
        move_range="100-130",
        fed_funds="1.75-2.50%",
        cpi_yoy="~8.5%",
        notes="S&P rallied 17% from June lows, peak inflation hopes"
    ),
    RegimePeriod(
        start_date=date(2022, 8, 17),
        end_date=date(2022, 10, 13),
        regime=MarketRegime.TIGHTENING,
        description="Jackson Hole hawk shock - 'pain' comment",
        vix_range="23-33",
        move_range="110-150",
        fed_funds="2.50-3.25%",
        cpi_yoy="7.7-8.2%",
        notes="Powell's 'pain' speech, S&P retested June lows, UK gilt crisis"
    ),
    RegimePeriod(
        start_date=date(2022, 10, 14),
        end_date=date(2022, 12, 31),
        regime=MarketRegime.TIGHTENING,
        description="Q4 recovery - inflation cooling, slower hike pace",
        vix_range="19-26",
        move_range="100-125",
        fed_funds="3.25-4.50%",
        cpi_yoy="6.5-7.7%",
        notes="50bp Dec (after 4x 75bp), soft landing hopes returned"
    ),
    
    # -------------------------------------------------------------------------
    # 2023: Banking crisis, disinflation, 'higher for longer'
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2023, 1, 1),
        end_date=date(2023, 2, 1),
        regime=MarketRegime.RISK_ON,
        description="January rally - soft landing narrative",
        vix_range="17-22",
        move_range="95-115",
        fed_funds="4.25-4.50%",
        cpi_yoy="~6.4%",
        notes="Tech rallied, VIX fell, 25bp hike (slower pace)"
    ),
    RegimePeriod(
        start_date=date(2023, 2, 2),
        end_date=date(2023, 3, 8),
        regime=MarketRegime.TIGHTENING,
        description="Higher for longer - hot jobs data",
        vix_range="18-23",
        move_range="105-130",
        fed_funds="4.50-4.75%",
        cpi_yoy="~6.0%",
        notes="Strong NFP, hawkish Powell, 50bp back on table"
    ),
    RegimePeriod(
        start_date=date(2023, 3, 9),
        end_date=date(2023, 3, 27),
        regime=MarketRegime.CRISIS,
        description="Regional bank crisis - SVB, Signature, Credit Suisse",
        vix_range="19-31",
        move_range="130-199",
        fed_funds="4.75-5.00%",
        cpi_yoy="~5.0%",
        confidence=1.0,
        notes="SVB failed (2nd largest bank failure), MOVE hit 199, fed still hiked"
    ),
    RegimePeriod(
        start_date=date(2023, 3, 28),
        end_date=date(2023, 5, 3),
        regime=MarketRegime.EASING,
        description="Bank crisis contained - Fed backstop worked",
        vix_range="16-21",
        move_range="100-140",
        fed_funds="4.75-5.25%",
        cpi_yoy="~4.9%",
        notes="BTFP program, deposit guarantees, VIX fell, last hike May"
    ),
    RegimePeriod(
        start_date=date(2023, 5, 4),
        end_date=date(2023, 7, 27),
        regime=MarketRegime.RISK_ON,
        description="AI rally - Nvidia, ChatGPT mania",
        vix_range="12-18",
        move_range="90-120",
        fed_funds="5.00-5.50%",
        cpi_yoy="3.0-4.0%",
        notes="VIX hit 12, S&P up 20% YTD, Magnificent 7 led"
    ),
    RegimePeriod(
        start_date=date(2023, 7, 28),
        end_date=date(2023, 10, 27),
        regime=MarketRegime.TIGHTENING,
        description="Higher for longer reality check",
        vix_range="13-23",
        move_range="100-140",
        fed_funds="5.25-5.50%",
        cpi_yoy="3.2-3.7%",
        notes="Long bond selloff, 10Y hit 5%, S&P corrected 10%"
    ),
    RegimePeriod(
        start_date=date(2023, 10, 28),
        end_date=date(2023, 12, 31),
        regime=MarketRegime.RISK_ON,
        description="Year-end rally - Fed pivot confirmed",
        vix_range="12-16",
        move_range="85-115",
        fed_funds="5.25-5.50%",
        cpi_yoy="~3.1%",
        notes="Inflation falling, Fed dot plot showed 3 cuts in 2024, S&P +16%"
    ),
    
    # -------------------------------------------------------------------------
    # 2024: Waiting for rate cuts, AI continues, election year
    # -------------------------------------------------------------------------
    RegimePeriod(
        start_date=date(2024, 1, 1),
        end_date=date(2024, 4, 15),
        regime=MarketRegime.RISK_ON,
        description="Q1 rally - soft landing optimism",
        vix_range="12-18",
        move_range="80-110",
        fed_funds="5.25-5.50%",
        cpi_yoy="3.1-3.5%",
        notes="S&P ATHs, VIX low, 6-7 cuts priced became 2-3 cuts"
    ),
    RegimePeriod(
        start_date=date(2024, 4, 16),
        end_date=date(2024, 5, 23),
        regime=MarketRegime.TIGHTENING,
        description="Hot inflation - rate cut hopes fade",
        vix_range="14-21",
        move_range="100-120",
        fed_funds="5.25-5.50%",
        cpi_yoy="~3.4%",
        notes="CPI surprised hot, 'higher for longer' returned, April pullback"
    ),
    RegimePeriod(
        start_date=date(2024, 5, 24),
        end_date=date(2024, 7, 16),
        regime=MarketRegime.RISK_ON,
        description="Summer melt-up - AI/Nvidia leadership",
        vix_range="11-14",
        move_range="85-100",
        fed_funds="5.25-5.50%",
        cpi_yoy="~3.0%",
        notes="VIX hit 11, Nvidia world's most valuable, S&P new ATHs"
    ),
    RegimePeriod(
        start_date=date(2024, 7, 17),
        end_date=date(2024, 8, 5),
        regime=MarketRegime.RISK_OFF,
        description="Rotation shock + yen carry unwind",
        vix_range="15-65",
        move_range="95-130",
        fed_funds="5.25-5.50%",
        cpi_yoy="~2.9%",
        notes="VIX spiked to 65 intraday (Aug 5), yen carry trade blew up"
    ),
    RegimePeriod(
        start_date=date(2024, 8, 6),
        end_date=date(2024, 9, 17),
        regime=MarketRegime.RISK_ON,
        description="Recovery - Fed pivot imminent",
        vix_range="14-22",
        move_range="90-115",
        fed_funds="5.25-5.50%",
        cpi_yoy="~2.5%",
        notes="Market recovered, Powell Jackson Hole dovish, cut expected"
    ),
    RegimePeriod(
        start_date=date(2024, 9, 18),
        end_date=date(2024, 12, 27),  # Current
        regime=MarketRegime.EASING,
        description="Fed cutting cycle begins - 50bp start",
        vix_range="13-23",
        move_range="85-115",
        fed_funds="4.25-5.00%",
        cpi_yoy="~2.7%",
        notes="Fed cut 50bp Sep, 25bp Nov, 25bp Dec, soft landing achieved?"
    ),
]


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def get_regime_for_date(target_date: date) -> Optional[RegimePeriod]:
    """
    Get the regime classification for a specific date.
    
    Args:
        target_date: The date to look up
        
    Returns:
        RegimePeriod if found, None if date is outside labeled range
    """
    # Convert target_date to date if it's a Timestamp
    if hasattr(target_date, 'date'):
        target_date = target_date.date()
    
    for period in GROUND_TRUTH_REGIMES:
        if period.start_date <= target_date <= period.end_date:
            return period
    return None


def get_regime_label(target_date: date) -> Optional[str]:
    """
    Get just the regime label string for a date.
    
    Args:
        target_date: The date to look up
        
    Returns:
        Regime string (e.g., "CRISIS", "RISK_ON") or None
    """
    period = get_regime_for_date(target_date)
    return period.regime.value if period else None


def get_all_regime_labels() -> Dict[date, str]:
    """
    Generate a dictionary of all dates to regime labels.
    
    Returns:
        Dict mapping each date to its regime label
    """
    from datetime import timedelta
    
    labels = {}
    for period in GROUND_TRUTH_REGIMES:
        current = period.start_date
        while current <= period.end_date:
            labels[current] = period.regime.value
            current += timedelta(days=1)
    return labels


def get_regime_statistics() -> Dict[str, int]:
    """
    Count the number of days in each regime type.
    
    Returns:
        Dict mapping regime name to day count
    """
    from datetime import timedelta
    
    counts = {regime.value: 0 for regime in MarketRegime}
    
    for period in GROUND_TRUTH_REGIMES:
        days = (period.end_date - period.start_date).days + 1
        counts[period.regime.value] += days
    
    return counts


def validate_ground_truth() -> List[str]:
    """
    Validate ground truth labels for gaps and overlaps.
    
    Returns:
        List of validation error messages (empty if valid)
    """
    from datetime import timedelta
    
    errors = []
    
    # Sort by start date
    sorted_periods = sorted(GROUND_TRUTH_REGIMES, key=lambda x: x.start_date)
    
    for i in range(len(sorted_periods) - 1):
        current = sorted_periods[i]
        next_period = sorted_periods[i + 1]
        
        expected_next = current.end_date + timedelta(days=1)
        
        if next_period.start_date < current.end_date:
            errors.append(
                f"OVERLAP: {current.description} ends {current.end_date}, "
                f"but {next_period.description} starts {next_period.start_date}"
            )
        elif next_period.start_date > expected_next:
            gap_days = (next_period.start_date - expected_next).days
            errors.append(
                f"GAP: {gap_days} days between {current.end_date} and {next_period.start_date}"
            )
    
    return errors


# =============================================================================
# 8-REGIME TO 6-REGIME MAPPING (for RL Action Space)
# =============================================================================

# Mapping from 8-regime labels to 6-regime action indices
# 
# The RL environment uses 6 regimes (GOLDILOCKS and STAGFLATION removed):
# 0: CRISIS
# 1: INFLATION_SHOCK
# 2: TIGHTENING  
# 3: EASING
# 4: RISK_OFF
# 5: RISK_ON
#
# GOLDILOCKS → RISK_ON (5): "Perfect conditions" are effectively captured by RISK_ON
# STAGFLATION → INFLATION_SHOCK (1): Stagflation = inflation with bad growth, prioritize inflation response

REGIME_TO_ACTION_MAP = {
    "CRISIS": 0,
    "STAGFLATION": 1,       # Map to INFLATION_SHOCK (inflation takes priority)
    "INFLATION_SHOCK": 1,
    "TIGHTENING": 2,
    "EASING": 3,
    "RISK_OFF": 4,
    "RISK_ON": 5,
    "GOLDILOCKS": 5,        # Map to RISK_ON (ideal conditions → risk on)
}


def get_regime_action_index(regime_label: Optional[str]) -> Optional[int]:
    """
    Convert 8-regime ground truth label to 6-regime action index.
    
    Args:
        regime_label: The regime string (e.g., "CRISIS", "GOLDILOCKS")
        
    Returns:
        Action index (0-5) or None if label is None
    """
    if regime_label is None:
        return None
    return REGIME_TO_ACTION_MAP.get(regime_label, None)


def get_regime_action_for_date(target_date: date) -> Optional[int]:
    """
    Get 6-regime action index for a specific date.
    
    Args:
        target_date: The date to look up
        
    Returns:
        Action index (0-5) or None if not labeled
    """
    label = get_regime_label(target_date)
    return get_regime_action_index(label)


# =============================================================================
# SUMMARY STATISTICS (for verification)
# =============================================================================

if __name__ == "__main__":
    # Print summary when run directly
    print("\n" + "="*70)
    print("GROUND TRUTH REGIME LABELS - SUMMARY")
    print("="*70)
    
    # Validate
    errors = validate_ground_truth()
    if errors:
        print("\n[!] VALIDATION ERRORS:")
        for err in errors:
            print(f"  - {err}")
    else:
        print("\n[OK] Validation passed: No gaps or overlaps")
    
    # Statistics
    print("\nRegime Statistics (days per regime):")
    stats = get_regime_statistics()
    total_days = sum(stats.values())
    for regime, days in sorted(stats.items(), key=lambda x: -x[1]):
        pct = days / total_days * 100
        print(f"  {regime:20s}: {days:4d} days ({pct:5.1f}%)")
    print(f"  {'TOTAL':20s}: {total_days:4d} days")
    
    # Period count
    print(f"\nTotal labeled periods: {len(GROUND_TRUTH_REGIMES)}")
    
    # Date range
    first = min(p.start_date for p in GROUND_TRUTH_REGIMES)
    last = max(p.end_date for p in GROUND_TRUTH_REGIMES)
    print(f"Date range: {first} to {last}")
    
    # Crisis periods
    print("\nCRISIS Periods:")
    for p in GROUND_TRUTH_REGIMES:
        if p.regime == MarketRegime.CRISIS:
            print(f"  - {p.start_date} to {p.end_date}: {p.description}")

