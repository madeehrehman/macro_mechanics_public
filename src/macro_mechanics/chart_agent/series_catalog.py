"""Series catalog for chart agent: maps natural language / keywords to series IDs.

Covers:
- FRED (macro_series_values): money supply, wealth effect, yields, CPI, etc.
- Yield curve: Treasury yields and spreads (DGS*, T10Y2Y, T10Y3M).
- Market data (macro_series_values, source yfinance): SPY_CLOSE, TLT_CLOSE, ^VIX_CLOSE, ^MOVE_CLOSE, etc.
- Shiller (macro_series_values): SHILLER_CAPE, SHILLER_SP500_PRICE, etc.

All series_ids must exist in macro_series_values for the dynamic-chart endpoint to return data.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

# (display_name, series_id) — series_id is the key in macro_series_values
SERIES_CATALOG: List[Tuple[str, str]] = [
    # ----- Money supply (FRED) -----
    ("M2", "M2SL"),
    ("M2 money stock", "M2SL"),
    ("M2 velocity", "M2V"),
    ("monetary base", "BOGMBASE"),
    ("fed total assets", "WALCL"),
    ("TGA", "WDTGAL"),
    ("treasury general account", "WDTGAL"),
    ("reverse repo", "RRPONTSYD"),
    ("RRP", "RRPONTSYD"),
    ("fed funds", "FEDFUNDS"),
    ("federal funds rate", "FEDFUNDS"),
    ("fed funds effective daily", "DFF"),
    ("CPI", "CPIAUCSL"),
    ("core CPI", "CPILFESL"),
    ("CPI headline", "CPIAUCSL"),
    ("consumer price index", "CPIAUCSL"),
    ("inflation", "CPIAUCSL"),
    ("10 year breakeven inflation", "T10YIE"),
    ("10y breakeven", "T10YIE"),
    ("inflation expectations 10y", "T10YIE"),
    ("breakeven inflation rate", "T10YIE"),
    ("Michigan inflation expectation", "MICH"),
    ("Michigan consumer expectations", "MICH"),
    ("consumer inflation expectations", "MICH"),
    ("inflation expectations 1y", "MICH"),
    ("Cleveland Fed 5 year inflation", "EXPINF5YR"),
    ("inflation expectations 5y", "EXPINF5YR"),
    ("5 year expected inflation", "EXPINF5YR"),
    ("GDP", "GDPC1"),
    # ----- Yield curve (FRED) -----
    ("10 year yield", "DGS10"),
    ("10y yield", "DGS10"),
    ("10y treasury", "DGS10"),
    ("2 year yield", "DGS2"),
    ("2y yield", "DGS2"),
    ("5 year yield", "DGS5"),
    ("5y yield", "DGS5"),
    ("30 year yield", "DGS30"),
    ("30y yield", "DGS30"),
    ("3 month yield", "DGS3MO"),
    ("3m yield", "DGS3MO"),
    ("6 month yield", "DGS6MO"),
    ("6m yield", "DGS6MO"),
    ("1 year yield", "DGS1"),
    ("1y yield", "DGS1"),
    ("10y-2y spread", "T10Y2Y"),
    ("yield curve spread 10y2y", "T10Y2Y"),
    ("10y-3m spread", "T10Y3M"),
    ("SOFR", "SOFR"),
    # ----- Wealth effect / household (FRED) -----
    ("household net worth", "TNWBSHNO"),
    ("net worth", "TNWBSHNO"),
    ("household equities", "BOGZ1FL193064005Q"),
    ("household real estate", "BOGZ1FL155035013Q"),
    ("household total assets", "TABSHNO"),
    ("household total liabilities", "TLBSHNO"),
    ("household pensions", "HNOPFAQ027S"),
    ("consumer credit", "HCCSDODNS"),
    ("mortgages", "HHMSDODNS"),
    ("household checkable deposits", "BOGZ1FL193020005Q"),
    ("household time savings deposits", "BOGZ1FL193030205Q"),
    ("10 year constant maturity", "GS10"),
    ("high yield index", "BAMLHYH0A0HYM2TRIV"),
    # ----- Market data (yfinance → macro_series_values as ticker_CLOSE) -----
    ("SPY", "SPY_CLOSE"),
    ("S&P 500", "SPY_CLOSE"),
    ("SPY price", "SPY_CLOSE"),
    ("TLT", "TLT_CLOSE"),
    ("TLT price", "TLT_CLOSE"),
    ("20 year treasury ETF", "TLT_CLOSE"),
    ("VIX", "^VIX_CLOSE"),
    ("VIX index", "^VIX_CLOSE"),
    ("volatility index", "^VIX_CLOSE"),
    ("MOVE", "^MOVE_CLOSE"),
    ("MOVE index", "^MOVE_CLOSE"),
    ("bond volatility", "^MOVE_CLOSE"),
    ("IEF", "IEF_CLOSE"),
    ("7-10 year treasury ETF", "IEF_CLOSE"),
    ("SHY", "SHY_CLOSE"),
    ("1-3 year treasury ETF", "SHY_CLOSE"),
    ("copper", "HG=F_CLOSE"),
    ("copper futures", "HG=F_CLOSE"),
    ("crude oil", "CL=F_CLOSE"),
    ("WTI", "CL=F_CLOSE"),
    ("oil", "CL=F_CLOSE"),
    ("gold", "GC=F_CLOSE"),
    ("gold futures", "GC=F_CLOSE"),
    ("Bitcoin", "BTC-USD_CLOSE"),
    ("BTC", "BTC-USD_CLOSE"),
    ("consumer discretionary", "XLY_CLOSE"),
    ("XLY", "XLY_CLOSE"),
    ("consumer staples", "XLP_CLOSE"),
    ("XLP", "XLP_CLOSE"),
    ("technology sector", "XLK_CLOSE"),
    ("XLK", "XLK_CLOSE"),
    ("financials", "XLF_CLOSE"),
    ("XLF", "XLF_CLOSE"),
    ("utilities", "XLU_CLOSE"),
    ("XLU", "XLU_CLOSE"),
    ("industrials", "XLI_CLOSE"),
    ("XLI", "XLI_CLOSE"),
    ("metals and mining", "XME_CLOSE"),
    ("XME", "XME_CLOSE"),
    ("equal weight S&P 500", "RSP_CLOSE"),
    ("RSP", "RSP_CLOSE"),
    # ----- Shiller (macro_series_values) -----
    ("Shiller CAPE", "SHILLER_CAPE"),
    ("CAPE", "SHILLER_CAPE"),
    ("Shiller P/E", "SHILLER_PE"),
    ("S&P 500 price Shiller", "SHILLER_SP500_PRICE"),
    ("S&P 500 earnings", "SHILLER_SP500_EARNINGS"),
    ("earnings yield", "SHILLER_EARNINGS_YIELD"),
]

# Scale/units for each series_id so the agent can avoid mixing incompatible scales on one chart.
# percent: 0–20 typically (yields, rates); billions: 1e3–1e6; index: 0–100 (VIX, etc.); price: tens–thousands.
SERIES_SCALE: Dict[str, str] = {
    # percent (yields, rates) — same axis OK
    "DGS2": "percent",
    "DGS5": "percent",
    "DGS10": "percent",
    "DGS30": "percent",
    "DGS3MO": "percent",
    "DGS6MO": "percent",
    "DGS1": "percent",
    "T10Y2Y": "percent",
    "T10Y3M": "percent",
    "DFF": "percent",
    "FEDFUNDS": "percent",
    "SOFR": "percent",
    "GS10": "percent",
    # ratio / small (velocity, CAPE, etc.)
    "M2V": "ratio",
    "SHILLER_CAPE": "ratio",
    "SHILLER_PE": "ratio",
    "SHILLER_EARNINGS_YIELD": "ratio",
    # index (VIX, MOVE)
    "^VIX_CLOSE": "index",
    "^MOVE_CLOSE": "index",
    # billions / large (money stock, household balance sheet)
    "M2SL": "billions",
    "BOGMBASE": "billions",
    "WALCL": "billions",
    "WDTGAL": "billions",
    "RRPONTSYD": "billions",
    "TNWBSHNO": "billions",
    "TABSHNO": "billions",
    "TLBSHNO": "billions",
    "GDPC1": "billions",
    "HCCSDODNS": "billions",
    "HHMSDODNS": "billions",
    "CPIAUCSL": "index",  # 250–350 range
    "CPILFESL": "index",
    "T10YIE": "percent",
    "MICH": "percent",
    "EXPINF5YR": "percent",
    # price (ETFs, futures, crypto) — same axis OK when similar
    "SPY_CLOSE": "price",
    "TLT_CLOSE": "price",
    "IEF_CLOSE": "price",
    "SHY_CLOSE": "price",
    "HG=F_CLOSE": "price",
    "CL=F_CLOSE": "price",
    "GC=F_CLOSE": "price",
    "BTC-USD_CLOSE": "price",
    "XLY_CLOSE": "price",
    "XLP_CLOSE": "price",
    "XLK_CLOSE": "price",
    "XLF_CLOSE": "price",
    "XLU_CLOSE": "price",
    "XLI_CLOSE": "price",
    "XME_CLOSE": "price",
    "RSP_CLOSE": "price",
    "SHILLER_SP500_PRICE": "price",
    "SHILLER_SP500_EARNINGS": "price",
    "BOGZ1FL193064005Q": "billions",
    "BOGZ1FL155035013Q": "billions",
    "HNOPFAQ027S": "billions",
    "BOGZ1FL193020005Q": "billions",
    "BOGZ1FL193030205Q": "billions",
    "BAMLHYH0A0HYM2TRIV": "index",
}


def get_allowed_series_ids() -> frozenset[str]:
    """Return the set of series IDs that are valid for chart requests (dynamic-chart/data allowlist)."""
    return frozenset(SERIES_SCALE.keys())


def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def resolve_series_from_message(message: str) -> List[Tuple[str, str]]:
    """
    Resolve a user message to a list of (display_name, series_id) for charting.

    Looks for plot/show/chart intent and keyword matches against the catalog.
    Returns up to 5 series to avoid overload; first match per series_id.
    """
    normalized = _normalize(message)
    plot_pattern = re.compile(
        r"(?:plot|show|chart|graph|display|draw)\s+(.+?)(?:\s+and\s+(.+))?$",
        re.IGNORECASE,
    )
    out: List[Tuple[str, str]] = []
    seen_ids: set = set()

    targets: List[str] = []
    m = plot_pattern.search(normalized)
    if m:
        targets.append(m.group(1).strip())
        if m.group(2):
            targets.append(m.group(2).strip())
    else:
        targets = [normalized]

    for t in targets:
        t_norm = _normalize(t)
        for display_name, series_id in SERIES_CATALOG:
            if series_id in seen_ids:
                continue
            name_norm = _normalize(display_name)
            if t_norm in name_norm or name_norm in t_norm or t_norm in name_norm.split():
                out.append((display_name, series_id))
                seen_ids.add(series_id)
                break
            if t_norm == series_id.lower():
                out.append((display_name, series_id))
                seen_ids.add(series_id)
                break
            # Match series_id without _CLOSE for convenience (e.g. "SPY" -> SPY_CLOSE)
            if series_id.endswith("_CLOSE") and t_norm == series_id.replace("_close", "").lower():
                out.append((display_name, series_id))
                seen_ids.add(series_id)
                break
        if len(out) >= 5:
            break

    return out
