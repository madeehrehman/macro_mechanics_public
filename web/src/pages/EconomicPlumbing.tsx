import React, { useState, useMemo, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  AreaChart,
  Area,
  LineChart,
  Line,
  ComposedChart,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  ReferenceArea,
} from 'recharts'

// Educational content for each module - Enhanced with complete information
const EDUCATION_CONTENT = {
  solvency: {
    title: "Solvency",
    emoji: "",
    description: `Solvency measures the economy's "shock absorbers" - how well households can survive financial black swans like the 2008 crisis, 2020 pandemic, or 2022 rate hikes.`,
    keyMetric: {
      name: "Household Equity Ratio",
      formula: "Total Household Net Worth ÷ Total Household Debt",
      interpretation: [
        "≥ 9x = Fortress (exceptional shock absorption)",
        "7-9x = Healthy (comfortable buffer)",
        "5-7x = Caution (thinning cushion)",
        "< 5x = Danger Zone (2008 crisis was ~5x)",
      ],
    },
    dataSources: [
      { id: "TNWBSHNO", name: "Household Net Worth", source: "Federal Reserve Z.1 Flow of Funds", frequency: "Quarterly" },
      { id: "TLBSHNO", name: "Household Total Liabilities", source: "Federal Reserve Z.1 Flow of Funds", frequency: "Quarterly" },
    ],
    chartElements: [
      { element: "Green Area", description: "Household Equity Ratio over time" },
      { element: "Green Zone (≥9x)", description: "Fortress - exceptional shock absorption" },
      { element: "Light Green Zone (7-9x)", description: "Healthy - comfortable buffer" },
      { element: "Yellow Zone (5-7x)", description: "Caution - thinning cushion" },
      { element: "Red Zone (<5x)", description: "Danger Zone - 2008 crisis levels" },
    ],
    historicalContext: [
      { period: "2008 Crisis", value: "~5x", note: "Housing bubble collapse, mass defaults" },
      { period: "2020 COVID", value: "~7x", note: "Stimulus checks boosted savings" },
      { period: "2024-2025", value: "~9.2x", note: "All-time high, explains rate hike resilience" },
    ],
    whyItMatters: "High household equity means consumers can weather job losses, market crashes, and rate hikes without mass defaults. This is why the aggressive 2022-2023 Fed rate hikes didn't trigger a recession - households had unprecedented financial cushion.",
    keyInsight: "The economy is currently at 'fortress' levels of solvency, meaning it can absorb significant shocks that would have caused recessions in previous cycles.",
  },
  productivity: {
    title: "Productivity",
    emoji: "",
    description: `Productivity measures the economy's "engine power" - the human capital driving growth and whether the economy is running hot or cold relative to its potential.`,
    keyMetric: {
      name: "Prime-Age Labor Force Participation Rate",
      formula: "(Workers 25-54 in Labor Force) ÷ (Population 25-54) × 100",
      interpretation: [
        "≥ 83.5% = High Torque (strongest since early 2000s)",
        "82-83.5% = Strong (healthy engagement)",
        "80-82% = Sluggish (workers leaving workforce)",
        "< 80% = Stalling (structural problems)",
      ],
    },
    secondaryMetric: {
      name: "Output Gap",
      formula: "(Real GDP - Potential GDP) ÷ Potential GDP × 100",
      interpretation: [
        "> +2% = Running Hot (inflationary pressure)",
        "+0.5% to +2% = Warm (healthy above-potential growth)",
        "-0.5% to +0.5% = Goldilocks (optimal balance)",
        "-2% to -0.5% = Cool (economic slack)",
        "< -2% = Cold (recession territory)",
      ],
    },
    dataSources: [
      { id: "LNS11300060", name: "Prime-Age LFPR (25-54)", source: "Bureau of Labor Statistics", frequency: "Monthly" },
      { id: "GDPC1", name: "Real GDP", source: "Bureau of Economic Analysis", frequency: "Quarterly" },
      { id: "GDPPOT", name: "Potential GDP", source: "Congressional Budget Office", frequency: "Quarterly" },
    ],
    chartElements: [
      { element: "Amber Line (Left Axis)", description: "Prime-Age LFPR %" },
      { element: "Blue Area (Right Axis)", description: "Output Gap % (Real GDP vs Potential GDP)" },
      { element: "Gray Dashed Line (0%)", description: "Output gap = 0% (Real GDP equals Potential GDP at this point)" },
    ],
    historicalContext: [
      { period: "Pre-COVID Peak", value: "83.1%", note: "February 2020" },
      { period: "COVID Trough", value: "79.8%", note: "April 2020 - massive job losses" },
      { period: "Current", value: "~83.5%", note: "Highest since early 2000s" },
    ],
    whyItMatters: "Prime-age LFPR strips out retirement effects and student demographics, giving a pure read on workforce engagement. The current level matches early-2000s peaks, meaning the economic 'engine' has maximum available horsepower.",
    keyInsight: "A positive output gap with high LFPR means the economy is running above potential with strong labor engagement - typically inflationary but also resilient.",
  },
  assetIntegrity: {
    title: "Asset Integrity",
    emoji: "",
    description: `Asset Integrity separates "paper wealth" from "physical value" - measuring how much of equity market value represents speculative premium vs. actual replacement cost of corporate assets.`,
    keyMetric: {
      name: "Tobin's Q Ratio",
      formula: "Market Value of Corporate Equities ÷ Replacement Cost of Assets",
      interpretation: [
        "< 1.0 = Undervalued (buy signal - market below replacement cost)",
        "1.0-1.2 = Fair Value (market ≈ physical asset value)",
        "1.2-1.5 = Elevated (speculation premium building)",
        "> 1.5 = Bubble Zone (significant speculative excess)",
        "> 2.0 = Extreme (dot-com levels)",
      ],
      academicReferences: [
        "Tobin, J. (1969). 'A General Equilibrium Approach To Monetary Theory'. Journal of Money, Credit and Banking.",
        "Smithers, A. & Wright, S. (2000). 'Valuing Wall Street'. McGraw-Hill.",
        "Federal Reserve Z.1 Flow of Funds Accounts - Historical data (1952-2024)",
      ],
    },
    dataSources: [
      { id: "NCBCEL", name: "Corporate Equities Market Value", source: "Federal Reserve Z.1", frequency: "Quarterly" },
      { id: "TNWMVBSNNCB", name: "Nonfinancial Corporate Net Worth", source: "Federal Reserve Z.1", frequency: "Quarterly" },
    ],
    chartElements: [
      { element: "Purple Area", description: "Tobin's Q ratio over time" },
      { element: "Green Zone (< 1.0)", description: "Undervalued - market below replacement cost" },
      { element: "Light Green Zone (1.0-1.2)", description: "Fair Value - market ≈ physical asset value" },
      { element: "Orange Zone (1.2-1.5)", description: "Elevated - speculation premium building" },
      { element: "Red Zone (> 1.5)", description: "Bubble Zone - significant speculative excess" },
      { element: "Green Dashed Line (1.0)", description: "'Fair Value' threshold" },
      { element: "Orange Dashed Line (1.5)", description: "'Bubble Zone' threshold" },
    ],
    historicalContext: [
      { period: "Long-term Average", value: "~0.85", note: "Historical average (1952-2024, calculated from FRED data)" },
      { period: "Dot-com Peak", value: "~1.8", note: "2000 bubble peak (+112% vs avg)" },
      { period: "2008 Trough", value: "~0.5", note: "Generational buying opportunity (-41% vs avg)" },
      { period: "Current", value: "~1.9", note: "Near dot-com levels (+124% vs avg)" },
    ],
    whyItMatters: "Tobin's Q tells you how much of market value is 'real' vs 'hope'. At Q=1.9, investors pay $1.90 for every $1 of physical assets - the extra $0.90 is speculation on future growth, AI, etc.",
    keyInsight: "High Q doesn't predict crashes (it stayed elevated for years in the 90s), but it does mean returns depend heavily on growth expectations being met.",
  },
  liquidity: {
    title: "Liquidity",
    emoji: "",
    description: `Liquidity tracks money flow through the financial system. Net Liquidity (Fed Balance Sheet minus drains) determines how much cash is available for markets. Live stress indicators show real-time market conditions.`,
    keyMetric: {
      name: "Net Liquidity",
      formula: "Fed Balance Sheet − TGA − Reverse Repo",
      interpretation: [
        "> $6T = Flood (QE conditions, risk-on)",
        "$5-6T = Ample (healthy for risk assets)",
        "$4-5T = Adequate (neutral)",
        "$3.5-4T = Tightening (watch for stress)",
        "< $3.5T = Tight (liquidity crisis risk)",
      ],
      note: "Note: These are approximate thresholds. The system uses the Unified Liquidity Regime Index (ULRI) which uses percentile ranks relative to historical context for more accurate assessment.",
    },
    secondaryMetric: {
      name: "M2 Year-over-Year Growth",
      formula: "(Current M2 − M2 one year ago) ÷ M2 one year ago × 100",
      interpretation: [
        "> 10% = Flood (money printing, inflation risk)",
        "5-10% = Expanding (healthy growth)",
        "2-5% = Steady (normal)",
        "0-2% = Tight (watch for deflation)",
        "< 0% = Contracting (rare, deflationary)",
      ],
    },
    tertiaryMetric: {
      name: "MOVE Index (Bond Volatility)",
      formula: "ICE BofA MOVE Index (Treasury option implied volatility)",
      interpretation: [
        "< 80 = Calm (excellent bond liquidity)",
        "80-100 = Normal (healthy conditions)",
        "100-120 = Elevated (stress building)",
        "> 120 = Stressed (crisis conditions - SVB was 180+)",
      ],
    },
    unifiedMetric: {
      name: "Unified Liquidity Regime Index",
      formula: "(Score_NetLiq × 0.6) + (Score_M2 × 0.4) where scores are percentile ranks",
      interpretation: [
        "80-100 = Flood (QE conditions - maximum liquidity, risk-on)",
        "60-80 = Ample (healthy liquidity for risk assets)",
        "40-60 = Adequate (neutral liquidity conditions)",
        "20-40 = Tightening (watch for stress signals)",
        "0-20 = Crisis (liquidity stress - risk of crisis)",
      ],
      explanation: "ULRI uses percentile ranks instead of fixed thresholds. Score_NetLiq = percentile rank of current Net Liquidity over 3-year lookback. Score_M2 = percentile rank of current M2 YoY% over 10-year lookback (captures cycles). This makes the index adaptive to changing market conditions and relative to historical context. Net Liquidity weighted 60% (what hedge funds watch), M2 growth 40% (provides context).",
    },
    dataSources: [
      { id: "WALCL", name: "Fed Balance Sheet (Total Assets)", source: "Federal Reserve", frequency: "Weekly" },
      { id: "WDTGAL", name: "Treasury General Account", source: "US Treasury", frequency: "Daily" },
      { id: "RRPONTSYD", name: "Reverse Repo (ON RRP)", source: "NY Federal Reserve", frequency: "Daily" },
      { id: "M2SL", name: "M2 Money Stock", source: "Federal Reserve", frequency: "Monthly" },
      { id: "^MOVE", name: "MOVE Index", source: "Yahoo Finance (ICE BofA)", frequency: "Live (15-min delay)" },
      { id: "^VIX", name: "VIX Index", source: "Yahoo Finance (CBOE)", frequency: "Live (15-min delay)" },
      { id: "TLT/IEF/SHY", name: "Treasury ETF Volumes", source: "Yahoo Finance", frequency: "Live" },
    ],
    chartElements: [
      { element: "Blue Area (Left Axis)", description: "Net Liquidity in trillions (Fed BS - TGA - RRP)" },
      { element: "Green Line (Right Axis)", description: "M2 YoY growth % (money supply rate of change)" },
      { element: "Unified Liquidity Regime", description: "Combined indicator (0-100) merging Net Liquidity (60% weight) and M2 YoY (40% weight) into single metric" },
      { element: "Regime Zones", description: "Flood (80-100): QE conditions | Ample (60-80): Healthy | Adequate (40-60): Neutral | Tightening (20-40): Watch stress | Crisis (0-20): Liquidity stress" },
    ],
    kpiExplanation: [
      { kpi: "Net Liq", description: "Current net liquidity (Fed BS - TGA - RRP)" },
      { kpi: "M2 YoY", description: "Money supply growth rate (🟢 expanding, 🔴 contracting)" },
      { kpi: "MOVE", description: "Bond volatility (live) - spikes = Treasury stress" },
      { kpi: "VIX", description: "Equity volatility (live) - fear gauge" },
      { kpi: "Health", description: "Composite liquidity score (0-100)" },
    ],
    historicalContext: [
      { period: "Pre-COVID", value: "$3.5T", note: "Normal pre-QE levels" },
      { period: "COVID QE Peak", value: "$6.5T", note: "Massive Fed intervention" },
      { period: "QT Trough", value: "$5.5T", note: "Balance sheet runoff" },
      { period: "SVB Crisis", value: "MOVE 180+", note: "March 2023 bank stress" },
    ],
    whyItMatters: "Net Liquidity is what hedge funds actually watch - it's the 'money in the pipes' available for markets. When liquidity drains (QT, TGA refill), risk assets struggle. MOVE spikes signal Treasury market stress before it spreads.",
    keyInsight: "The Unified Liquidity Regime Index uses percentile ranks (not fixed thresholds) to adapt to changing market conditions. Score_NetLiq = percentile rank over 3-year lookback, Score_M2 = percentile rank over 10-year lookback. This makes the index relative to historical context - a $5T Net Liquidity might be 'Ample' in 2024 but 'Flood' in 2019. Net Liquidity weighted 60% (what hedge funds watch), M2 growth 40% (provides context).",
  },
  inflation: {
    title: "Inflation & Expectations",
    emoji: "📈",
    description: `Inflation and inflation expectations form the Modern Phillips Curve framework. CPI tracks realized price changes; expectations (10Y breakeven, Michigan survey, Cleveland Fed 5Y) drive wage and pricing decisions.`,
    keyMetric: {
      name: "CPI Year-over-Year",
      formula: "(CPI this month − CPI 12 months ago) ÷ CPI 12 months ago × 100",
      interpretation: [
        "> 4% = Hot (Fed likely to hike or hold)",
        "2–4% = Target zone (Fed's 2% goal)",
        "1–2% = Cool (room to ease)",
        "< 1% = Deflation risk",
      ],
    },
    secondaryMetric: {
      name: "10-Year Breakeven Inflation (T10YIE)",
      formula: "Market-implied 10-year inflation expectation from TIPS vs nominal Treasuries",
      interpretation: [
        "> 3% = Elevated expectations",
        "2–3% = Normal range",
        "1.5–2% = Anchored to Fed target",
        "< 1.5% = Disinflation concerns",
      ],
    },
    tertiaryMetric: {
      name: "V/U Ratio (Labor Tightness)",
      formula: "Job Openings ÷ Unemployed",
      interpretation: [
        "> 1.5 = Very tight labor market (wage pressure)",
        "1.0–1.5 = Tight (moderate pressure)",
        "0.7–1.0 = Balanced",
        "< 0.7 = Slack (wage moderation)",
      ],
    },
    dataSources: [
      { id: "CPIAUCSL", name: "CPI All Urban Consumers", source: "BLS", frequency: "Monthly" },
      { id: "CPILFESL", name: "CPI Core (Less Food & Energy)", source: "BLS", frequency: "Monthly" },
      { id: "T10YIE", name: "10-Year Breakeven Inflation", source: "Federal Reserve", frequency: "Daily" },
      { id: "MICH", name: "Michigan 1Y Inflation Expectation", source: "U. Michigan", frequency: "Monthly" },
      { id: "EXPINF5YR", name: "Cleveland Fed 5Y Expected Inflation", source: "Cleveland Fed", frequency: "Monthly" },
      { id: "JTSJOL", name: "Job Openings (JOLTS)", source: "BLS", frequency: "Monthly" },
      { id: "UNEMPLOY", name: "Unemployed Persons", source: "BLS", frequency: "Monthly" },
    ],
    chartElements: [
      { element: "CPI YoY (Line)", description: "Headline inflation year-over-year %" },
      { element: "Core CPI YoY (Line)", description: "Core inflation (ex food/energy) YoY %" },
      { element: "10Y Breakeven (Line)", description: "Market-implied 10-year inflation expectation" },
    ],
    historicalContext: [
      { period: "2022 Peak", value: "CPI ~9%", note: "Post-COVID supply shock" },
      { period: "Fed Target", value: "2%", note: "Long-run inflation goal" },
      { period: "Current", value: "~3%", note: "Gradual disinflation toward target" },
    ],
    whyItMatters: "Inflation expectations anchor wage and price setting. When T10YIE rises, firms and workers bake higher inflation into contracts. The Phillips Curve links labor tightness (V/U) to wage growth and thus inflation.",
    keyInsight: "The Modern Phillips Curve is flatter than historically—labor tightness (V/U) and output gaps drive less inflation than before. That's why strong 2024–2025 labor markets didn't reignite inflation as quickly as old models predicted.",
  },
  labor: {
    title: "Labor Market",
    emoji: "👷",
    description: `The labor market panel tracks job openings, unemployment, the V/U (vacancy-unemployment) ratio, unemployment rate, and prime-age labor force participation. Together these form the labor-side inputs to the Modern Phillips Curve.`,
    keyMetric: {
      name: "V/U Ratio (Vacancy-Unemployment)",
      formula: "Job Openings ÷ Unemployed",
      interpretation: [
        "> 1.5 = Very tight (strong wage pressure)",
        "1.0–1.5 = Tight (moderate pressure)",
        "0.7–1.0 = Balanced",
        "< 0.7 = Slack (wage moderation)",
      ],
    },
    secondaryMetric: {
      name: "Prime-Age LFPR (25–54)",
      formula: "(Workers 25–54 in Labor Force) ÷ (Population 25–54) × 100",
      interpretation: [
        "≥ 83.5% = High engagement",
        "82–83.5% = Strong",
        "80–82% = Sluggish",
        "< 80% = Structural weakness",
      ],
    },
    dataSources: [
      { id: "JTSJOL", name: "Job Openings (JOLTS)", source: "BLS", frequency: "Monthly" },
      { id: "UNEMPLOY", name: "Unemployed Persons", source: "BLS", frequency: "Monthly" },
      { id: "UNRATE", name: "Unemployment Rate (U3)", source: "BLS", frequency: "Monthly" },
      { id: "LNS11300060", name: "Prime-Age LFPR (25–54)", source: "BLS", frequency: "Monthly" },
    ],
    chartElements: [
      { element: "V/U Ratio (Line)", description: "Job Openings ÷ Unemployed — labor market tightness" },
      { element: "U3 Rate (Line)", description: "Unemployment rate % (prime-age LFPR is in the Productivity chart)" },
    ],
    historicalContext: [
      { period: "COVID Low", value: "V/U ~0.2", note: "Mass layoffs, few openings" },
      { period: "2022 Peak", value: "V/U ~2.0", note: "Record job openings vs unemployed" },
      { period: "Balanced", value: "V/U ~1.0", note: "Roughly 1 opening per unemployed" },
    ],
    whyItMatters: "V/U and LFPR drive wage growth and thus inflation via the Phillips Curve. Tight labor (high V/U) pushes wages up; slack (low V/U) restrains them.",
    keyInsight: "The labor market chart complements the Inflation & Expectations panel — together they show both sides of the Modern Phillips Curve: realized inflation and expectations on one side, labor tightness and participation on the other.",
  },
}

// Help Side Panel Component (20% width, collapsible)
interface HelpPanelProps {
  isOpen: boolean
  module: keyof typeof EDUCATION_CONTENT | null
  onSelectModule: (module: keyof typeof EDUCATION_CONTENT) => void
  onClose: () => void
}

function HelpPanel({ isOpen, module, onSelectModule, onClose }: HelpPanelProps) {
  const content = module ? EDUCATION_CONTENT[module] : null as typeof EDUCATION_CONTENT[keyof typeof EDUCATION_CONTENT] | null

  return (
    <div className={`h-full bg-slate-900 border-l border-slate-700 flex flex-col transition-all duration-300 ${isOpen ? 'w-[20%] min-w-[320px]' : 'w-0 min-w-0 overflow-hidden'}`}>
      {isOpen && (
        <>
          {/* Panel Header */}
          <div className="flex-shrink-0 border-b border-slate-700 p-3 flex items-center justify-between bg-slate-800/50">
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold text-cyan-400">Help & Reference</h2>
            </div>
            <button 
              onClick={onClose}
              className="text-slate-400 hover:text-white transition-colors p-1 hover:bg-slate-700 rounded"
              title="Close help panel"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 5l7 7-7 7M5 5l7 7-7 7" />
              </svg>
            </button>
          </div>

          {/* Module Selector Tabs */}
          <div className="flex-shrink-0 border-b border-slate-700 p-2 flex gap-1 bg-slate-800/30 flex-wrap">
            {(['solvency', 'productivity', 'assetIntegrity', 'liquidity', 'inflation', 'labor'] as const).map((mod) => (
              <button
                key={mod}
                onClick={() => onSelectModule(mod)}
                className={`flex-1 px-2 py-1.5 rounded text-base font-medium transition-colors ${
                  module === mod 
                    ? 'bg-cyan-600 text-white' 
                    : 'bg-slate-700/50 text-slate-400 hover:bg-slate-700 hover:text-white'
                }`}
              >
                {EDUCATION_CONTENT[mod].title}
              </button>
            ))}
          </div>

          {/* Content Area */}
          <div className="flex-1 overflow-y-auto p-3 space-y-4">
            {content ? (
              <>
                {/* Title */}
                <div className="flex items-center gap-2">
                  <h3 className="text-2xl font-bold text-white">{content.title}</h3>
                </div>

                {/* Description */}
                <p className="text-base text-slate-300 leading-relaxed">{content.description}</p>

                {/* Key Metric */}
                <div className="bg-slate-800/50 rounded-lg p-3 border border-slate-700/50">
                  <h4 className="text-sm font-semibold text-emerald-400 uppercase tracking-wider mb-1.5">
                    Key Metric: {content.keyMetric.name}
                  </h4>
                  <div className="bg-slate-900/50 rounded p-2 mb-2 font-mono text-sm text-cyan-300">
                    {content.keyMetric.formula}
                  </div>
                  {'note' in content.keyMetric && content.keyMetric.note ? (
                    <div className="bg-blue-900/20 border border-blue-500/30 rounded p-2 mb-2 text-xs text-blue-300 italic">
                      {String((content.keyMetric as any).note)}
                    </div>
                  ) : null}
                  <div className="space-y-0.5">
                    {content.keyMetric.interpretation.map((item, i) => (
                      <div key={i} className="text-sm text-slate-400 flex items-start gap-1.5">
                        <span className="text-slate-600">•</span>
                        <span>{item}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Secondary Metric */}
                {'secondaryMetric' in content && content.secondaryMetric && (
                  <div className="bg-slate-800/50 rounded-lg p-3 border border-slate-700/50">
                    <h4 className="text-sm font-semibold text-amber-400 uppercase tracking-wider mb-1.5">
                      {(content.secondaryMetric as any).name}
                    </h4>
                    <div className="bg-slate-900/50 rounded p-2 mb-2 font-mono text-sm text-cyan-300">
                      {(content.secondaryMetric as any).formula}
                    </div>
                    <div className="space-y-0.5">
                      {((content.secondaryMetric as any).interpretation as string[]).map((item: string, i: number) => (
                        <div key={i} className="text-sm text-slate-400 flex items-start gap-1.5">
                          <span className="text-slate-600">•</span>
                          <span>{item}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Tertiary Metric (Liquidity only) */}
                {'tertiaryMetric' in content && content.tertiaryMetric && (
                  <div className="bg-slate-800/50 rounded-lg p-3 border border-slate-700/50">
                    <h4 className="text-sm font-semibold text-purple-400 uppercase tracking-wider mb-1.5">
                      {(content.tertiaryMetric as any).name}
                    </h4>
                    <div className="bg-slate-900/50 rounded p-2 mb-2 font-mono text-sm text-cyan-300">
                      {(content.tertiaryMetric as any).formula}
                    </div>
                    <div className="space-y-0.5">
                      {((content.tertiaryMetric as any).interpretation as string[]).map((item: string, i: number) => (
                        <div key={i} className="text-sm text-slate-400 flex items-start gap-1.5">
                          <span className="text-slate-600">•</span>
                          <span>{item}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Unified Metric (Liquidity only) */}
                {'unifiedMetric' in content && content.unifiedMetric && (
                  <div className="bg-cyan-900/20 border border-cyan-500/30 rounded-lg p-3">
                    <h4 className="text-sm font-semibold text-cyan-400 uppercase tracking-wider mb-1.5">
                      {(content.unifiedMetric as any).name}
                    </h4>
                    <div className="bg-slate-900/50 rounded p-2 mb-2 font-mono text-sm text-cyan-300">
                      {(content.unifiedMetric as any).formula}
                    </div>
                    <p className="text-xs text-slate-300 mb-2 leading-relaxed">{(content.unifiedMetric as any).explanation}</p>
                    <div className="space-y-0.5">
                      {((content.unifiedMetric as any).interpretation as string[]).map((item: string, i: number) => (
                        <div key={i} className="text-sm text-slate-400 flex items-start gap-1.5">
                          <span className="text-slate-600">•</span>
                          <span>{item}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Chart Elements */}
                {'chartElements' in content && content.chartElements && (
                  <div className="bg-blue-900/20 border border-blue-500/30 rounded-lg p-3">
                    <h4 className="text-sm font-semibold text-blue-400 uppercase tracking-wider mb-2">
                      Chart Elements
                    </h4>
                    <div className="space-y-1">
                      {content.chartElements.map((el, i) => (
                        <div key={i} className="text-sm">
                          <span className="text-cyan-400 font-medium">{el.element}:</span>
                          <span className="text-slate-400 ml-1">{el.description}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* KPI Explanation (Liquidity only) */}
                {'kpiExplanation' in content && content.kpiExplanation && (
                  <div className="bg-purple-900/20 border border-purple-500/30 rounded-lg p-3">
                    <h4 className="text-sm font-semibold text-purple-400 uppercase tracking-wider mb-2">
                      KPI Bar Explained
                    </h4>
                    <div className="space-y-1">
                      {((content.kpiExplanation as any) as Array<{kpi: string, description: string}>).map((kpi: {kpi: string, description: string}, i: number) => (
                        <div key={i} className="text-sm">
                          <span className="text-amber-400 font-mono font-medium">{kpi.kpi}:</span>
                          <span className="text-slate-400 ml-1">{kpi.description}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Historical Context */}
                {'historicalContext' in content && content.historicalContext && (
                  <div className="bg-slate-800/50 rounded-lg p-3 border border-slate-700/50">
                    <h4 className="text-sm font-semibold text-slate-300 uppercase tracking-wider mb-2">
                      Historical Context
                    </h4>
                    <div className="space-y-1.5">
                      {content.historicalContext.map((ctx, i) => (
                        <div key={i} className="text-sm flex justify-between items-start gap-2">
                          <span className="text-slate-500">{ctx.period}</span>
                          <span className="text-cyan-400 font-mono">{ctx.value}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Data Sources */}
                <div className="bg-slate-800/50 rounded-lg p-3 border border-slate-700/50">
                  <h4 className="text-sm font-semibold text-purple-400 uppercase tracking-wider mb-2">
                    Data Sources
                  </h4>
                  <div className="space-y-1.5">
                    {content.dataSources.map((source, i) => (
                      <div key={i} className="text-sm">
                        <code className="bg-slate-900 px-1.5 py-0.5 rounded text-cyan-400 font-mono text-xs">
                          {source.id}
                        </code>
                        <span className="text-slate-400 ml-1.5">{source.name}</span>
                        {'frequency' in source && (
                          <span className="text-slate-600 ml-1">({source.frequency})</span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Key Insight */}
                {'keyInsight' in content && (
                  <div className="bg-emerald-900/20 border border-emerald-500/30 rounded-lg p-3">
                    <h4 className="text-sm font-semibold text-emerald-400 uppercase tracking-wider mb-1.5">
                      Key Insight
                    </h4>
                    <p className="text-sm text-slate-300 leading-relaxed">{content.keyInsight}</p>
                  </div>
                )}

                {/* Why It Matters */}
                <div className="bg-amber-900/20 border border-amber-500/30 rounded-lg p-3">
                  <h4 className="text-sm font-semibold text-amber-400 uppercase tracking-wider mb-1.5">
                    Why It Matters
                  </h4>
                  <p className="text-sm text-slate-300 leading-relaxed">{content.whyItMatters}</p>
                </div>
              </>
            ) : (
              <div className="text-center text-slate-500 py-8">
                <p className="text-base">Select a module above</p>
                <p className="text-sm mt-1">or click ? on any quadrant</p>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}

// Info Button Component  
interface InfoButtonProps {
  onClick: () => void
}

function InfoButton({ onClick }: InfoButtonProps) {
  return (
    <button
      onClick={onClick}
      className="w-5 h-5 rounded-full bg-slate-700/50 hover:bg-slate-600 text-slate-400 hover:text-white transition-all flex items-center justify-center text-xs font-bold border border-slate-600/50 hover:border-slate-500"
      title="Learn more about this metric"
    >
      ?
    </button>
  )
}

// Expand Button Component
interface ExpandButtonProps {
  onClick: () => void
}

function ExpandButton({ onClick }: ExpandButtonProps) {
  return (
    <button
      onClick={onClick}
      className="w-5 h-5 rounded-full bg-slate-700/50 hover:bg-slate-600 text-slate-400 hover:text-white transition-all flex items-center justify-center border border-slate-600/50 hover:border-slate-500"
      title="Expand chart to full screen"
    >
      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
      </svg>
    </button>
  )
}

// Types
interface SolvencyMetrics {
  timestamp: string
  householdNetWorth: number
  householdDebt: number
  householdEquityRatio: number
  corporateCash: number | null
  fedFunds: number | null
  solvencyStatus: string
  distanceFromDanger: number
}

interface ProductivityMetrics {
  timestamp: string
  primeAgeParticipation: number
  overallParticipation: number
  unemploymentRate: number
  realGdp: number
  potentialGdp: number
  outputGapPct: number
  engineStatus: string
  temperatureStatus: string
}

interface AssetIntegrityMetrics {
  timestamp: string
  marketValueEquities: number
  replacementCost: number
  tobinsQ: number
  speculationPremiumPct: number
  paperWealthPremium: number
  vsHistoricalAvgPct: number
  fairValueGapPct: number
  bubbleStatus: string
  asceInfrastructureGrade: string
  infrastructureGap: number
}

interface LiquidityMetrics {
  timestamp: string
  netLiquidity: number | null
  fedBalanceSheet: number | null
  tgaBalance: number | null
  reverseRepo: number | null
  m2: number | null
  m2YoyPct: number | null
  m2Velocity: number | null
  treasuryBidAskSpread: number | null
  treasuryDepthIndex: number | null
  liquidityStatus: string
  pipesStatus: string
  liquidityRegime: string | null
}

interface LiquidityChartPoint {
  date: string
  netLiquidity: number
  fedBalanceSheet: number
  tga: number
  reverseRepo: number
  m2: number | null
  m2YoyPct: number | null
  m2Velocity: number | null
}

interface LiveLiquidityData {
  current_metrics: {
    move_index: number | null
    move_percentile_90d: number | null
    move_change_1d: number | null
    vix: number | null
    vix_percentile_90d: number | null
  }
  etf_data: Record<string, {
    name: string
    price: number | null
    volume: number | null
    avg_volume_20d: number | null
    volume_ratio: number | null
    daily_change: number | null
  }>
  liquidity_score: number | null
  liquidity_status: string
  timestamp: string
  data_source: string
}

interface ShockResistanceScore {
  timestamp: string
  householdScore: number
  corporateScore: number
  overallScore: number
  percentileVsHistory: number
  rating: string
}

interface SolvencyChartPoint {
  date: string
  householdEquityRatio: number
  householdNetWorth: number
  householdDebt: number
  corporateCash: number | null
  fedFunds: number | null
  solvencyStatus: string
}

interface ProductivityChartPoint {
  date: string
  primeAgeParticipation: number
  outputGapPct: number
  realGdp: number
  potentialGdp: number
  engineStatus: string
}

interface AssetIntegrityChartPoint {
  date: string
  tobinsQ: number
  marketValue: number
  replacementCost: number
  bubbleStatus: string
}

// Inflation & Labor Tightness (Tier 1 Modern Phillips Curve)
interface InflationMetrics {
  timestamp: string
  cpiHeadlineYoyPct: number | null
  cpiCoreYoyPct: number | null
  inflationExpectations10y: number | null
  inflationExpectationsMich: number | null
  inflationExpectations5y: number | null
}

interface InflationChartPoint {
  date: string
  cpiHeadlineYoyPct: number | null
  cpiCoreYoyPct: number | null
  inflationExpectations10y: number | null
  inflationExpectationsMich: number | null
  inflationExpectations5y: number | null
}

interface LaborTightnessMetrics {
  timestamp: string
  jobOpenings: number
  unemployed: number
  vacancyUnemploymentRatio: number
  unemploymentRate?: number | null
  primeAgeLfpr?: number | null
}

interface LaborTightnessChartPoint {
  date: string
  jobOpenings: number
  unemployed: number
  vacancyUnemploymentRatio: number
  unemploymentRate?: number | null
  primeAgeLfpr?: number | null
}

interface EconomicPlumbingAnalysis {
  asOf: string
  solvency: SolvencyMetrics | null
  liquidity: LiquidityMetrics | null
  assetIntegrity: AssetIntegrityMetrics | null
  productivity: ProductivityMetrics | null
  inflation: InflationMetrics | null
  laborTightness: LaborTightnessMetrics | null
  shockResistance: ShockResistanceScore | null
  solvencyHistory: SolvencyChartPoint[]
  productivityHistory: ProductivityChartPoint[]
  assetIntegrityHistory: AssetIntegrityChartPoint[]
  liquidityHistory: LiquidityChartPoint[]
  inflationHistory: InflationChartPoint[]
  laborTightnessHistory: LaborTightnessChartPoint[]
  overallHealth: string
  dataPoints: Record<string, number>
}

// Color palette
const COLORS = {
  solvency: '#22c55e',      // Green
  productivity: '#f59e0b',   // Amber
  assetIntegrity: '#8b5cf6', // Purple
  liquidity: '#3b82f6',      // Blue
  danger: '#ef4444',         // Red
  warning: '#f97316',        // Orange
  safe: '#10b981',           // Emerald
}

// Calculate percentile rank of a value within an array
function calculatePercentileRank(value: number, values: number[]): number {
  if (values.length === 0) return 50 // Default neutral if no history
  const sorted = [...values].sort((a, b) => a - b)
  const rank = sorted.filter(v => v <= value).length
  return (rank / sorted.length) * 100
}

// Unified Liquidity Regime Index Calculator using percentile ranks
// ULRI = (Score_NetLiq × 0.6) + (Score_M2 × 0.4)
// Where scores are percentile ranks over historical lookback periods
function calculateLiquidityRegimeIndex(
  netLiquidity: number | null, 
  m2YoyPct: number | null,
  liquidityHistory: LiquidityChartPoint[] = []
): number | null {
  if (netLiquidity === null && m2YoyPct === null) return null
  
  // Get historical data for percentile calculations
  const now = new Date()
  const threeYearsAgo = new Date(now.getTime() - 3 * 365 * 24 * 60 * 60 * 1000)
  const tenYearsAgo = new Date(now.getTime() - 10 * 365 * 24 * 60 * 60 * 1000)
  
  // Net Liquidity Score: Percentile rank over 3-year lookback
  let netLiqScore = 50 // Default neutral
  if (netLiquidity !== null && liquidityHistory.length > 0) {
    const threeYearNetLiq = liquidityHistory
      .filter(point => {
        const pointDate = new Date(point.date)
        return pointDate >= threeYearsAgo && point.netLiquidity !== null
      })
      .map(point => point.netLiquidity)
      .filter((v): v is number => v !== null && !isNaN(v))
    
    if (threeYearNetLiq.length > 0) {
      netLiqScore = calculatePercentileRank(netLiquidity, threeYearNetLiq)
    }
  }
  
  // M2 Growth Score: Percentile rank over 10-year lookback (to capture cycles)
  let m2Score = 50 // Default neutral
  if (m2YoyPct !== null && liquidityHistory.length > 0) {
    const tenYearM2 = liquidityHistory
      .filter(point => {
        const pointDate = new Date(point.date)
        return pointDate >= tenYearsAgo && point.m2YoyPct !== null
      })
      .map(point => point.m2YoyPct)
      .filter((v): v is number => v !== null && !isNaN(v))
    
    if (tenYearM2.length > 0) {
      m2Score = calculatePercentileRank(m2YoyPct, tenYearM2)
    }
  }
  
  // Combined index: 60% Net Liquidity + 40% M2 Growth
  // Net Liquidity is what hedge funds watch, but M2 growth provides context
  if (netLiquidity === null) return m2Score
  if (m2YoyPct === null) return netLiqScore
  return (netLiqScore * 0.6) + (m2Score * 0.4)
}

// Get Liquidity Regime Zone from index
function getLiquidityRegimeZone(index: number | null): { name: string; color: string; description: string } {
  if (index === null) return { name: 'Unknown', color: '#64748b', description: 'Insufficient data' }
  
  if (index >= 80) return { name: 'Flood', color: '#06b6d4', description: 'QE conditions - maximum liquidity' }
  if (index >= 60) return { name: 'Ample', color: '#22c55e', description: 'Healthy liquidity for risk assets' }
  if (index >= 40) return { name: 'Adequate', color: '#fbbf24', description: 'Neutral liquidity conditions' }
  if (index >= 20) return { name: 'Tightening', color: '#f97316', description: 'Watch for stress signals' }
  return { name: 'Crisis', color: '#ef4444', description: 'Liquidity stress - risk of crisis' }
}

// API functions
const fetchAnalysis = async (): Promise<EconomicPlumbingAnalysis> => {
  const { data } = await axios.get('/api/economic-plumbing/analysis')
  return data
}


const fetchLiveLiquidity = async (): Promise<LiveLiquidityData> => {
  const { data } = await axios.get('/api/economic-plumbing/liquidity/live')
  return data
}

export default function EconomicPlumbing() {
  const queryClient = useQueryClient()
  const [activeModule, setActiveModule] = useState<'solvency' | 'productivity' | 'assets' | 'liquidity'>('solvency')
  
  // Help panel state (replaces modal)
  const [helpPanel, setHelpPanel] = useState<{ isOpen: boolean; module: keyof typeof EDUCATION_CONTENT | null }>({
    isOpen: false,
    module: null,
  })

  // Expanded chart state
  const [expandedChart, setExpandedChart] = useState<'productivity' | 'assetIntegrity' | 'liquidity' | 'solvency' | 'inflation' | 'labor' | null>(null)

  const openExpandedChart = (chart: 'productivity' | 'assetIntegrity' | 'liquidity' | 'solvency' | 'inflation' | 'labor') => {
    setExpandedChart(chart)
  }

  const closeExpandedChart = () => {
    setExpandedChart(null)
  }

  const openHelpPanel = (module: keyof typeof EDUCATION_CONTENT) => {
    setHelpPanel({ isOpen: true, module })
  }

  const closeHelpPanel = () => {
    setHelpPanel({ isOpen: false, module: helpPanel.module })
  }

  const _toggleHelpPanel = () => {
    setHelpPanel(prev => ({ ...prev, isOpen: !prev.isOpen }))
  }

  const selectHelpModule = (module: keyof typeof EDUCATION_CONTENT) => {
    setHelpPanel({ isOpen: true, module })
  }

  // Queries with optimized caching
  const { data: analysis, isLoading, error } = useQuery({
    queryKey: ['economic-plumbing-analysis'],
    queryFn: fetchAnalysis,
    refetchInterval: 300000, // 5 minutes
    staleTime: 240000, // 4 minutes - consider data fresh for 4 min
    gcTime: 600000, // 10 minutes - keep in cache
  })

  const { data: liveLiquidity, isLoading: isLoadingLiquidity } = useQuery({
    queryKey: ['economic-plumbing-live-liquidity'],
    queryFn: fetchLiveLiquidity,
    refetchInterval: 60000, // 1 minute for live data
    staleTime: 30000, // 30 seconds
    retry: 1,
  })

  // OPTIMIZED: Calculate unified liquidity regime index with O(n) complexity
  // Pre-compute percentile arrays once, then use them for all points
  const liquidityDataWithIndex = useMemo(() => {
    if (!analysis?.liquidityHistory || analysis.liquidityHistory.length === 0) return []
    
    const history = analysis.liquidityHistory
    const now = new Date()
    const threeYearsAgo = new Date(now.getTime() - 3 * 365 * 24 * 60 * 60 * 1000)
    const tenYearsAgo = new Date(now.getTime() - 10 * 365 * 24 * 60 * 60 * 1000)
    
    // Pre-filter and extract arrays once (O(n))
    const netLiqValues: number[] = []
    const m2YoyValues: number[] = []
    const netLiqThreeYear: number[] = []
    const m2YoyTenYear: number[] = []
    
    history.forEach(point => {
      if (point.netLiquidity !== null && !isNaN(point.netLiquidity)) {
        netLiqValues.push(point.netLiquidity)
        const pointDate = new Date(point.date)
        if (pointDate >= threeYearsAgo) {
          netLiqThreeYear.push(point.netLiquidity)
        }
      }
      if (point.m2YoyPct !== null && !isNaN(point.m2YoyPct)) {
        m2YoyValues.push(point.m2YoyPct)
        const pointDate = new Date(point.date)
        if (pointDate >= tenYearsAgo) {
          m2YoyTenYear.push(point.m2YoyPct)
        }
      }
    })
    
    // Sort once for percentile calculations
    const sortedNetLiqThreeYear = [...netLiqThreeYear].sort((a, b) => a - b)
    const sortedM2YoyTenYear = [...m2YoyTenYear].sort((a, b) => a - b)
    
    // Now calculate index for each point using pre-computed arrays (O(n log n) total)
    return history.map((point) => {
      let netLiqScore = 50 // Default neutral
      if (point.netLiquidity !== null && sortedNetLiqThreeYear.length > 0) {
        const rank = sortedNetLiqThreeYear.filter(v => v <= point.netLiquidity).length
        netLiqScore = (rank / sortedNetLiqThreeYear.length) * 100
      }
      
      let m2Score = 50 // Default neutral
      const m2YoyValue = point.m2YoyPct
      if (m2YoyValue !== null && sortedM2YoyTenYear.length > 0) {
        const rank = sortedM2YoyTenYear.filter(v => v <= m2YoyValue).length
        m2Score = (rank / sortedM2YoyTenYear.length) * 100
      }
      
      // Combined index: 60% Net Liquidity + 40% M2 Growth
      const index = point.netLiquidity === null 
        ? m2Score 
        : m2YoyValue === null 
        ? netLiqScore 
        : (netLiqScore * 0.6) + (m2Score * 0.4)
      
      return {
        ...point,
        liquidityRegimeIndex: index
      }
    })
  }, [analysis?.liquidityHistory])

  // OPTIMIZED: Get current liquidity regime using pre-computed data
  const currentLiquidityRegime = useMemo(() => {
    if (!analysis?.liquidity || liquidityDataWithIndex.length === 0) return null
    // Use the last point from the optimized array
    const lastPoint = liquidityDataWithIndex[liquidityDataWithIndex.length - 1]
    const index = lastPoint?.liquidityRegimeIndex
    return index !== null && index !== undefined ? getLiquidityRegimeZone(index) : null
  }, [analysis?.liquidity, liquidityDataWithIndex])

  // Get shock resistance display
  const _getScoreColor = (score: number) => {
    if (score >= 9) return 'text-emerald-400'
    if (score >= 7.5) return 'text-green-400'
    if (score >= 6) return 'text-amber-400'
    if (score >= 4) return 'text-orange-400'
    return 'text-red-400'
  }

  // Skeleton loader component for better perceived performance
  const SkeletonCard = () => (
    <div className="bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden animate-pulse">
      <div className="flex items-center justify-between mb-3">
        <div className="h-6 w-32 bg-slate-700 rounded"></div>
        <div className="h-6 w-20 bg-slate-700 rounded"></div>
      </div>
      <div className="grid grid-cols-4 gap-2 mb-2">
        {[1, 2, 3, 4].map(i => (
          <div key={i} className="bg-slate-800/50 rounded-md p-1.5 h-11"></div>
        ))}
      </div>
      <div className="flex-1 min-h-0 bg-slate-800/30 rounded"></div>
    </div>
  )

  if (isLoading && !analysis) {
    return (
      <div className="h-full bg-slate-950 text-slate-100 flex flex-col overflow-hidden">
        <div className="flex-1 flex overflow-hidden">
          <main className="flex-1 p-4 overflow-hidden">
            <div className="grid grid-cols-2 grid-rows-2 gap-4 h-full max-w-[2400px] mx-auto">
              <SkeletonCard />
              <SkeletonCard />
              <SkeletonCard />
              <SkeletonCard />
            </div>
          </main>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-400 font-mono mb-4">Failed to load analysis</p>
          <button
            onClick={() => queryClient.invalidateQueries({ queryKey: ['economic-plumbing-analysis'] })}
            className="px-4 py-2 bg-cyan-600 text-white rounded-lg hover:bg-cyan-500"
          >
            Retry
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full bg-slate-950 text-slate-100 flex flex-col overflow-hidden">

      {/* Main Content Area with Side Panel */}
      <div className="flex-1 flex overflow-hidden">
        {/* Dashboard Content */}
        <main className={`flex-1 p-2 md:p-4 overflow-auto transition-all duration-300`}>
          <div className="max-w-[2400px] mx-auto flex flex-col gap-3 md:gap-4 h-full min-h-0">
          <div className="grid grid-cols-1 md:grid-cols-2 grid-rows-auto md:grid-rows-2 gap-3 md:gap-4 flex-[2] min-h-0">
          
          {/* Quadrant 1: PRODUCTIVITY (The Engine) */}
          <div className="bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden">
            <div className="flex items-center gap-3 mb-3 flex-shrink-0 flex-wrap">
              <div className="flex items-center gap-2">
                <h3 className="text-base md:text-lg font-semibold text-amber-400">PRODUCTIVITY</h3>
                <InfoButton onClick={() => openHelpPanel('productivity')} />
                <ExpandButton onClick={() => openExpandedChart('productivity')} />
              </div>
              {analysis?.productivity && (
                <>
                  <div className="grid grid-cols-4 gap-1.5 flex-1 min-w-0">
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Prime-Age LFPR</div>
                      <div className="text-sm md:text-base font-bold text-amber-400 font-mono">
                        {analysis.productivity.primeAgeParticipation.toFixed(1)}%
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Output Gap</div>
                      <div className={`text-sm md:text-base font-bold font-mono ${analysis.productivity.outputGapPct > 0 ? 'text-orange-400' : 'text-blue-400'}`}>
                        {analysis.productivity.outputGapPct > 0 ? '+' : ''}{analysis.productivity.outputGapPct.toFixed(1)}%
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Real GDP</div>
                      <div className="text-sm md:text-base font-bold text-green-400 font-mono">
                        ${analysis.productivity.realGdp.toFixed(1)}T
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Potential GDP</div>
                      <div className="text-sm md:text-base font-bold text-slate-400 font-mono">
                        ${analysis.productivity.potentialGdp.toFixed(1)}T
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* Productivity Chart */}
            <div className="flex-1 min-h-0">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={analysis?.productivityHistory || []} margin={{ top: 10, right: 10, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                  <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} minTickGap={30} />
                  <YAxis yAxisId="left" stroke="#f59e0b" tick={{ fill: '#f59e0b', fontSize: 10 }} domain={[75, 90]} />
                  <YAxis yAxisId="right" orientation="right" stroke="#3b82f6" tick={{ fill: '#3b82f6', fontSize: 10 }} domain={[-5, 5]} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '12px' }}
                    labelFormatter={(label) => `${label}`}
                    formatter={(value: number, name: string) => {
                      const labels: Record<string, string> = {
                        primeAgeParticipation: 'Prime-Age LFPR',
                        outputGapPct: 'Output Gap',
                        realGdp: 'Real GDP',
                        potentialGdp: 'Potential GDP',
                      }
                      if (name === 'primeAgeParticipation') {
                        return [`${value?.toFixed(1)}%`, labels[name]]
                      }
                      if (name === 'outputGapPct') {
                        return [`${value > 0 ? '+' : ''}${value?.toFixed(2)}%`, labels[name]]
                      }
                      return [`${value?.toFixed(2)}`, labels[name] || name]
                    }}
                  />
                  <ReferenceLine yAxisId="right" y={0} stroke="#64748b" strokeDasharray="3 3" label={{ value: '0% Gap', fill: '#94a3b8', fontSize: 14, fontWeight: 'bold', position: 'insideTopRight' }} />
                  <Line yAxisId="left" type="monotone" dataKey="primeAgeParticipation" stroke={COLORS.productivity} dot={false} strokeWidth={2} name="primeAgeParticipation" />
                  <Area yAxisId="right" type="monotone" dataKey="outputGapPct" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.2} name="outputGapPct" />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Quadrant 2: ASSET INTEGRITY (The Foundation) */}
          <div className="bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden">
            <div className="flex items-center gap-3 mb-3 flex-shrink-0 flex-wrap">
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-semibold text-purple-400">ASSET INTEGRITY</h3>
                <InfoButton onClick={() => openHelpPanel('assetIntegrity')} />
                <ExpandButton onClick={() => openExpandedChart('assetIntegrity')} />
              </div>
              {analysis?.assetIntegrity && (
                <>
                  <div className="grid grid-cols-4 gap-1.5 flex-1 min-w-0">
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Tobin's Q</div>
                      <div className={`text-sm md:text-base font-bold font-mono ${
                        analysis.assetIntegrity.tobinsQ > 1.5 ? 'text-orange-400' : 'text-green-400'
                      }`}>
                        {analysis.assetIntegrity.tobinsQ.toFixed(2)}
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Real Assets</div>
                      <div className="text-sm md:text-base font-bold text-green-400 font-mono">
                        ${analysis.assetIntegrity.replacementCost.toFixed(1)}T
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">"Paper" $</div>
                      <div className={`text-sm md:text-base font-bold font-mono ${
                        analysis.assetIntegrity.paperWealthPremium > 20 ? 'text-red-400' : 'text-amber-400'
                      }`}>
                        ${analysis.assetIntegrity.paperWealthPremium.toFixed(1)}T
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">vs History</div>
                      <div className={`text-sm md:text-base font-bold font-mono ${
                        analysis.assetIntegrity.vsHistoricalAvgPct > 50 ? 'text-red-400' : 
                        analysis.assetIntegrity.vsHistoricalAvgPct > 0 ? 'text-amber-400' : 'text-green-400'
                      }`}>
                        {analysis.assetIntegrity.vsHistoricalAvgPct > 0 ? '+' : ''}{analysis.assetIntegrity.vsHistoricalAvgPct.toFixed(0)}%
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* Tobin's Q Chart */}
            <div className="flex-1 min-h-0">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={analysis?.assetIntegrityHistory || []} margin={{ top: 10, right: 10, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                  <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} minTickGap={30} />
                  <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} domain={[0.5, 2.5]} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '12px' }}
                    labelFormatter={(label) => `${label}`}
                    formatter={(value: number, name: string) => {
                      const labels: Record<string, string> = {
                        tobinsQ: "Tobin's Q",
                        marketValue: 'Market Value',
                        replacementCost: 'Replacement Cost',
                      }
                      if (name === 'tobinsQ') {
                        return [`${value?.toFixed(2)}`, labels[name]]
                      }
                      return [`$${value?.toFixed(1)}T`, labels[name] || name]
                    }}
                  />
                  {/* Color-coded zones for Tobin's Q ranges */}
                  <ReferenceArea y1={1.5} y2={2.5} fill="#ef4444" fillOpacity={0.15} stroke="none" />
                  <ReferenceArea y1={1.2} y2={1.5} fill="#f97316" fillOpacity={0.15} stroke="none" />
                  <ReferenceArea y1={1.0} y2={1.2} fill="#22c55e" fillOpacity={0.15} stroke="none" />
                  <ReferenceArea y1={0.5} y2={1.0} fill="#10b981" fillOpacity={0.15} stroke="none" />
                  {/* Range labels inside chart area */}
                  <ReferenceLine y={2.0} stroke="transparent" label={{ value: 'Bubble Zone (>1.5)', fill: '#ef4444', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  <ReferenceLine y={1.35} stroke="transparent" label={{ value: 'Elevated (1.2-1.5)', fill: '#f97316', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  <ReferenceLine y={1.1} stroke="transparent" label={{ value: 'Fair Value (1.0-1.2)', fill: '#22c55e', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  <ReferenceLine y={0.75} stroke="transparent" label={{ value: 'Undervalued (<1.0)', fill: '#10b981', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  <Area type="monotone" dataKey="tobinsQ" stroke={COLORS.assetIntegrity} fill={COLORS.assetIntegrity} fillOpacity={0.3} name="tobinsQ" />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Quadrant 3: LIQUIDITY (The Pipes) */}
          <div className="bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden">
            <div className="flex items-center gap-3 mb-3 flex-shrink-0 flex-wrap">
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-semibold text-blue-400">LIQUIDITY</h3>
                <InfoButton onClick={() => openHelpPanel('liquidity')} />
                <ExpandButton onClick={() => openExpandedChart('liquidity')} />
              </div>
              <div className="grid grid-cols-4 gap-1.5 flex-1 min-w-0">
                <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                  <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Net Liquidity</div>
                  <div className="text-sm md:text-base font-bold text-blue-400 font-mono">
                    ${analysis?.liquidity?.netLiquidity?.toFixed(1) ?? '--'}T
                  </div>
                </div>
                <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                  <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">M2 YoY</div>
                  <div className={`text-sm md:text-base font-bold font-mono ${
                    (analysis?.liquidity?.m2YoyPct ?? 0) > 5 ? 'text-cyan-400' :
                    (analysis?.liquidity?.m2YoyPct ?? 0) > 0 ? 'text-green-400' :
                    (analysis?.liquidity?.m2YoyPct ?? 0) > -3 ? 'text-amber-400' : 'text-red-400'
                  }`}>
                    {analysis?.liquidity?.m2YoyPct != null 
                      ? `${analysis.liquidity.m2YoyPct > 0 ? '+' : ''}${analysis.liquidity.m2YoyPct.toFixed(1)}%` 
                      : '--'}
                  </div>
                </div>
                <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                  <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5 flex items-center justify-center gap-0.5">
                    <span className="w-1 h-1 rounded-full bg-green-500 animate-pulse"></span>
                    MOVE
                  </div>
                  <div className={`text-sm md:text-base font-bold font-mono ${
                    (liveLiquidity?.current_metrics?.move_index ?? 80) < 80 ? 'text-green-400' :
                    (liveLiquidity?.current_metrics?.move_index ?? 80) < 100 ? 'text-amber-400' : 'text-red-400'
                  }`}>
                    {liveLiquidity?.current_metrics?.move_index?.toFixed(0) ?? '--'}
                  </div>
                </div>
                <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                  <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5 flex items-center justify-center gap-0.5">
                    <span className="w-1 h-1 rounded-full bg-green-500 animate-pulse"></span>
                    VIX
                  </div>
                  <div className={`text-sm md:text-base font-bold font-mono ${
                    (liveLiquidity?.current_metrics?.vix ?? 20) < 15 ? 'text-green-400' :
                    (liveLiquidity?.current_metrics?.vix ?? 20) < 25 ? 'text-amber-400' : 'text-red-400'
                  }`}>
                    {liveLiquidity?.current_metrics?.vix?.toFixed(1) ?? '--'}
                  </div>
                </div>
              </div>
            </div>

            {/* Net Liquidity + M2 YoY Chart */}
            <div className="flex-1 min-h-0">
              {analysis?.liquidityHistory && analysis.liquidityHistory.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={liquidityDataWithIndex}
                    margin={{ top: 5, right: 10, left: 0, bottom: 5 }}
                  >
                    <defs>
                      <linearGradient id="netLiquidityGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.4}/>
                        <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.05}/>
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} vertical={false} />
                    <XAxis 
                      dataKey="date" 
                      tick={{ fill: '#64748b', fontSize: 10 }}
                      tickFormatter={(d) => { const dt = new Date(d); return `${dt.getMonth() + 1}/${String(dt.getFullYear()).slice(-2)}`; }}
                      minTickGap={40}
                    />
                    <YAxis 
                      yAxisId="left"
                      tick={{ fill: '#3b82f6', fontSize: 10 }}
                      domain={['auto', 'auto']}
                      tickFormatter={(v) => `$${v}T`}
                      width={50}
                    />
                    <YAxis 
                      yAxisId="right"
                      orientation="right"
                      tick={{ fill: '#22c55e', fontSize: 10 }}
                      domain={[-10, 30]}
                      tickFormatter={(v) => `${v}%`}
                      width={40}
                    />
                    <YAxis 
                      yAxisId="regime"
                      orientation="right"
                      tick={{ fill: '#94a3b8', fontSize: 9 }}
                      domain={[0, 100]}
                      tickFormatter={(v) => `${v}`}
                      width={35}
                      hide={true}
                    />
                    <Tooltip
                      contentStyle={{ 
                        backgroundColor: '#1e293b', 
                        border: '1px solid #334155',
                        borderRadius: '8px',
                        fontSize: '12px'
                      }}
                      formatter={(value: number, name: string) => {
                        const labels: Record<string, string> = {
                          netLiquidity: 'Net Liquidity',
                          m2YoyPct: 'M2 YoY',
                          liquidityRegimeIndex: 'Liquidity Regime Index',
                          fedBalanceSheet: 'Fed Balance Sheet',
                          reverseRepo: 'Reverse Repo',
                          tga: 'TGA'
                        }
                        if (name === 'm2YoyPct') {
                          return [`${value?.toFixed(1) ?? '--'}%`, labels[name]]
                        }
                        if (name === 'liquidityRegimeIndex') {
                          const zone = value !== null ? getLiquidityRegimeZone(value) : null
                          return [`${value?.toFixed(0) ?? '--'} (${zone?.name ?? 'Unknown'})`, labels[name]]
                        }
                        return [`$${value?.toFixed(2) ?? '--'}T`, labels[name] || name]
                      }}
                      labelFormatter={(label) => new Date(label).toLocaleDateString()}
                    />
                    {/* Unified Liquidity Regime Index - colored background zones (drawn first, behind data) */}
                    <ReferenceArea yAxisId="regime" y1={80} y2={100} fill="#06b6d4" fillOpacity={0.2} stroke="none" />
                    <ReferenceArea yAxisId="regime" y1={60} y2={80} fill="#22c55e" fillOpacity={0.2} stroke="none" />
                    <ReferenceArea yAxisId="regime" y1={40} y2={60} fill="#fbbf24" fillOpacity={0.2} stroke="none" />
                    <ReferenceArea yAxisId="regime" y1={20} y2={40} fill="#f97316" fillOpacity={0.2} stroke="none" />
                    <ReferenceArea yAxisId="regime" y1={0} y2={20} fill="#ef4444" fillOpacity={0.2} stroke="none" />
                    
                    {/* Regime zone labels */}
                    <ReferenceLine yAxisId="regime" y={90} stroke="transparent" label={{ value: 'Flood (80-100)', fill: '#06b6d4', fontSize: 11, fontWeight: 'bold', position: 'insideRight' }} />
                    <ReferenceLine yAxisId="regime" y={70} stroke="transparent" label={{ value: 'Ample (60-80)', fill: '#22c55e', fontSize: 11, fontWeight: 'bold', position: 'insideRight' }} />
                    <ReferenceLine yAxisId="regime" y={50} stroke="transparent" label={{ value: 'Adequate (40-60)', fill: '#fbbf24', fontSize: 11, fontWeight: 'bold', position: 'insideRight' }} />
                    <ReferenceLine yAxisId="regime" y={30} stroke="transparent" label={{ value: 'Tightening (20-40)', fill: '#f97316', fontSize: 11, fontWeight: 'bold', position: 'insideRight' }} />
                    <ReferenceLine yAxisId="regime" y={10} stroke="transparent" label={{ value: 'Crisis (0-20)', fill: '#ef4444', fontSize: 11, fontWeight: 'bold', position: 'insideRight' }} />
                    
                    <Area
                      yAxisId="left"
                      type="monotone"
                      dataKey="netLiquidity"
                      stroke="#3b82f6"
                      strokeWidth={2}
                      fill="url(#netLiquidityGradient)"
                      name="netLiquidity"
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="m2YoyPct"
                      stroke="#22c55e"
                      strokeWidth={2}
                      dot={false}
                      name="m2YoyPct"
                      connectNulls
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-slate-500">
                  <div className="text-center">
                    {isLoadingLiquidity ? (
                      <span className="animate-pulse">Loading liquidity history...</span>
                    ) : (
                      <>
                        <div className="text-4xl mb-2">📡</div>
                        <p className="text-sm">No historical liquidity data</p>
                        <p className="text-xs text-slate-600">Run data refresh to load</p>
                      </>
                    )}
                  </div>
                </div>
              )}
            </div>

          </div>

          {/* Quadrant 4: SOLVENCY (The Cushion) */}
          <div className="bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden">
            <div className="flex items-center gap-3 mb-3 flex-shrink-0 flex-wrap">
              <div className="flex items-center gap-2">
                <h3 className="text-lg font-semibold text-emerald-400">SOLVENCY</h3>
                <InfoButton onClick={() => openHelpPanel('solvency')} />
                <ExpandButton onClick={() => openExpandedChart('solvency')} />
              </div>
              {analysis?.solvency && (
                <>
                  <div className="grid grid-cols-5 gap-1.5 flex-1 min-w-0">
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Equity Ratio</div>
                      <div className="text-sm md:text-base font-bold text-emerald-400 font-mono">
                        {analysis.solvency.householdEquityRatio.toFixed(1)}x
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Net Worth</div>
                      <div className="text-sm md:text-base font-bold text-green-400 font-mono">
                        ${analysis.solvency.householdNetWorth.toFixed(1)}T
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Debt</div>
                      <div className="text-sm md:text-base font-bold text-red-400 font-mono">
                        ${analysis.solvency.householdDebt.toFixed(1)}T
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Fed Funds</div>
                      <div className={`text-sm md:text-base font-bold font-mono ${
                        (analysis.solvency.fedFunds ?? 0) >= 5 ? 'text-amber-400' :
                        (analysis.solvency.fedFunds ?? 0) >= 3 ? 'text-cyan-400' : 'text-slate-400'
                      }`}>
                        {analysis.solvency.fedFunds != null ? `${analysis.solvency.fedFunds.toFixed(2)}%` : '--'}
                      </div>
                    </div>
                    <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Above Danger</div>
                      <div className="text-sm md:text-base font-bold text-cyan-400 font-mono">
                        +{analysis.solvency.distanceFromDanger.toFixed(1)}x
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* Solvency Chart */}
            <div className="flex-1 min-h-0">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={analysis?.solvencyHistory || []} margin={{ top: 10, right: 10, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                  <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} minTickGap={30} />
                  <YAxis yAxisId="left" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} domain={[4, 10]} />
                  <YAxis yAxisId="right" orientation="right" stroke="#ef4444" tick={{ fill: '#ef4444', fontSize: 10 }} domain={[0, 8]} tickFormatter={(v) => `${v}%`} width={45} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '12px' }}
                    labelFormatter={(label) => `${label}`}
                    formatter={(value: number, name: string) => {
                      const labels: Record<string, string> = {
                        householdEquityRatio: 'Equity Ratio',
                        householdNetWorth: 'Net Worth',
                        householdDebt: 'Household Debt',
                        fedFunds: 'Fed Funds',
                      }
                      if (name === 'fedFunds') return [value != null ? `${value.toFixed(2)}%` : '--', labels[name]]
                      return [`${value?.toFixed(2)}x`, labels[name] || name]
                    }}
                  />
                  {/* Color-coded zones for Household Equity Ratio */}
                  <ReferenceArea yAxisId="left" y1={9} y2={10} fill="#10b981" fillOpacity={0.15} stroke="none" />
                  <ReferenceArea yAxisId="left" y1={7} y2={9} fill="#22c55e" fillOpacity={0.15} stroke="none" />
                  <ReferenceArea yAxisId="left" y1={5} y2={7} fill="#fbbf24" fillOpacity={0.15} stroke="none" />
                  <ReferenceArea yAxisId="left" y1={4} y2={5} fill="#ef4444" fillOpacity={0.15} stroke="none" />
                  
                  {/* Zone labels */}
                  <ReferenceLine yAxisId="left" y={10.5} stroke="transparent" label={{ value: 'Fortress (≥9x)', fill: '#10b981', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  <ReferenceLine yAxisId="left" y={8} stroke="transparent" label={{ value: 'Healthy (7-9x)', fill: '#22c55e', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  <ReferenceLine yAxisId="left" y={6} stroke="transparent" label={{ value: 'Caution (5-7x)', fill: '#fbbf24', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  <ReferenceLine yAxisId="left" y={4.5} stroke="transparent" label={{ value: 'Danger Zone (<5x)', fill: '#ef4444', fontSize: 11, fontWeight: 'bold', position: 'insideLeft' }} />
                  
                  <Area yAxisId="left" type="monotone" dataKey="householdEquityRatio" stroke={COLORS.solvency} fill={COLORS.solvency} fillOpacity={0.3} name="householdEquityRatio" />
                  <Line yAxisId="right" type="monotone" dataKey="fedFunds" stroke="#ef4444" strokeWidth={2} dot={false} name="fedFunds" connectNulls />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
          </div>

          {/* Third Row: Inflation & Expectations | Labor Market */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 md:gap-4 flex-1 min-h-0">
          {/* Inflation & Expectations Chart */}
          {analysis?.inflationHistory && analysis.inflationHistory.length > 0 && (
            <div className="bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden min-h-0">
              <div className="flex items-center gap-3 mb-3 flex-shrink-0 flex-wrap">
                <div className="flex items-center gap-2">
                  <h3 className="text-base md:text-lg font-semibold text-amber-400">INFLATION & EXPECTATIONS</h3>
                  <InfoButton onClick={() => openHelpPanel('inflation')} />
                  <ExpandButton onClick={() => openExpandedChart('inflation')} />
                </div>
                <div className="grid grid-cols-4 gap-1.5 flex-1 min-w-0">
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">CPI YoY</div>
                    <div className={`text-sm md:text-base font-bold font-mono ${
                      (analysis?.inflation?.cpiHeadlineYoyPct ?? 0) > 4 ? 'text-red-400' :
                      (analysis?.inflation?.cpiHeadlineYoyPct ?? 0) > 2 ? 'text-amber-400' : 'text-green-400'
                    }`}>
                      {analysis?.inflation?.cpiHeadlineYoyPct != null
                        ? `${analysis.inflation.cpiHeadlineYoyPct.toFixed(1)}%`
                        : '--'}
                    </div>
                  </div>
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Core YoY</div>
                    <div className={`text-sm md:text-base font-bold font-mono ${
                      (analysis?.inflation?.cpiCoreYoyPct ?? 0) > 4 ? 'text-red-400' :
                      (analysis?.inflation?.cpiCoreYoyPct ?? 0) > 2 ? 'text-amber-400' : 'text-green-400'
                    }`}>
                      {analysis?.inflation?.cpiCoreYoyPct != null
                        ? `${analysis.inflation.cpiCoreYoyPct.toFixed(1)}%`
                        : '--'}
                    </div>
                  </div>
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">10Y Breakeven</div>
                    <div className={`text-sm md:text-base font-bold font-mono ${
                      (analysis?.inflation?.inflationExpectations10y ?? 0) > 3 ? 'text-amber-400' :
                      (analysis?.inflation?.inflationExpectations10y ?? 0) >= 2 ? 'text-green-400' : 'text-slate-400'
                    }`}>
                      {analysis?.inflation?.inflationExpectations10y != null
                        ? `${analysis.inflation.inflationExpectations10y.toFixed(2)}%`
                        : '--'}
                    </div>
                  </div>
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">V/U Ratio</div>
                    <div className={`text-sm md:text-base font-bold font-mono ${
                      (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) > 1.2 ? 'text-amber-400' :
                      (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) >= 0.8 ? 'text-green-400' : 'text-slate-400'
                    }`}>
                      {analysis?.laborTightness?.vacancyUnemploymentRatio != null
                        ? analysis.laborTightness.vacancyUnemploymentRatio.toFixed(2)
                        : '--'}
                    </div>
                  </div>
                </div>
              </div>
              <div className="flex-1 min-h-0 flex flex-col">
                <div className="flex-1 min-h-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={analysis.inflationHistory} margin={{ top: 10, right: 10, left: 0, bottom: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                    <XAxis
                      dataKey="date"
                      stroke="#64748b"
                      tick={{ fill: '#94a3b8', fontSize: 10 }}
                      tickFormatter={(v) => {
                        const d = new Date(v)
                        return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`
                      }}
                      minTickGap={40}
                    />
                    <YAxis
                      stroke="#64748b"
                      tick={{ fill: '#94a3b8', fontSize: 10 }}
                      domain={[0, 10]}
                      tickFormatter={(v) => `${v}%`}
                      width={45}
                    />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '12px' }}
                      labelFormatter={(label) => new Date(label).toLocaleDateString()}
                      formatter={(value, name: string) => {
                        const labels: Record<string, string> = {
                          cpiHeadlineYoyPct: 'CPI YoY',
                          cpiCoreYoyPct: 'Core CPI YoY',
                          inflationExpectations10y: '10Y Breakeven',
                        }
                        const num = typeof value === 'number' ? value : null
                        return [num != null ? `${num.toFixed(1)}%` : '--', labels[name] || name]
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="cpiHeadlineYoyPct"
                      stroke="#ef4444"
                      strokeWidth={2}
                      dot={false}
                      name="cpiHeadlineYoyPct"
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="cpiCoreYoyPct"
                      stroke="#f97316"
                      strokeWidth={2}
                      dot={false}
                      name="cpiCoreYoyPct"
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="inflationExpectations10y"
                      stroke="#eab308"
                      strokeWidth={2}
                      strokeDasharray="5 5"
                      dot={false}
                      name="inflationExpectations10y"
                      connectNulls
                    />
                    <ReferenceLine y={2} stroke="#22c55e" strokeDasharray="3 3" />
                  </LineChart>
                </ResponsiveContainer>
                </div>
                <div className="flex flex-wrap gap-4 mt-2 text-xs text-slate-500 flex-shrink-0">
                <span><span className="inline-block w-3 h-1 bg-red-500 rounded mr-1 align-middle"></span>CPI YoY</span>
                <span><span className="inline-block w-3 h-1 bg-orange-500 rounded mr-1 align-middle"></span>Core CPI YoY</span>
                <span><span className="inline-block w-3 h-1 bg-yellow-500 rounded mr-1 align-middle opacity-70"></span>10Y Breakeven (dashed)</span>
                <span className="text-green-500">— 2% Target</span>
              </div>
              </div>
            </div>
          )}

          {/* Labor Market Chart */}
          {analysis?.laborTightnessHistory && analysis.laborTightnessHistory.length > 0 && (
            <div className="bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden min-h-0">
              <div className="flex items-center gap-3 mb-3 flex-shrink-0 flex-wrap">
                <div className="flex items-center gap-2">
                  <h3 className="text-base md:text-lg font-semibold text-cyan-400">LABOR MARKET</h3>
                  <InfoButton onClick={() => openHelpPanel('labor')} />
                  <ExpandButton onClick={() => openExpandedChart('labor')} />
                </div>
                <div className="grid grid-cols-4 gap-1.5 flex-1 min-w-0">
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">V/U Ratio</div>
                    <div className={`text-sm md:text-base font-bold font-mono ${
                      (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) > 1.2 ? 'text-amber-400' :
                      (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) >= 0.8 ? 'text-green-400' : 'text-slate-400'
                    }`}>
                      {analysis?.laborTightness?.vacancyUnemploymentRatio != null
                        ? analysis.laborTightness.vacancyUnemploymentRatio.toFixed(2)
                        : '--'}
                    </div>
                  </div>
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Job Openings</div>
                    <div className="text-sm md:text-base font-bold text-cyan-400 font-mono">
                      {analysis?.laborTightness?.jobOpenings != null
                        ? `${(analysis.laborTightness.jobOpenings / 1000).toFixed(1)}M`
                        : '--'}
                    </div>
                  </div>
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Unemployed</div>
                    <div className="text-sm md:text-base font-bold text-amber-400 font-mono">
                      {analysis?.laborTightness?.unemployed != null
                        ? `${(analysis.laborTightness.unemployed / 1000).toFixed(1)}M`
                        : '--'}
                    </div>
                  </div>
                  <div className="bg-slate-800/50 rounded-md p-1.5 text-center">
                    <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">U3 Rate</div>
                    <div className={`text-sm md:text-base font-bold font-mono ${
                      (analysis?.laborTightness?.unemploymentRate ?? 5) < 4 ? 'text-green-400' :
                      (analysis?.laborTightness?.unemploymentRate ?? 5) < 6 ? 'text-amber-400' : 'text-red-400'
                    }`}>
                      {analysis?.laborTightness?.unemploymentRate != null
                        ? `${analysis.laborTightness.unemploymentRate.toFixed(1)}%`
                        : '--'}
                    </div>
                  </div>
                </div>
              </div>
              <div className="flex-1 min-h-0 flex flex-col">
                <div className="flex-1 min-h-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={analysis.laborTightnessHistory} margin={{ top: 10, right: 10, left: 0, bottom: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                    <XAxis
                      dataKey="date"
                      stroke="#64748b"
                      tick={{ fill: '#94a3b8', fontSize: 10 }}
                      tickFormatter={(v) => {
                        const d = new Date(v)
                        return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`
                      }}
                      minTickGap={40}
                    />
                    <YAxis
                      yAxisId="left"
                      stroke="#06b6d4"
                      tick={{ fill: '#06b6d4', fontSize: 10 }}
                      domain={[0, 2.5]}
                      width={40}
                    />
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      stroke="#f97316"
                      tick={{ fill: '#f97316', fontSize: 10 }}
                      domain={[0, 12]}
                      tickFormatter={(v) => `${v}%`}
                      width={40}
                    />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '12px' }}
                      labelFormatter={(label) => new Date(label).toLocaleDateString()}
                      formatter={(value, name: string) => {
                        const labels: Record<string, string> = {
                          vacancyUnemploymentRatio: 'V/U Ratio',
                          jobOpenings: 'Job Openings',
                          unemployed: 'Unemployed',
                          unemploymentRate: 'U3 Rate',
                        }
                        const num = typeof value === 'number' ? value : (value != null ? Number(value) : null)
                        if (name === 'vacancyUnemploymentRatio') return [num != null ? num.toFixed(2) : '--', labels[name]]
                        if (name === 'jobOpenings' || name === 'unemployed') return [num != null ? `${(num / 1000).toFixed(1)}M` : '--', labels[name]]
                        if (name === 'unemploymentRate') return [num != null ? `${num.toFixed(1)}%` : '--', labels[name]]
                        return [value, labels[name] || name]
                      }}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="vacancyUnemploymentRatio"
                      stroke="#06b6d4"
                      strokeWidth={2}
                      dot={false}
                      name="vacancyUnemploymentRatio"
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="unemploymentRate"
                      stroke="#f97316"
                      strokeWidth={2}
                      dot={false}
                      name="unemploymentRate"
                      connectNulls
                    />
                  </ComposedChart>
                </ResponsiveContainer>
                </div>
                <div className="flex flex-wrap gap-4 mt-2 text-xs text-slate-500 flex-shrink-0">
                <span><span className="inline-block w-3 h-1 bg-cyan-500 rounded mr-1 align-middle"></span>V/U Ratio</span>
                <span><span className="inline-block w-3 h-1 bg-orange-500 rounded mr-1 align-middle"></span>U3 Rate</span>
              </div>
              </div>
            </div>
          )}
          </div>
          </div>
        </main>

        {/* Help Side Panel */}
        <HelpPanel
          isOpen={helpPanel.isOpen}
          module={helpPanel.module}
          onSelectModule={selectHelpModule}
          onClose={closeHelpPanel}
        />
      </div>

      {/* Fullscreen Chart Modal */}
      {expandedChart && (
        <FullscreenChartModal
          chartType={expandedChart}
          analysis={analysis}
          liveLiquidity={liveLiquidity}
          liquidityDataWithIndex={liquidityDataWithIndex}
          currentLiquidityRegime={currentLiquidityRegime}
          onClose={closeExpandedChart}
        />
      )}
    </div>
  )
}

// Fullscreen Chart Modal Component
interface FullscreenChartModalProps {
  chartType: 'productivity' | 'assetIntegrity' | 'liquidity' | 'solvency' | 'inflation' | 'labor'
  analysis: EconomicPlumbingAnalysis | undefined
  liveLiquidity: LiveLiquidityData | undefined
  liquidityDataWithIndex: any[]
  currentLiquidityRegime: ReturnType<typeof getLiquidityRegimeZone> | null
  onClose: () => void
}

function FullscreenChartModal({
  chartType,
  analysis,
  liveLiquidity,
  liquidityDataWithIndex,
  currentLiquidityRegime,
  onClose,
}: FullscreenChartModalProps) {
  // Handle ESC key to close
  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose()
      }
    }
    document.addEventListener('keydown', handleEsc)
    return () => {
      document.removeEventListener('keydown', handleEsc)
    }
  }, [onClose])

  const getChartTitle = () => {
    switch (chartType) {
      case 'productivity':
        return 'PRODUCTIVITY'
      case 'assetIntegrity':
        return 'ASSET INTEGRITY'
      case 'liquidity':
        return 'LIQUIDITY'
      case 'solvency':
        return 'SOLVENCY'
      case 'inflation':
        return 'INFLATION & EXPECTATIONS'
      case 'labor':
        return 'LABOR MARKET'
    }
  }

  const getChartColor = () => {
    switch (chartType) {
      case 'productivity':
        return 'text-amber-400'
      case 'assetIntegrity':
        return 'text-purple-400'
      case 'liquidity':
        return 'text-blue-400'
      case 'solvency':
        return 'text-emerald-400'
      case 'inflation':
        return 'text-amber-400'
      case 'labor':
        return 'text-cyan-400'
    }
  }

  const getStatusBadge = () => null // No status badges in fullscreen modal

  const renderKPICards = () => {
    switch (chartType) {
      case 'productivity':
        if (!analysis?.productivity) return null
        return (
          <div className="grid grid-cols-4 gap-2 mb-4">
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Prime-Age LFPR</div>
              <div className="text-xl font-bold text-amber-400 font-mono">
                {analysis.productivity.primeAgeParticipation.toFixed(1)}%
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Output Gap</div>
              <div className={`text-xl font-bold font-mono ${analysis.productivity.outputGapPct > 0 ? 'text-orange-400' : 'text-blue-400'}`}>
                {analysis.productivity.outputGapPct > 0 ? '+' : ''}{analysis.productivity.outputGapPct.toFixed(1)}%
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Real GDP</div>
              <div className="text-xl font-bold text-green-400 font-mono">
                ${analysis.productivity.realGdp.toFixed(1)}T
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Potential GDP</div>
              <div className="text-xl font-bold text-slate-400 font-mono">
                ${analysis.productivity.potentialGdp.toFixed(1)}T
              </div>
            </div>
          </div>
        )
      case 'assetIntegrity':
        if (!analysis?.assetIntegrity) return null
        return (
          <div className="grid grid-cols-4 gap-2 mb-4">
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Tobin's Q</div>
              <div className={`text-xl font-bold font-mono ${analysis.assetIntegrity.tobinsQ > 1.5 ? 'text-orange-400' : 'text-green-400'}`}>
                {analysis.assetIntegrity.tobinsQ.toFixed(2)}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Real Assets</div>
              <div className="text-xl font-bold text-green-400 font-mono">
                ${analysis.assetIntegrity.replacementCost.toFixed(1)}T
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">"Paper" $</div>
              <div className={`text-xl font-bold font-mono ${analysis.assetIntegrity.paperWealthPremium > 20 ? 'text-red-400' : 'text-amber-400'}`}>
                ${analysis.assetIntegrity.paperWealthPremium.toFixed(1)}T
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">vs History</div>
              <div className={`text-xl font-bold font-mono ${
                analysis.assetIntegrity.vsHistoricalAvgPct > 50 ? 'text-red-400' : 
                analysis.assetIntegrity.vsHistoricalAvgPct > 0 ? 'text-amber-400' : 'text-green-400'
              }`}>
                {analysis.assetIntegrity.vsHistoricalAvgPct > 0 ? '+' : ''}{analysis.assetIntegrity.vsHistoricalAvgPct.toFixed(0)}%
              </div>
            </div>
          </div>
        )
      case 'liquidity':
        return (
          <div className="grid grid-cols-4 gap-2 mb-4">
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Net Liquidity</div>
              <div className="text-xl font-bold text-blue-400 font-mono">
                ${analysis?.liquidity?.netLiquidity?.toFixed(1) ?? '--'}T
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">M2 YoY</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis?.liquidity?.m2YoyPct ?? 0) > 5 ? 'text-cyan-400' :
                (analysis?.liquidity?.m2YoyPct ?? 0) > 0 ? 'text-green-400' :
                (analysis?.liquidity?.m2YoyPct ?? 0) > -3 ? 'text-amber-400' : 'text-red-400'
              }`}>
                {analysis?.liquidity?.m2YoyPct != null 
                  ? `${analysis.liquidity.m2YoyPct > 0 ? '+' : ''}${analysis.liquidity.m2YoyPct.toFixed(1)}%` 
                  : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5 flex items-center justify-center gap-0.5">
                <span className="w-1 h-1 rounded-full bg-green-500 animate-pulse"></span>
                MOVE
              </div>
              <div className={`text-xl font-bold font-mono ${
                (liveLiquidity?.current_metrics?.move_index ?? 80) < 80 ? 'text-green-400' :
                (liveLiquidity?.current_metrics?.move_index ?? 80) < 100 ? 'text-amber-400' : 'text-red-400'
              }`}>
                {liveLiquidity?.current_metrics?.move_index?.toFixed(0) ?? '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5 flex items-center justify-center gap-0.5">
                <span className="w-1 h-1 rounded-full bg-green-500 animate-pulse"></span>
                VIX
              </div>
              <div className={`text-xl font-bold font-mono ${
                (liveLiquidity?.current_metrics?.vix ?? 20) < 15 ? 'text-green-400' :
                (liveLiquidity?.current_metrics?.vix ?? 20) < 25 ? 'text-amber-400' : 'text-red-400'
              }`}>
                {liveLiquidity?.current_metrics?.vix?.toFixed(1) ?? '--'}
              </div>
            </div>
          </div>
        )
      case 'solvency':
        if (!analysis?.solvency) return null
        return (
          <div className="grid grid-cols-5 gap-2 mb-4">
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Equity Ratio</div>
              <div className="text-xl font-bold text-emerald-400 font-mono">
                {analysis.solvency.householdEquityRatio.toFixed(1)}x
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Net Worth</div>
              <div className="text-xl font-bold text-green-400 font-mono">
                ${analysis.solvency.householdNetWorth.toFixed(1)}T
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Debt</div>
              <div className="text-xl font-bold text-red-400 font-mono">
                ${analysis.solvency.householdDebt.toFixed(1)}T
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Fed Funds</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis.solvency.fedFunds ?? 0) >= 5 ? 'text-amber-400' :
                (analysis.solvency.fedFunds ?? 0) >= 3 ? 'text-cyan-400' : 'text-slate-400'
              }`}>
                {analysis.solvency.fedFunds != null ? `${analysis.solvency.fedFunds.toFixed(2)}%` : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Above Danger</div>
              <div className="text-xl font-bold text-cyan-400 font-mono">
                +{analysis.solvency.distanceFromDanger.toFixed(1)}x
              </div>
            </div>
          </div>
        )
      case 'inflation':
        return (
          <div className="grid grid-cols-4 gap-2 mb-4">
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">CPI YoY</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis?.inflation?.cpiHeadlineYoyPct ?? 0) > 4 ? 'text-red-400' :
                (analysis?.inflation?.cpiHeadlineYoyPct ?? 0) > 2 ? 'text-amber-400' : 'text-green-400'
              }`}>
                {analysis?.inflation?.cpiHeadlineYoyPct != null ? `${analysis.inflation.cpiHeadlineYoyPct.toFixed(1)}%` : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Core YoY</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis?.inflation?.cpiCoreYoyPct ?? 0) > 4 ? 'text-red-400' :
                (analysis?.inflation?.cpiCoreYoyPct ?? 0) > 2 ? 'text-amber-400' : 'text-green-400'
              }`}>
                {analysis?.inflation?.cpiCoreYoyPct != null ? `${analysis.inflation.cpiCoreYoyPct.toFixed(1)}%` : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">10Y Breakeven</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis?.inflation?.inflationExpectations10y ?? 0) > 3 ? 'text-amber-400' :
                (analysis?.inflation?.inflationExpectations10y ?? 0) >= 2 ? 'text-green-400' : 'text-slate-400'
              }`}>
                {analysis?.inflation?.inflationExpectations10y != null ? `${analysis.inflation.inflationExpectations10y.toFixed(2)}%` : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">V/U Ratio</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) > 1.2 ? 'text-amber-400' :
                (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) >= 0.8 ? 'text-green-400' : 'text-slate-400'
              }`}>
                {analysis?.laborTightness?.vacancyUnemploymentRatio != null ? analysis.laborTightness.vacancyUnemploymentRatio.toFixed(2) : '--'}
              </div>
            </div>
          </div>
        )
      case 'labor':
        return (
          <div className="grid grid-cols-4 gap-2 mb-4">
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">V/U Ratio</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) > 1.2 ? 'text-amber-400' :
                (analysis?.laborTightness?.vacancyUnemploymentRatio ?? 0) >= 0.8 ? 'text-green-400' : 'text-slate-400'
              }`}>
                {analysis?.laborTightness?.vacancyUnemploymentRatio != null ? analysis.laborTightness.vacancyUnemploymentRatio.toFixed(2) : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Job Openings</div>
              <div className="text-xl font-bold text-cyan-400 font-mono">
                {analysis?.laborTightness?.jobOpenings != null ? `${(analysis.laborTightness.jobOpenings / 1000).toFixed(1)}M` : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">Unemployed</div>
              <div className="text-xl font-bold text-amber-400 font-mono">
                {analysis?.laborTightness?.unemployed != null ? `${(analysis.laborTightness.unemployed / 1000).toFixed(1)}M` : '--'}
              </div>
            </div>
            <div className="bg-slate-800/50 rounded-md p-2 text-center">
              <div className="text-[10px] font-medium text-slate-200 uppercase tracking-wide mb-0.5">U3 Rate</div>
              <div className={`text-xl font-bold font-mono ${
                (analysis?.laborTightness?.unemploymentRate ?? 5) < 4 ? 'text-green-400' :
                (analysis?.laborTightness?.unemploymentRate ?? 5) < 6 ? 'text-amber-400' : 'text-red-400'
              }`}>
                {analysis?.laborTightness?.unemploymentRate != null ? `${analysis.laborTightness.unemploymentRate.toFixed(1)}%` : '--'}
              </div>
            </div>
          </div>
        )
      default:
        return null
    }
  }

  return (
    <div className="fixed top-[64px] md:top-[72px] left-0 right-0 bottom-0 z-50 bg-slate-950 flex flex-col shadow-2xl">
      {/* Header */}
      <div className="flex-shrink-0 bg-slate-900 border-b border-slate-800 px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <h2 className={`text-2xl font-bold ${getChartColor()}`}>{getChartTitle()}</h2>
          {getStatusBadge()}
        </div>
        <button
          onClick={onClose}
          className="px-4 py-2 bg-slate-700 hover:bg-slate-600 text-slate-200 rounded-lg transition-colors flex items-center gap-2"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
          Close (ESC)
        </button>
      </div>

      {/* KPI Cards */}
      <div className="flex-shrink-0 px-6 pt-4">
        {renderKPICards()}
      </div>

      {/* Chart Container */}
      <div className="flex-1 p-6 overflow-hidden">
        {chartType === 'productivity' && analysis?.productivityHistory && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={analysis.productivityHistory} margin={{ top: 20, right: 40, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} />
                <YAxis yAxisId="left" stroke="#f59e0b" tick={{ fill: '#f59e0b', fontSize: 12 }} domain={[75, 90]} />
                <YAxis yAxisId="right" orientation="right" stroke="#3b82f6" tick={{ fill: '#3b82f6', fontSize: 12 }} domain={[-5, 5]} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '14px' }}
                  labelFormatter={(label) => `${label}`}
                  formatter={(value: number, name: string) => {
                    const labels: Record<string, string> = {
                      primeAgeParticipation: 'Prime-Age LFPR',
                      outputGapPct: 'Output Gap',
                      realGdp: 'Real GDP',
                      potentialGdp: 'Potential GDP',
                    }
                    if (name === 'primeAgeParticipation') {
                      return [`${value?.toFixed(1)}%`, labels[name]]
                    }
                    if (name === 'outputGapPct') {
                      return [`${value > 0 ? '+' : ''}${value?.toFixed(2)}%`, labels[name]]
                    }
                    return [`${value?.toFixed(2)}`, labels[name] || name]
                  }}
                />
                <ReferenceLine yAxisId="right" y={0} stroke="#64748b" strokeDasharray="3 3" label={{ value: '0% Gap', fill: '#94a3b8', fontSize: 14, fontWeight: 'bold', position: 'insideTopRight' }} />
                <Line yAxisId="left" type="monotone" dataKey="primeAgeParticipation" stroke={COLORS.productivity} dot={false} strokeWidth={3} name="primeAgeParticipation" />
                <Area yAxisId="right" type="monotone" dataKey="outputGapPct" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.2} name="outputGapPct" />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartType === 'assetIntegrity' && analysis?.assetIntegrityHistory && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={analysis.assetIntegrityHistory} margin={{ top: 20, right: 40, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} />
                <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} domain={[0.5, 2.5]} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '14px' }}
                  labelFormatter={(label) => `${label}`}
                  formatter={(value: number, name: string) => {
                    const labels: Record<string, string> = {
                      tobinsQ: "Tobin's Q",
                      marketValue: 'Market Value',
                      replacementCost: 'Replacement Cost',
                    }
                    if (name === 'tobinsQ') {
                      return [`${value?.toFixed(2)}`, labels[name]]
                    }
                    return [`$${value?.toFixed(1)}T`, labels[name] || name]
                  }}
                />
                <ReferenceArea y1={1.5} y2={2.5} fill="#ef4444" fillOpacity={0.15} stroke="none" />
                <ReferenceArea y1={1.2} y2={1.5} fill="#f97316" fillOpacity={0.15} stroke="none" />
                <ReferenceArea y1={1.0} y2={1.2} fill="#22c55e" fillOpacity={0.15} stroke="none" />
                <ReferenceArea y1={0.5} y2={1.0} fill="#10b981" fillOpacity={0.15} stroke="none" />
                <ReferenceLine y={2.0} stroke="transparent" label={{ value: 'Bubble Zone (>1.5)', fill: '#ef4444', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <ReferenceLine y={1.35} stroke="transparent" label={{ value: 'Elevated (1.2-1.5)', fill: '#f97316', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <ReferenceLine y={1.1} stroke="transparent" label={{ value: 'Fair Value (1.0-1.2)', fill: '#22c55e', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <ReferenceLine y={0.75} stroke="transparent" label={{ value: 'Undervalued (<1.0)', fill: '#10b981', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <Area type="monotone" dataKey="tobinsQ" stroke={COLORS.assetIntegrity} fill={COLORS.assetIntegrity} fillOpacity={0.3} name="tobinsQ" strokeWidth={3} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartType === 'liquidity' && analysis?.liquidityHistory && liquidityDataWithIndex.length > 0 && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={liquidityDataWithIndex}
                margin={{ top: 20, right: 40, left: 20, bottom: 20 }}
              >
                <defs>
                  <linearGradient id="netLiquidityGradientFullscreen" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.4}/>
                    <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.05}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} vertical={false} />
                <XAxis 
                  dataKey="date" 
                  tick={{ fill: '#64748b', fontSize: 12 }}
                  tickFormatter={(d) => { const dt = new Date(d); return `${dt.getMonth() + 1}/${String(dt.getFullYear()).slice(-2)}`; }}
                />
                <YAxis 
                  yAxisId="left"
                  tick={{ fill: '#3b82f6', fontSize: 12 }}
                  domain={['auto', 'auto']}
                  tickFormatter={(v) => `$${v}T`}
                  width={60}
                />
                <YAxis 
                  yAxisId="right"
                  orientation="right"
                  tick={{ fill: '#22c55e', fontSize: 12 }}
                  domain={[-10, 30]}
                  tickFormatter={(v) => `${v}%`}
                  width={50}
                />
                <YAxis 
                  yAxisId="regime"
                  orientation="right"
                  tick={{ fill: '#94a3b8', fontSize: 11 }}
                  domain={[0, 100]}
                  tickFormatter={(v) => `${v}`}
                  width={40}
                  hide={true}
                />
                <Tooltip
                  contentStyle={{ 
                    backgroundColor: '#1e293b', 
                    border: '1px solid #334155',
                    borderRadius: '8px',
                    fontSize: '14px'
                  }}
                  formatter={(value: number, name: string) => {
                    const labels: Record<string, string> = {
                      netLiquidity: 'Net Liquidity',
                      m2YoyPct: 'M2 YoY',
                      liquidityRegimeIndex: 'Liquidity Regime Index',
                    }
                    if (name === 'm2YoyPct') {
                      return [`${value?.toFixed(1) ?? '--'}%`, labels[name]]
                    }
                    if (name === 'liquidityRegimeIndex') {
                      const zone = value !== null ? getLiquidityRegimeZone(value) : null
                      return [`${value?.toFixed(0) ?? '--'} (${zone?.name ?? 'Unknown'})`, labels[name]]
                    }
                    return [`$${value?.toFixed(2) ?? '--'}T`, labels[name] || name]
                  }}
                  labelFormatter={(label) => new Date(label).toLocaleDateString()}
                />
                <ReferenceArea yAxisId="regime" y1={80} y2={100} fill="#06b6d4" fillOpacity={0.2} stroke="none" />
                <ReferenceArea yAxisId="regime" y1={60} y2={80} fill="#22c55e" fillOpacity={0.2} stroke="none" />
                <ReferenceArea yAxisId="regime" y1={40} y2={60} fill="#fbbf24" fillOpacity={0.2} stroke="none" />
                <ReferenceArea yAxisId="regime" y1={20} y2={40} fill="#f97316" fillOpacity={0.2} stroke="none" />
                <ReferenceArea yAxisId="regime" y1={0} y2={20} fill="#ef4444" fillOpacity={0.2} stroke="none" />
                
                {/* Regime zone labels */}
                <ReferenceLine yAxisId="regime" y={90} stroke="transparent" label={{ value: 'Flood (80-100)', fill: '#06b6d4', fontSize: 12, fontWeight: 'bold', position: 'insideRight' }} />
                <ReferenceLine yAxisId="regime" y={70} stroke="transparent" label={{ value: 'Ample (60-80)', fill: '#22c55e', fontSize: 12, fontWeight: 'bold', position: 'insideRight' }} />
                <ReferenceLine yAxisId="regime" y={50} stroke="transparent" label={{ value: 'Adequate (40-60)', fill: '#fbbf24', fontSize: 12, fontWeight: 'bold', position: 'insideRight' }} />
                <ReferenceLine yAxisId="regime" y={30} stroke="transparent" label={{ value: 'Tightening (20-40)', fill: '#f97316', fontSize: 12, fontWeight: 'bold', position: 'insideRight' }} />
                <ReferenceLine yAxisId="regime" y={10} stroke="transparent" label={{ value: 'Crisis (0-20)', fill: '#ef4444', fontSize: 12, fontWeight: 'bold', position: 'insideRight' }} />
                
                <Area
                  yAxisId="left"
                  type="monotone"
                  dataKey="netLiquidity"
                  stroke="#3b82f6"
                  strokeWidth={3}
                  fill="url(#netLiquidityGradientFullscreen)"
                  name="netLiquidity"
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="m2YoyPct"
                  stroke="#22c55e"
                  strokeWidth={3}
                  dot={false}
                  name="m2YoyPct"
                  connectNulls
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartType === 'solvency' && analysis?.solvencyHistory && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={analysis.solvencyHistory} margin={{ top: 20, right: 40, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} />
                <YAxis yAxisId="left" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} domain={[4, 10]} />
                <YAxis yAxisId="right" orientation="right" stroke="#ef4444" tick={{ fill: '#ef4444', fontSize: 12 }} domain={[0, 8]} tickFormatter={(v) => `${v}%`} width={45} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '14px' }}
                  labelFormatter={(label) => `${label}`}
                  formatter={(value: number, name: string) => {
                    const labels: Record<string, string> = {
                      householdEquityRatio: 'Equity Ratio',
                      householdNetWorth: 'Net Worth',
                      householdDebt: 'Household Debt',
                      fedFunds: 'Fed Funds',
                    }
                    if (name === 'fedFunds') return [value != null ? `${value.toFixed(2)}%` : '--', labels[name]]
                    return [`${value?.toFixed(2)}x`, labels[name] || name]
                  }}
                />
                <ReferenceArea yAxisId="left" y1={9} y2={10} fill="#10b981" fillOpacity={0.15} stroke="none" />
                <ReferenceArea yAxisId="left" y1={7} y2={9} fill="#22c55e" fillOpacity={0.15} stroke="none" />
                <ReferenceArea yAxisId="left" y1={5} y2={7} fill="#fbbf24" fillOpacity={0.15} stroke="none" />
                <ReferenceArea yAxisId="left" y1={4} y2={5} fill="#ef4444" fillOpacity={0.15} stroke="none" />
                <ReferenceLine yAxisId="left" y={10.5} stroke="transparent" label={{ value: 'Fortress (≥9x)', fill: '#10b981', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <ReferenceLine yAxisId="left" y={8} stroke="transparent" label={{ value: 'Healthy (7-9x)', fill: '#22c55e', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <ReferenceLine yAxisId="left" y={6} stroke="transparent" label={{ value: 'Caution (5-7x)', fill: '#fbbf24', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <ReferenceLine yAxisId="left" y={4.5} stroke="transparent" label={{ value: 'Danger Zone (<5x)', fill: '#ef4444', fontSize: 12, fontWeight: 'bold', position: 'insideLeft' }} />
                <Area yAxisId="left" type="monotone" dataKey="householdEquityRatio" stroke={COLORS.solvency} fill={COLORS.solvency} fillOpacity={0.3} name="householdEquityRatio" strokeWidth={3} />
                <Line yAxisId="right" type="monotone" dataKey="fedFunds" stroke="#ef4444" strokeWidth={3} dot={false} name="fedFunds" connectNulls />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartType === 'inflation' && analysis?.inflationHistory && analysis.inflationHistory.length > 0 && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={analysis.inflationHistory} margin={{ top: 20, right: 40, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} />
                <YAxis stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} domain={[0, 10]} tickFormatter={(v) => `${v}%`} width={45} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '14px' }}
                  labelFormatter={(label) => new Date(label).toLocaleDateString()}
                  formatter={(value, name: string) => {
                    const labels: Record<string, string> = { cpiHeadlineYoyPct: 'CPI YoY', cpiCoreYoyPct: 'Core CPI YoY', inflationExpectations10y: '10Y Breakeven' }
                    const num = typeof value === 'number' ? value : null
                    return [num != null ? `${num.toFixed(1)}%` : '--', labels[name] || name]
                  }}
                />
                <Line type="monotone" dataKey="cpiHeadlineYoyPct" stroke="#ef4444" strokeWidth={3} dot={false} name="cpiHeadlineYoyPct" connectNulls />
                <Line type="monotone" dataKey="cpiCoreYoyPct" stroke="#f97316" strokeWidth={3} dot={false} name="cpiCoreYoyPct" connectNulls />
                <Line type="monotone" dataKey="inflationExpectations10y" stroke="#eab308" strokeWidth={3} strokeDasharray="5 5" dot={false} name="inflationExpectations10y" connectNulls />
                <ReferenceLine y={2} stroke="#22c55e" strokeDasharray="3 3" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartType === 'labor' && analysis?.laborTightnessHistory && analysis.laborTightnessHistory.length > 0 && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={analysis.laborTightnessHistory} margin={{ top: 20, right: 40, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => { const d = new Date(v); return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(-2)}`; }} />
                <YAxis yAxisId="left" stroke="#06b6d4" tick={{ fill: '#06b6d4', fontSize: 12 }} domain={[0, 2.5]} width={40} />
                <YAxis yAxisId="right" orientation="right" stroke="#f97316" tick={{ fill: '#f97316', fontSize: 12 }} domain={[0, 12]} tickFormatter={(v) => `${v}%`} width={40} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '14px' }}
                  labelFormatter={(label) => new Date(label).toLocaleDateString()}
                  formatter={(value: number, name: string) => {
                    const labels: Record<string, string> = { vacancyUnemploymentRatio: 'V/U Ratio', jobOpenings: 'Job Openings', unemployed: 'Unemployed', unemploymentRate: 'U3 Rate' }
                    const num = typeof value === 'number' ? value : (value != null ? Number(value) : null)
                    if (name === 'vacancyUnemploymentRatio') return [num != null ? num.toFixed(2) : '--', labels[name]]
                    if (name === 'jobOpenings' || name === 'unemployed') return [num != null ? `${(num / 1000).toFixed(1)}M` : '--', labels[name]]
                    if (name === 'unemploymentRate') return [num != null ? `${num.toFixed(1)}%` : '--', labels[name]]
                    return [value, labels[name] || name]
                  }}
                />
                <Line yAxisId="left" type="monotone" dataKey="vacancyUnemploymentRatio" stroke="#06b6d4" strokeWidth={3} dot={false} name="vacancyUnemploymentRatio" />
                <Line yAxisId="right" type="monotone" dataKey="unemploymentRate" stroke="#f97316" strokeWidth={3} dot={false} name="unemploymentRate" connectNulls />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  )
}

