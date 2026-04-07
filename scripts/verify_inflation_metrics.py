#!/usr/bin/env python3
"""Verify Inflation & Expectations metrics against FRED and local database."""

import os
import sys
from pathlib import Path
import numpy as np

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def main():
    from macro_mechanics.config import Config
    from macro_mechanics.economic_plumbing.data_provider import EconomicPlumbingDataProvider
    from macro_mechanics.economic_plumbing.analyzer import EconomicPlumbingAnalyzer

    config = Config()
    db_settings = config.database
    provider = EconomicPlumbingDataProvider(db_settings)
    analyzer = EconomicPlumbingAnalyzer(db_settings)

    print("=" * 60)
    print("INFLATION & EXPECTATIONS METRICS VERIFICATION")
    print("=" * 60)

    # 1. Get raw inflation data
    df_inf = provider.get_inflation_data()
    if df_inf.empty:
        print("\n[ERROR] No inflation data in database. Run data refresh.")
        return

    # Latest row
    latest = df_inf.iloc[-1]
    print(f"\nLatest inflation data timestamp: {latest['timestamp']}")

    # 2. Get labor data for V/U ratio
    df_lab = provider.get_labor_tightness_data()
    if df_lab.empty:
        print("[WARNING] No labor data for V/U ratio")
        v_u = None
    else:
        v_u = float(df_lab.iloc[-1]["vacancy_unemployment_ratio"])
        print(f"Latest labor data timestamp: {df_lab.iloc[-1]['timestamp']}")

    # 3. Run full analysis
    analysis = analyzer.analyze()

    print("\n" + "-" * 40)
    print("FROM APP ANALYSIS (API response):")
    print("-" * 40)
    if analysis.inflation:
        inf = analysis.inflation
        print(f"  CPI YoY:       {inf.cpi_headline_yoy_pct:.1f}%" if inf.cpi_headline_yoy_pct is not None else "  CPI YoY:       --")
        print(f"  Core YoY:      {inf.cpi_core_yoy_pct:.1f}%" if inf.cpi_core_yoy_pct is not None else "  Core YoY:      --")
        print(f"  10Y Breakeven: {inf.inflation_expectations_10y:.2f}%" if inf.inflation_expectations_10y is not None else "  10Y Breakeven: --")
    if analysis.labor_tightness:
        lt = analysis.labor_tightness
        print(f"  V/U Ratio:     {lt.vacancy_unemployment_ratio:.2f}")

    print("\n" + "-" * 40)
    print("FROM RAW DATA (latest row in inflation df):")
    print("-" * 40)
    cpi_yoy = latest.get("cpi_headline_yoy_pct")
    core_yoy = latest.get("cpi_core_yoy_pct")
    breakeven = latest.get("inflation_expectations_10y")
    print(f"  CPI YoY:       {float(cpi_yoy):.1f}%" if cpi_yoy is not None and not np.isnan(cpi_yoy) else "  CPI YoY:       --")
    print(f"  Core YoY:      {float(core_yoy):.1f}%" if core_yoy is not None and not np.isnan(core_yoy) else "  Core YoY:      --")
    print(f"  10Y Breakeven: {float(breakeven):.2f}%" if breakeven is not None and not np.isnan(breakeven) else "  10Y Breakeven: --")
    print(f"  V/U Ratio:     {v_u:.2f}" if v_u is not None else "  V/U Ratio:     --")

    # 4. Manual CPI YoY calculation from last 2 years of data
    print("\n" + "-" * 40)
    print("MANUAL VERIFICATION (last 14 months of CPI):")
    print("-" * 40)
    tail = df_inf.tail(14)[["timestamp", "cpi_headline_yoy_pct", "cpi_core_yoy_pct", "inflation_expectations_10y"]]
    for _, row in tail.iterrows():
        ts = row["timestamp"].strftime("%Y-%m") if hasattr(row["timestamp"], "strftime") else row["timestamp"]
        c = row["cpi_headline_yoy_pct"]
        co = row["cpi_core_yoy_pct"]
        b = row["inflation_expectations_10y"]
        c_str = f"{float(c):.1f}%" if c is not None and not np.isnan(c) else "NaN"
        co_str = f"{float(co):.1f}%" if co is not None and not np.isnan(co) else "NaN"
        b_str = f"{float(b):.2f}%" if b is not None and not np.isnan(b) else "NaN"
        print(f"  {ts}: CPI YoY={c_str} | Core YoY={co_str} | 10Y Breakeven={b_str}")

    print("\n" + "=" * 60)
    print("REFERENCE: FRED official values (as of fetched data)")
    print("  CPI Headline (CPIAUCSL): Dec 2025=326.030, Dec 2024=317.603 -> YoY ~2.65%")
    print("  Core CPI (CPILFESL): Dec 2025=331.860, Dec 2024=323.296 -> YoY ~2.65%")
    print("  10Y Breakeven (T10YIE): ~2.2-2.3% range (daily, varies)")
    print("  V/U = JTSJOL/UNEMPLOY (Job Openings / Unemployed)")
    print("")
    print("JANUARY DATA: CPI for month M is released mid-month of M+1.")
    print("  Jan 2026 CPI -> released ~Feb 11, 2026. Run data refresh after release.")
    print("=" * 60)

if __name__ == "__main__":
    main()
