"""Phase 2: Curated knowledge for the Macro Assistant (regime, glossary, concept cards).

Used by the RAG pipeline to ground answers in economic definitions and our regime logic.
"""

from __future__ import annotations

from typing import List, Tuple

# (title, text) chunks for embedding and retrieval
KNOWLEDGE_CHUNKS: List[Tuple[str, str]] = [
    # ---- Regime summary ----
    (
        "Market regime classification overview",
        "Our system classifies the market into 13 rule-based regimes using MOVE, VIX, Fed Funds, "
        "CPI, yield curve spreads, and TLT/SPY correlation. Priority order: 1 LIQUIDITY_CRISIS (MOVE≥140 & VIX≥30 or MOVE≥160), "
        "2 EQUITY_CRISIS (VIX≥40, MOVE low, MOVE/VIX<3), 3 STAGFLATION (high MOVE, FF>4%, CPI>3%, positive correlation), "
        "4 BOND_BEAR_MARKET (high MOVE, low VIX, MOVE/VIX>6), 5 INFLATION_STRESS, 6 HAWKISH, 7 TIGHTENING_PLATEAU, "
        "8 RATE_NORMALIZATION, 9 DOVISH_PIVOT, 10 FLIGHT_TO_QUALITY, 11 GOLDILOCKS, 12 RISK_ON, 13 TRANSITIONAL (default). "
        "Percentile-based thresholds adapt to history; absolute thresholds (e.g. MOVE≥160) override.",
    ),
    (
        "LIQUIDITY_CRISIS and EQUITY_CRISIS regimes",
        "LIQUIDITY_CRISIS: Extreme volatility in both bonds and equities (systemic stress). Trigger: MOVE at 90th percentile or ≥140 AND VIX at 75th percentile or ≥30; OR MOVE≥160. "
        "EQUITY_CRISIS: Equity-specific stress while bonds are calm. Trigger: VIX at 90th percentile or ≥40, MOVE below 50th percentile, MOVE/VIX ratio < 3.",
    ),
    (
        "STAGFLATION and BOND_BEAR_MARKET regimes",
        "STAGFLATION: High rates, positive TLT/SPY correlation, elevated vol, inflation above 3%. Trigger: MOVE≥75th pct, Fed Funds>4%, correlation>0.15, CPI>3%, VIX≥50th pct. "
        "BOND_BEAR_MARKET: Bond volatility elevated (MOVE high), equities calm (VIX low), MOVE/VIX>6, Fed Funds>3.5%.",
    ),
    (
        "GOLDILOCKS and RISK_ON regimes",
        "GOLDILOCKS: Optimal conditions—low volatility (MOVE and VIX low), CPI in 1–2.5% range, Fed Funds<3%, negative TLT/SPY correlation (bonds hedging). "
        "RISK_ON: Normal risk appetite; MOVE and VIX below 50th percentile, CPI<3%.",
    ),
    (
        "Yield curve and recession signals",
        "The 10Y–2Y spread (T10Y2Y) and 10Y–3M spread (T10Y3M) are key. When the curve inverts (spread negative), short rates exceed long rates; historically this has preceded recessions by 12–18 months. "
        "Our yield curve analysis reports shape (Normal / Flat / Inverted), inversion depth and duration, and recession-style signals. Deep or prolonged inversion raises recession probability.",
    ),
    # ---- Series glossary ----
    ("M2 and money supply", "M2 (series_id M2SL) is the broad money stock in billions of dollars—cash, checking, savings, and small time deposits. M2 velocity (M2V) is nominal GDP divided by M2; it reflects how often money turns over. Our money supply analysis includes M2, velocity, net liquidity (Fed assets minus TGA and RRP), and the money multiplier."),
    ("GDP and output", "GDP (series_id GDPC1) is real gross domestic product in billions of chained dollars. It is quarterly. Use the same scale (billions) as M2 when plotting together."),
    ("Inflation and inflation expectations", "CPI (CPIAUCSL) is the headline consumer price index level. Core CPI (CPILFESL) excludes food and energy. "
     "Inflation expectations: T10YIE is the 10-year breakeven inflation rate (market-implied from TIPS vs nominal Treasuries, daily). "
     "MICH is the Michigan 1-year consumer inflation expectation survey (monthly). EXPINF5YR is the Cleveland Fed 5-year expected inflation (monthly). "
     "All expectations series are in percent. Use same-scale (percent) charts when comparing expectations, but NOT with CPI level (index scale ~250-350)."),
    ("Yield curve series", "DGS10 = 10-year Treasury yield, DGS2 = 2-year, DGS3MO = 3-month. T10Y2Y is the 10Y–2Y spread (recession indicator when negative). T10Y3M is the 10Y–3M spread. All in percent. Use same scale when plotting yields together."),
    ("VIX and MOVE", "VIX (^VIX_CLOSE) is the CBOE volatility index for S&P 500 options (equity fear gauge). MOVE (^MOVE_CLOSE) is the ICE BofA MOVE index for Treasury options (bond market volatility). Both are index levels. High MOVE with high VIX suggests systemic stress; high MOVE with low VIX suggests bond-specific stress."),
    ("Shiller CAPE and equity risk premium", "Shiller CAPE (cyclically adjusted P/E) uses 10-year average real earnings. Our series SHILLER_CAPE and SHILLER_PE feed the Equity Risk Premium (ERP): earnings yield minus 10-year Treasury yield. ERP is used in wealth effect analysis to assess equity attractiveness vs bonds."),
    ("Household balance sheet", "TNWBSHNO = household net worth. TABSHNO = total assets, TLBSHNO = total liabilities. BOGZ1FL* series are Fed Z.1 flow-of-funds (e.g. household equities, real estate). Wealth effect analysis uses these for wealth composition (equity vs real estate ratio) and solvency."),
    ("Fed and liquidity series", "FEDFUNDS or DFF = federal funds rate. WALCL = Fed total assets (balance sheet). WDTGAL = Treasury General Account at Fed. RRPONTSYD = reverse repo. Net liquidity in our analysis is Fed assets minus TGA minus RRP."),
    # ---- Concept cards ----
    (
        "Yield curve inversion explained",
        "Yield curve inversion means short-term rates (e.g. 2Y or 3M) are higher than long-term rates (10Y). It often signals market expectation of future rate cuts (recession or easing). "
        "The 10Y–2Y spread is the most cited; the 10Y–3M spread has also been used by the Fed for recession signal. Inversion depth (how negative) and duration matter for recession probability.",
    ),
    (
        "Wealth effect and household wealth",
        "The wealth effect is the idea that changes in household net worth (especially equities and real estate) affect consumption and growth. Our wealth effect analysis tracks household balance sheet composition (equity vs real estate ratio), "
        "Equity Risk Premium (Shiller P/E vs 10Y yield), and MOVE/TLT divergence (whether bonds are hedging equities).",
    ),
    (
        "Equity Risk Premium (ERP)",
        "ERP is the expected excess return of equities over the risk-free rate. We approximate it using Shiller earnings yield (inverse of CAPE) minus the 10-year Treasury yield. "
        "Higher ERP suggests equities are relatively cheap vs bonds; low or negative ERP can indicate stretched valuations.",
    ),
    (
        "Net liquidity",
        "Net liquidity in our framework is Fed total assets (WALCL) minus the Treasury General Account (WDTGAL) minus reverse repo (RRPONTSYD). It reflects private-sector liquidity from the Fed balance sheet. "
        "Shrinking net liquidity (QT) can tighten financial conditions; expansion (QE or crisis facilities) supports liquidity.",
    ),
    (
        "PALS economic plumbing",
        "Our economic plumbing (PALS) analysis covers Productivity (output gap, labor force), Asset integrity (e.g. Tobin's Q), Liquidity (Treasury market depth, Fed facilities), and Solvency (household and corporate balance sheets). "
        "A shock resistance score aggregates these dimensions. Used to assess resilience to shocks.",
    ),
    (
        "MOVE/TLT divergence",
        "We track the 20-day correlation between TLT (long Treasury ETF) and SPY. When correlation is positive, bonds and equities move together (bonds not hedging). "
        "Divergence score and correlation are used in wealth effect analysis and regime logic (e.g. stagflation when correlation > 0.15).",
    ),
    (
        "Fed communications sentiment analysis",
        "Our Fed sentiment tool analyzes recent Federal Reserve documents (speeches, minutes, statements) and scores them on four dimensions: "
        "hawkish_score (positive = hawkish, negative = dovish), rate_direction (positive = higher rates expected), inflation_concern (higher = more concerned), "
        "and growth_concern (higher = more concerned about growth slowdown). The tool aggregates sentiment over a configurable lookback window (default 30 days). "
        "A hawkish score > 0.2 indicates hawkish tone, < -0.2 indicates dovish. Rate direction > 0 suggests the Fed leans toward tightening or holding; < 0 suggests easing bias.",
    ),
]


def get_all_chunks() -> List[Tuple[str, str]]:
    """Return all (title, text) chunks for indexing."""
    return list(KNOWLEDGE_CHUNKS)
