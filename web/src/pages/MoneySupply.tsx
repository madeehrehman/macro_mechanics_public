import { useMemo, useState, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import {
  Area,
  Line,
  ComposedChart,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  ReferenceLine,
} from 'recharts'

// Types
interface MoneySupplyKPIs {
  timestamp: string
  m2Current: number
  m2YoyPct: number | null
  m2Velocity: number | null
  liquidityImpulse: number | null
  m2GrowthStatus: string
  netLiquidity: number | null
  moneyMultiplier: number | null
  fedFundsRate: number | null
}

interface ChartDataPoint {
  date: string
  values: Record<string, number>
  metadata?: Record<string, any>
}

interface MoneySupplyAnalysis {
  asOf: string
  kpis: MoneySupplyKPIs
  m2History: ChartDataPoint[]
  m2VelocityHistory: ChartDataPoint[]
  netLiquidityHistory: ChartDataPoint[]
  moneyMultiplierHistory: ChartDataPoint[]
  fedFundsHistory: ChartDataPoint[]
  spyHistory: ChartDataPoint[]
  metadata: Record<string, any>
}

interface MoneySupplySummary {
  timestamp: string
  m2GrowthStatus: string
  liquidityRegime: string
  details: {
    m2YoyPct: number | null
    liquidityImpulse: number | null
    netLiquidity: number | null
    moneyMultiplier: number | null
  }
  warnings: string[]
}

// Color palette
const COLORS = {
  m2: '#22c55e',           // Green for M2
  velocity: '#3b82f6',     // Blue for velocity
  netLiquidity: '#8b5cf6', // Purple for net liquidity
  multiplier: '#f59e0b',   // Amber for multiplier
  fedFunds: '#ef4444',     // Red for Fed funds
  spy: '#10b981',          // Emerald for SPY
  background: '#0f172a',    // Dark slate
  card: '#1e293b',         // Slate card
  text: '#f1f5f9',         // Light text
  // Regime colors (matching chart labels)
  expansion: '#22c55e',    // Green
  hoarding: '#eab308',     // Yellow
  contraction: '#ef4444',  // Red
  tightMoney: '#a855f7',   // Purple
  neutral: '#64748b',      // Gray for neutral
  // Component colors for Net Liquidity chart
  fedBalanceSheet: '#3b82f6',  // Blue
  tga: '#f59e0b',              // Amber
  rrp: '#ec4899',              // Pink
}

// Subcategory to display name mapping
const SUBCATEGORY_NAMES: Record<string, string> = {
  // Hoarding
  qe_crisis_hoarding: 'QE-Driven Crisis Hoarding',
  crisis_hoarding: 'Crisis Hoarding',
  qe_driven_hoarding: 'QE-Driven Hoarding',
  qe_driven_recovery: 'QE-Driven Recovery',
  post_qe_hoarding: 'Post-QE Hoarding',
  strong_hoarding: 'Strong Hoarding',
  extended_hoarding: 'Extended Hoarding',
  moderate_hoarding: 'Moderate Hoarding',
  weak_hoarding: 'Weak Hoarding',
  // Expansion
  true_expansion: 'True Expansion',
  moderate_expansion: 'Moderate Expansion',
  normal_expansion: 'Normal Expansion',
  normal_expansion_range: 'Normal Expansion (5-10%)',
  normalization: 'Normalization (Recovery)',
  weak_expansion: 'Weak Expansion',
  // Contraction
  severe_recession: 'Severe Recession',
  strong_contraction: 'Strong Contraction',
  moderate_contraction: 'Moderate Contraction',
  weak_contraction: 'Weak Contraction',
  extended_contraction: 'Extended Contraction',
  weak_contraction_range: 'Weak Contraction (4-5%)',
  // Tight Money
  quantitative_tightening: 'Quantitative Tightening (QT)',
  strong_tight_money: 'Strong Tight Money',
  moderate_tight_money: 'Moderate Tight Money',
  weak_tight_money: 'Weak Tight Money',
  // Neutral
  neutral: 'Neutral',
}

// Function to get color with gradient based on severity (0.0 to 1.0)
function getRegimeColor(regime: string, severity: number = 0.5): string {
  const baseColors: Record<string, string> = {
    expansion: '#22c55e',    // Green
    hoarding: '#eab308',     // Yellow
    contraction: '#ef4444',  // Red
    tight_money: '#a855f7',  // Purple
    neutral: '#64748b',      // Gray
  }
  
  const baseColor = baseColors[regime] || baseColors.neutral
  
  // Convert hex to RGB
  const hex = baseColor.replace('#', '')
  const r = parseInt(hex.substring(0, 2), 16)
  const g = parseInt(hex.substring(2, 4), 16)
  const b = parseInt(hex.substring(4, 6), 16)
  
  // Create gradient: higher severity = darker/more intense
  // For light colors (yellow), we darken; for dark colors, we lighten slightly
  const intensity = 0.3 + (severity * 0.7) // Range: 0.3 to 1.0
  
  const newR = Math.round(r * intensity)
  const newG = Math.round(g * intensity)
  const newB = Math.round(b * intensity)
  
  return `rgb(${newR}, ${newG}, ${newB})`
}

export default function MoneySupply() {
  const [selectedRegime, setSelectedRegime] = useState<string | null>(null)
  const [showMultiplierModal, setShowMultiplierModal] = useState(false)
  const [showLiquidityImpulseModal, setShowLiquidityImpulseModal] = useState(false)
  // State for active chart (like WealthEffect)
  const [activeChart, setActiveChart] = useState<'panel1' | 'panel2' | 'panel3'>('panel1')

  // Fetch analysis data (cached - no refetching on focus/navigation)
  const { data: analysis, isLoading: analysisLoading, error: analysisError } = useQuery({
    queryKey: ['money-supply-analysis'],
    queryFn: async () => {
      const response = await axios.get<MoneySupplyAnalysis>('/api/money-supply/analysis')
      return response.data
    },
    staleTime: 30 * 60 * 1000, // Data is fresh for 30 minutes
    refetchInterval: false,
    refetchOnWindowFocus: false,
  })

  // Fetch summary data (cached)
  const { data: summary } = useQuery({
    queryKey: ['money-supply-summary'],
    queryFn: async () => {
      const response = await axios.get<MoneySupplySummary>('/api/money-supply/summary')
      return response.data
    },
    staleTime: 30 * 60 * 1000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
  })

  // Historical events for reference lines
  const historicalEvents = [
    { date: "2008-09-15", event: "Lehman Collapse", type: "crisis" },
    { date: "2008-11-25", event: "QE1 Start", type: "qe" },
    { date: "2010-11-03", event: "QE2 Start", type: "qe" },
    { date: "2012-09-13", event: "QE3 Start", type: "qe" },
    { date: "2020-03-15", event: "COVID-19 Fed Response", type: "crisis" },
    { date: "2020-03-23", event: "Unlimited QE", type: "qe" },
    { date: "2022-03-16", event: "Fed Rate Hikes Begin", type: "policy" },
    { date: "2023-03-10", event: "SVB Crisis", type: "crisis" },
  ]

  // Prepare chart data with enhancements
  const panel1Data = useMemo(() => {
    if (!analysis?.m2History || !analysis?.m2VelocityHistory) return []
    
    // Merge M2 and Velocity data on date, including metadata
    const m2Map = new Map(analysis.m2History.map(p => [p.date, {
      value: p.values.m2_trillions ?? null,
      realGdp: p.values.real_gdp_trillions ?? null,
      m2Real: p.values.m2_real_trillions ?? null,
      metadata: p.metadata || {}
    }]))
    const velocityMap = new Map(analysis.m2VelocityHistory.map(p => [p.date, {
      value: p.values.velocity ?? null,
      metadata: p.metadata || {}
    }]))
    
    const dates = new Set([...m2Map.keys(), ...velocityMap.keys()])
    return Array.from(dates)
      .sort()
      .map(date => {
        const m2Data = m2Map.get(date) || { value: null, realGdp: null, m2Real: null, metadata: {} }
        const velocityData = velocityMap.get(date) || { value: null, metadata: {} }
        // Use metadata from either source (they should be the same)
        const metadata = (m2Data.metadata || velocityData.metadata || {}) as Record<string, any>
        
        return {
          date,
          m2: m2Data.value,
          velocity: velocityData.value,
          realGdp: m2Data.realGdp,
          m2Real: m2Data.m2Real,
          gdpProxy: metadata.gdp_proxy ?? null,
          regime: metadata.regime ?? 'neutral',
          regimeSubcategory: metadata.regime_subcategory ?? 'neutral',
          regimeSeverity: metadata.regime_severity ?? 0.0,
          divergence: metadata.divergence ?? null,
          divergenceAlert: metadata.divergence_alert ?? false,
          divergenceValue: metadata.divergence ?? null,
          event: metadata.event ?? null,
        }
      })
      .filter(d => d.m2 !== null || d.velocity !== null)
  }, [analysis])

  // Debug: Log Real GDP data availability
  useEffect(() => {
    if (panel1Data.length > 0) {
      const realGdpPoints = panel1Data.filter(d => {
        const val = d.realGdp
        return val !== null && val !== undefined && !isNaN(Number(val)) && Number(val) > 0
      })
      console.log(`[Money Supply] Real GDP data: ${realGdpPoints.length} of ${panel1Data.length} points have Real GDP`)
      if (realGdpPoints.length > 0) {
        console.log(`[Money Supply] Real GDP sample values:`, realGdpPoints.slice(0, 5).map(d => ({ date: d.date, realGdp: d.realGdp })))
      } else {
        console.warn(`[Money Supply] No Real GDP data found. Please refresh money supply data via POST /api/money-supply/refresh`)
      }
    }
  }, [panel1Data])

  const panel2Data = useMemo(() => {
    if (!analysis?.netLiquidityHistory) return []
    
    // Net liquidity history now includes SPY data in metadata
    return analysis.netLiquidityHistory
      .map(point => {
        const metadata = point.metadata || {}
        const netLiqBillions = point.values.net_liquidity ?? point.values.netLiquidity ?? null
        return {
          date: point.date,
          netLiquidity: netLiqBillions !== null ? netLiqBillions / 1000 : null, // Convert to trillions for display
          netLiquidityBillions: netLiqBillions, // Keep original for tooltip
          spy: point.values.spy_price ?? point.values.spyPrice ?? null,
          // Component values (in trillions)
          fedBalanceSheet: point.values.fed_balance_sheet ? point.values.fed_balance_sheet / 1000 : null,
          tga: point.values.tga ? point.values.tga / 1000 : null,
          rrp: point.values.rrp ? point.values.rrp / 1000 : null,
          regime: metadata.regime ?? 'neutral',
          regimeSubcategory: metadata.regime_subcategory ?? 'neutral',
          regimeSeverity: metadata.regime_severity ?? 0.0,
          correlation: metadata.correlation ?? null,
          divergence: metadata.divergence ?? null,
          divergenceAlert: metadata.divergence_alert ?? false,
          event: metadata.event ?? null,
        }
      })
      .filter(d => d.netLiquidity !== null || d.spy !== null)
  }, [analysis])

  const panel3Data = useMemo(() => {
    if (!analysis?.moneyMultiplierHistory || !analysis?.fedFundsHistory) return []
    
    const multiplierMap = new Map(analysis.moneyMultiplierHistory.map(p => [p.date, { 
      value: p.values.multiplier ?? null, 
      liquidityImpulse: p.values.liquidity_impulse ?? null,
      metadata: p.metadata || {} 
    }]))
    const fedFundsMap = new Map(analysis.fedFundsHistory.map(p => {
      let value = p.values.fed_funds_rate ?? p.values.fedFundsRate ?? null
      // Fed Funds Rate from FRED is already in percentage format (e.g., 5.25 for 5.25%)
      // If value is > 100, it might be in basis points, so divide by 100
      if (value !== null && value > 100) {
        value = value / 100
      }
      return [p.date, value]
    }))
    
    const dates = new Set([...multiplierMap.keys(), ...fedFundsMap.keys()])
    const data = Array.from(dates)
      .sort()
      .map(date => {
        const multiplierData = multiplierMap.get(date) || { value: null, liquidityImpulse: null, metadata: {} }
        const metadata = (multiplierData.metadata || {}) as Record<string, any>
        return {
          date,
          multiplier: multiplierData.value,
          fedFunds: fedFundsMap.get(date) ?? null,
          liquidityImpulse: multiplierData.liquidityImpulse,
          regime: metadata.regime ?? 'neutral',
          regimeSubcategory: metadata.regime_subcategory ?? 'neutral',
          regimeSeverity: metadata.regime_severity ?? 0.0,
          event: metadata.event ?? null,
        }
      })
      .filter(d => d.multiplier !== null || d.fedFunds !== null)
    
    return data
  }, [analysis])

  // Calculate Money Multiplier domain for better visibility (optimized for left axis)
  const multiplierDomain = useMemo(() => {
    const multipliers = panel3Data.map(d => d.multiplier).filter((v): v is number => v !== null)
    if (multipliers.length === 0) return ['auto', 'auto']
    const min = Math.min(...multipliers)
    const max = Math.max(...multipliers)
    // Round to nice numbers (0.1 increments) and add small padding
    const roundedMin = Math.floor(min * 10) / 10
    const roundedMax = Math.ceil(max * 10) / 10
    return [Math.max(0, roundedMin - 0.1), roundedMax + 0.1]
  }, [panel3Data])

  // Calculate Liquidity Impulse domain for better visibility (separate from Money Multiplier)
  const liquidityImpulseDomain = useMemo(() => {
    const impulses = panel3Data.map(d => d.liquidityImpulse).filter((v): v is number => v !== null)
    if (impulses.length === 0) return ['auto', 'auto']
    const min = Math.min(...impulses)
    const max = Math.max(...impulses)
    // Add padding for better visibility (10% padding on each side)
    const range = max - min
    const padding = range * 0.1
    return [min - padding, max + padding]
  }, [panel3Data])

  if (analysisLoading) {
    return (
      <div className="min-h-screen bg-slate-950 text-white p-8">
        <div className="flex items-center justify-center h-screen">
          <div className="text-xl">Loading liquidity dynamics data...</div>
        </div>
      </div>
    )
  }

  if (analysisError) {
    return (
      <div className="min-h-screen bg-slate-950 text-white p-8">
        <div className="flex flex-col items-center justify-center h-screen space-y-4">
          <div className="text-xl text-red-400">Error loading data.</div>
          <div className="text-slate-400 text-sm">
            Data is fetched automatically at application startup.
          </div>
        </div>
      </div>
    )
  }

  if (!analysis) {
    return null
  }

  const { kpis } = analysis

  return (
    <div className="h-full bg-slate-950 text-white w-full flex flex-col overflow-hidden">
      {/* Main Content Area with Side Panel */}
      <div className="flex-1 flex overflow-hidden">
        {/* Dashboard Content */}
        <main className="flex-1 px-2 md:px-4 py-2 md:py-3 overflow-hidden transition-all duration-300">
          <div className="max-w-[2400px] mx-auto h-full flex flex-col overflow-hidden">
            {/* Chart Tabs Row - Matching WealthEffect layout */}
            <div className="flex items-center justify-end gap-4 flex-shrink-0 mb-2">
              {/* Chart Tabs */}
              <div className="flex gap-1.5">
                {[
                  { id: 'panel1', label: 'M2 & Velocity', desc: 'Money Supply & Circulation' },
                  { id: 'panel2', label: 'Net Liquidity', desc: 'Fed Assets - TGA - RRP' },
                  { id: 'panel3', label: 'Money Multiplier', desc: 'M2 / Monetary Base' },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    onClick={() => setActiveChart(tab.id as 'panel1' | 'panel2' | 'panel3')}
                    className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
                      activeChart === tab.id
                        ? 'bg-amber-600 text-white'
                        : 'bg-slate-800 text-slate-400 hover:bg-slate-700 hover:text-slate-300'
                    }`}
                  >
                    <div className="text-sm 2xl:text-base font-semibold">{tab.label}</div>
                    <div className="text-xs opacity-70">{tab.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            {/* Chart Container - Single dedicated panel like WealthEffect */}
            <div className="flex-1 bg-slate-900/50 rounded-xl border border-slate-800 p-4 overflow-hidden">
              {/* Chart 1: M2 vs M2 Velocity */}
              {activeChart === 'panel1' && (
                <div className="flex gap-4 h-full">
                  {/* Main Chart Area */}
                  <div className="flex-1 flex flex-col min-w-0">
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-2">
                        <h2 className="text-xl 2xl:text-2xl font-semibold text-slate-200">M2 Money Stock vs M2 Velocity</h2>
                      </div>
                      <div className="flex items-center gap-4">
                  {/* Metrics */}
                  <div className="flex items-center gap-3 text-sm">
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-500">M2:</span>
                      <span className="text-green-400 font-mono font-bold">${kpis.m2Current.toFixed(2)}T</span>
                    </div>
                    {kpis.m2YoyPct !== null && (
                      <div className="flex items-center gap-1.5">
                        <span className="text-slate-500">YoY:</span>
                        <span className={`font-mono font-bold ${kpis.m2YoyPct >= 2 && kpis.m2YoyPct <= 5 ? 'text-green-400' : 'text-amber-400'}`}>
                          {kpis.m2YoyPct.toFixed(2)}%
                        </span>
                      </div>
                    )}
                    {kpis.m2Velocity !== null && (
                      <div className="flex items-center gap-1.5">
                        <span className="text-slate-500">Velocity:</span>
                        <span className="text-blue-400 font-mono font-bold">{kpis.m2Velocity.toFixed(2)}</span>
                      </div>
                    )}
                  </div>
                  {/* Regime Filters */}
                  <div className="flex gap-2 text-xs">
                    <button
                      onClick={() => setSelectedRegime('expansion')}
                      className="flex items-center gap-1.5 hover:opacity-80 transition-opacity cursor-pointer px-2 py-1 rounded bg-slate-800/50"
                      title="Click to see Expansion sub-categories"
                    >
                      <div className="w-2 h-2 rounded" style={{ background: '#22c55e' }}></div>
                      <span className="text-green-400">Expansion</span>
                    </button>
                    <button
                      onClick={() => setSelectedRegime('hoarding')}
                      className="flex items-center gap-1.5 hover:opacity-80 transition-opacity cursor-pointer px-2 py-1 rounded bg-slate-800/50"
                      title="Click to see Hoarding sub-categories"
                    >
                      <div className="w-2 h-2 rounded" style={{ background: '#eab308' }}></div>
                      <span className="text-yellow-400">Hoarding</span>
                    </button>
                    <button
                      onClick={() => setSelectedRegime('contraction')}
                      className="flex items-center gap-1.5 hover:opacity-80 transition-opacity cursor-pointer px-2 py-1 rounded bg-slate-800/50"
                      title="Click to see Contraction sub-categories"
                    >
                      <div className="w-2 h-2 rounded" style={{ background: '#ef4444' }}></div>
                      <span className="text-red-400">Contraction</span>
                    </button>
                    <button
                      onClick={() => setSelectedRegime('tight_money')}
                      className="flex items-center gap-1.5 hover:opacity-80 transition-opacity cursor-pointer px-2 py-1 rounded bg-slate-800/50"
                      title="Click to see Tight Money sub-categories"
                    >
                      <div className="w-2 h-2 rounded" style={{ background: '#a855f7' }}></div>
                      <span className="text-purple-400">Tight Money</span>
                    </button>
                  </div>
                      </div>
                    </div>
                    {/* Chart fills remaining space */}
              <div className="flex-1 min-h-[150px]">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={panel1Data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis 
                  dataKey="date" 
                  stroke="#9ca3af"
                  tick={{ fill: '#9ca3af', fontSize: 11 }}
                  tickFormatter={(value) => {
                    const date = new Date(value)
                    return `${date.getMonth() + 1}/${date.getFullYear().toString().slice(-2)}`
                  }}
                />
                <YAxis 
                  yAxisId="left" 
                  stroke={COLORS.m2} 
                  label={{ value: 'M2 (Trillions $)', angle: -90, position: 'insideLeft', fill: COLORS.m2 }} 
                />
                <YAxis 
                  yAxisId="right" 
                  orientation="right" 
                  stroke={COLORS.velocity} 
                  label={{ value: 'M2 Velocity', angle: 90, position: 'insideRight', fill: COLORS.velocity }} 
                />
                <Tooltip 
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569' }}
                  formatter={(value: any, name: string) => {
                    if (name === 'GDP Proxy' || name.includes('GDP Proxy')) {
                      return [`$${Number(value).toFixed(2)}T`, 'GDP Proxy (M2 × Velocity)']
                    }
                    if (name.includes('Real GDP')) {
                      return [`$${Number(value).toFixed(2)}T`, 'Real GDP (Chained 2017 $, Trillions)']
                    }
                    if (name.includes('M2 Real') || name.includes('Inflation-Adjusted')) {
                      return [`$${Number(value).toFixed(2)}T`, 'M2 Real (Inflation-Adjusted)']
                    }
                    if (name.includes('M2') && !name.includes('Real')) {
                      return [`$${Number(value).toFixed(2)}T`, name]
                    }
                    if (name.includes('Velocity')) {
                      return [value?.toFixed(2) ?? 'N/A', name]
                    }
                    return [value, name]
                  }}
                  labelFormatter={(label) => {
                    const dataPoint = panel1Data.find(d => d.date === label)
                    const parts = [label]
                    // Removed GDP Proxy, Real GDP, and M2 Real from header since they're shown in tooltip rows
                    if (dataPoint?.regime && dataPoint.regime !== 'neutral') {
                      const subcategoryName = dataPoint.regimeSubcategory 
                        ? SUBCATEGORY_NAMES[dataPoint.regimeSubcategory] || dataPoint.regimeSubcategory.replace(/_/g, ' ')
                        : dataPoint.regime.replace('_', ' ')
                      const severity = dataPoint.regimeSeverity ?? 0.0
                      const severityLabel = severity >= 0.8 ? ' (Extreme)' : severity >= 0.6 ? ' (High)' : severity >= 0.4 ? ' (Moderate)' : ' (Low)'
                      parts.push(`Regime: ${subcategoryName}${severityLabel}`)
                    }
                    if (dataPoint?.divergenceAlert) {
                      parts.push('⚠️ Divergence Alert')
                    }
                    if (dataPoint?.event) {
                      parts.push(`📅 ${dataPoint.event.event}: ${dataPoint.event.type.toUpperCase()}`)
                    }
                    return parts.join(' • ')
                  }}
                />
                <Legend />
                {/* Historical event reference lines - render directly from event list */}
                {historicalEvents
                  .filter(event => {
                    // Only show events that are within the data range
                    if (panel1Data.length === 0) return false
                    const eventDate = new Date(event.date)
                    const minDate = new Date(panel1Data[0].date)
                    const maxDate = new Date(panel1Data[panel1Data.length - 1].date)
                    return eventDate >= minDate && eventDate <= maxDate
                  })
                  .map((event, idx) => {
                    let strokeColor = '#9ca3af' // default gray
                    if (event.type === 'crisis') strokeColor = '#ef4444' // red
                    else if (event.type === 'qe') strokeColor = '#3b82f6' // blue
                    else if (event.type === 'policy') strokeColor = '#f59e0b' // amber
                    
                    // Find the closest data point to this event date for better alignment
                    const eventDate = new Date(event.date).getTime()
                    const closestDataPoint = panel1Data.reduce((closest, current) => {
                      const currentTime = new Date(current.date).getTime()
                      const closestTime = new Date(closest.date).getTime()
                      return Math.abs(currentTime - eventDate) < Math.abs(closestTime - eventDate) ? current : closest
                    })
                    
                    return (
                      <ReferenceLine
                        key={`event-${idx}-${event.date}`}
                        x={closestDataPoint.date}
                        yAxisId="left"
                        stroke={strokeColor}
                        strokeDasharray="5 5"
                        strokeWidth={2.5}
                        opacity={0.9}
                        label={{ 
                          value: event.event, 
                          position: 'top', 
                          fill: strokeColor, 
                          fontSize: 11,
                          fontWeight: 'bold',
                          offset: 8
                        }}
                      />
                    )
                  })}
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="m2"
                  name="M2 Money Stock (Trillions)"
                  stroke={COLORS.m2}
                  strokeWidth={2}
                  dot={((props: any) => {
                    // Color-code dots based on regime with gradient based on severity
                    if (props?.payload && props.payload.regime) {
                      const regime = props.payload.regime
                      const severity = props.payload.regimeSeverity ?? 0.5
                      // Only show dots for non-neutral regimes
                      if (regime !== 'neutral') {
                        const color = getRegimeColor(regime, severity)
                        return (
                          <circle
                            cx={props.cx}
                            cy={props.cy}
                            r={4}
                            fill={color}
                            stroke={color}
                            strokeWidth={2}
                          />
                        )
                      }
                    }
                    return false
                  }) as any}
                  connectNulls={false}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="velocity"
                  name="M2 Velocity"
                  stroke={COLORS.velocity}
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                />
                {/* GDP Proxy line (scaled to fit on left axis) */}
                {panel1Data.some(d => d.gdpProxy !== null) && (
                  <Line
                    yAxisId="left"
                    type="monotone"
                    dataKey="gdpProxy"
                    name="GDP Proxy (M2 × Velocity, Trillions)"
                    stroke="#a855f7"
                    strokeWidth={1.5}
                    strokeDasharray="3 3"
                    dot={false}
                    connectNulls={false}
                  />
                )}
                {/* Real GDP line - render if any data points have Real GDP */}
                {panel1Data.some(d => {
                  const val = d.realGdp
                  return val !== null && val !== undefined && !isNaN(Number(val)) && Number(val) > 0
                }) && (
                  <Line
                    yAxisId="left"
                    type="monotone"
                    dataKey="realGdp"
                    name="Real GDP (Chained 2017 $, Trillions)"
                    stroke="#10b981"
                    strokeWidth={2}
                    strokeDasharray="5 5"
                    dot={false}
                    connectNulls={false}
                  />
                )}
                {/* Inflation-adjusted M2 line */}
                {panel1Data.some(d => d.m2Real !== null) && (
                  <Line
                    yAxisId="left"
                    type="monotone"
                    dataKey="m2Real"
                    name="M2 Real (Inflation-Adjusted, Trillions)"
                    stroke="#f59e0b"
                    strokeWidth={2}
                    strokeDasharray="5 5"
                    dot={false}
                    connectNulls={false}
                  />
                )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
          )}

              {/* Chart 2: Net Liquidity vs S&P 500 */}
              {activeChart === 'panel2' && (
                <div className="flex gap-4 h-full">
                  {/* Main Chart Area */}
                  <div className="flex-1 flex flex-col min-w-0">
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-2">
                        <h2 className="text-xl 2xl:text-2xl font-semibold text-slate-200">Net Liquidity vs S&P 500</h2>
                        <button
                          onClick={() => setShowLiquidityImpulseModal(true)}
                          className="text-blue-400 hover:text-blue-300 transition-colors"
                          title="Learn about Liquidity Impulse"
                        >
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                          </svg>
                        </button>
                      </div>
                <div className="flex items-center gap-4 text-sm">
                  {kpis.netLiquidity !== null && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-500">Net Liquidity:</span>
                      <span className="text-purple-400 font-mono font-bold">${(kpis.netLiquidity / 1000).toFixed(2)}T</span>
                    </div>
                  )}
                  {panel2Data.length > 0 && panel2Data[panel2Data.length - 1]?.spy !== null && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-500">SPY:</span>
                      <span className="text-emerald-400 font-mono font-bold">${panel2Data[panel2Data.length - 1].spy.toFixed(2)}</span>
                    </div>
                  )}
                  {kpis.liquidityImpulse !== null && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-500">Liq Impulse:</span>
                      <span className={`font-mono font-bold ${kpis.liquidityImpulse > 0 ? 'text-green-400' : 'text-red-400'}`}>
                        {kpis.liquidityImpulse.toFixed(2)}%
                      </span>
                    </div>
                  )}
                </div>
              </div>
              {/* Chart fills remaining space */}
              <div className="flex-1 min-h-[150px]">
                <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={panel2Data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="date" stroke="#9ca3af" />
                <YAxis yAxisId="left" stroke={COLORS.netLiquidity} label={{ value: 'Net Liquidity & Components (Trillions $)', angle: -90, position: 'insideLeft', fill: COLORS.netLiquidity }} />
                <YAxis yAxisId="right" orientation="right" stroke={COLORS.spy} label={{ value: 'S&P 500 (SPY)', angle: 90, position: 'insideRight', fill: COLORS.spy }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569' }}
                  formatter={(value: any, name: string) => {
                    if (name === 'Net Liquidity') {
                      // Value is already in trillions, show both T and B
                      const trillions = Number(value)
                      const billions = trillions * 1000
                      return [`$${trillions.toFixed(2)}T (${billions.toFixed(0)}B)`, name]
                    }
                    if (name === 'Fed Balance Sheet (WALCL)' || name === 'Treasury General Account (TGA)') {
                      // Component values in trillions
                      const trillions = Number(value)
                      const billions = trillions * 1000
                      return [`$${trillions.toFixed(2)}T (${billions.toFixed(0)}B)`, name]
                    }
                    if (name === 'Reverse Repo (RRP)') {
                      // RRP is very small, show in billions with more precision
                      const trillions = Number(value)
                      const billions = trillions * 1000
                      if (billions < 1) {
                        // If less than 1 billion, show in millions
                        const millions = billions * 1000
                        return [`$${millions.toFixed(0)}M`, name]
                      }
                      return [`$${billions.toFixed(2)}B (${trillions.toFixed(4)}T)`, name]
                    }
                    if (name === 'S&P 500 (SPY)') {
                      return [`$${Number(value).toFixed(2)}`, name]
                    }
                    return [value, name]
                  }}
                  labelFormatter={(label) => {
                    const dataPoint = panel2Data.find(d => d.date === label)
                    if (!dataPoint) return label
                    const parts = [label]
                    if (dataPoint.regime && dataPoint.regime !== 'neutral') {
                      const subcategoryName = dataPoint.regimeSubcategory 
                        ? SUBCATEGORY_NAMES[dataPoint.regimeSubcategory] || dataPoint.regimeSubcategory.replace(/_/g, ' ')
                        : dataPoint.regime.replace('_', ' ')
                      const severity = dataPoint.regimeSeverity ?? 0.0
                      const severityLabel = severity >= 0.8 ? ' (Extreme)' : severity >= 0.6 ? ' (High)' : severity >= 0.4 ? ' (Moderate)' : ' (Low)'
                      parts.push(`Regime: ${subcategoryName}${severityLabel}`)
                    }
                    if (dataPoint?.correlation !== null) {
                      parts.push(`Correlation: ${(dataPoint.correlation * 100).toFixed(1)}%`)
                    }
                    if (dataPoint?.divergenceAlert) {
                      parts.push('⚠️ Divergence Alert')
                    }
                    if (dataPoint?.event) {
                      parts.push(`📅 ${dataPoint.event.event}: ${dataPoint.event.type.toUpperCase()}`)
                    }
                    return parts.join(' • ')
                  }}
                />
                <Legend />
                {/* Historical event reference lines */}
                {historicalEvents
                  .filter(event => {
                    if (panel2Data.length === 0) return false
                    const eventDate = new Date(event.date)
                    const minDate = new Date(panel2Data[0].date)
                    const maxDate = new Date(panel2Data[panel2Data.length - 1].date)
                    return eventDate >= minDate && eventDate <= maxDate
                  })
                  .map((event, idx) => {
                    let strokeColor = '#9ca3af'
                    if (event.type === 'crisis') strokeColor = '#ef4444'
                    else if (event.type === 'qe') strokeColor = '#3b82f6'
                    else if (event.type === 'policy') strokeColor = '#f59e0b'
                    
                    const eventDate = new Date(event.date).getTime()
                    const closestDataPoint = panel2Data.reduce((closest, current) => {
                      const currentTime = new Date(current.date).getTime()
                      const closestTime = new Date(closest.date).getTime()
                      return Math.abs(currentTime - eventDate) < Math.abs(closestTime - eventDate) ? current : closest
                    })
                    
                    return (
                      <ReferenceLine
                        key={`event-${idx}-${event.date}`}
                        x={closestDataPoint.date}
                        yAxisId="left"
                        stroke={strokeColor}
                        strokeDasharray="5 5"
                        strokeWidth={0.75}
                        opacity={0.9}
                        label={{
                          value: event.event,
                          position: 'top',
                          fill: strokeColor,
                          fontSize: 11,
                          offset: 5,
                        }}
                      />
                    )
                  })}
                {/* Net Liquidity - Main line with regime dots */}
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="netLiquidity"
                  name="Net Liquidity"
                  stroke={COLORS.netLiquidity}
                  strokeWidth={3}
                  dot={((props: any) => {
                    // Color-code dots based on regime with gradient based on severity
                    if (props?.payload && props.payload.regime) {
                      const regime = props.payload.regime
                      const severity = props.payload.regimeSeverity ?? 0.5
                      // Only show dots for non-neutral regimes
                      if (regime !== 'neutral') {
                        const color = getRegimeColor(regime, severity)
                        return (
                          <circle
                            cx={props.cx}
                            cy={props.cy}
                            r={4}
                            fill={color}
                            stroke={color}
                            strokeWidth={2}
                          />
                        )
                      }
                    }
                    return false
                  }) as any}
                />
                {/* Fed Balance Sheet (WALCL) - Solid line */}
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="fedBalanceSheet"
                  name="Fed Balance Sheet (WALCL)"
                  stroke={COLORS.fedBalanceSheet}
                  strokeWidth={1.5}
                  dot={false}
                  opacity={0.7}
                />
                {/* Treasury General Account (TGA) - Solid line */}
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="tga"
                  name="Treasury General Account (TGA)"
                  stroke={COLORS.tga}
                  strokeWidth={1.5}
                  dot={false}
                  opacity={0.7}
                />
                {/* Reverse Repo (RRP) - Solid line */}
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="rrp"
                  name="Reverse Repo (RRP)"
                  stroke={COLORS.rrp}
                  strokeWidth={1.5}
                  dot={false}
                  opacity={0.7}
                />
                {/* S&P 500 - Right axis */}
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="spy"
                  name="S&P 500 (SPY)"
                  stroke={COLORS.spy}
                  strokeWidth={2}
                  dot={((props: any) => {
                    // Show divergence alerts as yellow dots
                    if (props?.payload && props.payload.divergenceAlert && props.cx && props.cy) {
                      return (
                        <circle
                          cx={props.cx}
                          cy={props.cy}
                          r={5}
                          fill="#eab308"
                          stroke="#facc15"
                          strokeWidth={2}
                          opacity={0.8}
                        />
                      )
                    }
                    return false
                  }) as any}
                />
                </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
          )}

              {/* Chart 3: Money Multiplier vs Fed Funds Rate */}
              {activeChart === 'panel3' && (
                <div className="flex gap-4 h-full">
                  {/* Main Chart Area */}
                  <div className="flex-1 flex flex-col min-w-0">
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-2">
                        <h2 className="text-xl 2xl:text-2xl font-semibold text-slate-200">Money Multiplier vs Fed Funds Rate</h2>
                        <button
                          onClick={() => setShowMultiplierModal(true)}
                          className="text-amber-400 hover:text-amber-300 transition-colors"
                          title="Learn about Money Multiplier"
                        >
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                          </svg>
                        </button>
                      </div>
                <div className="flex items-center gap-4 text-sm">
                  {kpis.moneyMultiplier !== null && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-500">Multiplier:</span>
                      <span className="text-amber-400 font-mono font-bold">{kpis.moneyMultiplier.toFixed(2)}</span>
                    </div>
                  )}
                  {kpis.fedFundsRate !== null && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-500">Fed Funds:</span>
                      <span className="text-red-400 font-mono font-bold">{kpis.fedFundsRate.toFixed(2)}%</span>
                    </div>
                  )}
                  {kpis.liquidityImpulse !== null && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-500">Liq Impulse:</span>
                      <span className={`font-mono font-bold ${kpis.liquidityImpulse > 0 ? 'text-green-400' : 'text-red-400'}`}>
                        {kpis.liquidityImpulse.toFixed(2)}%
                      </span>
                    </div>
                  )}
                </div>
              </div>
              {/* Chart fills remaining space */}
              <div className="flex-1 min-h-[150px]">
                <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={panel3Data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="date" stroke="#9ca3af" />
                <YAxis 
                  yAxisId="left" 
                  stroke={COLORS.multiplier} 
                  label={{ value: 'Money Multiplier', angle: -90, position: 'insideLeft', fill: COLORS.multiplier }} 
                  domain={multiplierDomain}
                  tick={{ fill: COLORS.multiplier, fontSize: 11 }}
                  tickFormatter={(value) => value.toFixed(1)}
                  width={60}
                />
                <YAxis 
                  yAxisId="right" 
                  orientation="right" 
                  stroke={COLORS.fedFunds} 
                  label={{ value: 'Fed Funds Rate (%)', angle: 90, position: 'insideRight', fill: COLORS.fedFunds }}
                  width={60}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569' }}
                  formatter={(value: any, name: string) => {
                    if (name === 'Money Multiplier (M2 / Monetary Base)') {
                      return [Number(value).toFixed(2), name]
                    }
                    if (name === 'Effective Fed Funds Rate (%)') {
                      return [`${Number(value).toFixed(2)}%`, name]
                    }
                    if (name === 'Liquidity Impulse (%)') {
                      return [`${Number(value).toFixed(2)}%`, `${name} (background reference)`]
                    }
                    return [value, name]
                  }}
                  labelFormatter={(label) => {
                    const dataPoint = panel3Data.find(d => d.date === label)
                    const parts = [label]
                    if (dataPoint?.regime && dataPoint.regime !== 'neutral') {
                      const subcategoryName = dataPoint.regimeSubcategory 
                        ? SUBCATEGORY_NAMES[dataPoint.regimeSubcategory] || dataPoint.regimeSubcategory.replace(/_/g, ' ')
                        : dataPoint.regime.replace('_', ' ')
                      const severity = dataPoint.regimeSeverity ?? 0.0
                      const severityLabel = severity >= 0.8 ? ' (Extreme)' : severity >= 0.6 ? ' (High)' : severity >= 0.4 ? ' (Moderate)' : ' (Low)'
                      parts.push(`Regime: ${subcategoryName}${severityLabel}`)
                    }
                    if (dataPoint?.event) {
                      parts.push(`📅 ${dataPoint.event.event}: ${dataPoint.event.type.toUpperCase()}`)
                    }
                    return parts.join(' • ')
                  }}
                />
                <Legend />
                {/* Historical event reference lines */}
                {historicalEvents
                  .filter(event => {
                    if (panel3Data.length === 0) return false
                    const eventDate = new Date(event.date)
                    const minDate = new Date(panel3Data[0].date)
                    const maxDate = new Date(panel3Data[panel3Data.length - 1].date)
                    return eventDate >= minDate && eventDate <= maxDate
                  })
                  .map((event, idx) => {
                    let strokeColor = '#9ca3af'
                    if (event.type === 'crisis') strokeColor = '#ef4444'
                    else if (event.type === 'qe') strokeColor = '#3b82f6'
                    else if (event.type === 'policy') strokeColor = '#f59e0b'
                    
                    const eventDate = new Date(event.date).getTime()
                    const closestDataPoint = panel3Data.reduce((closest, current) => {
                      const currentTime = new Date(current.date).getTime()
                      const closestTime = new Date(closest.date).getTime()
                      return Math.abs(currentTime - eventDate) < Math.abs(closestTime - eventDate) ? current : closest
                    })
                    
                    return (
                      <ReferenceLine
                        key={`event-${idx}-${event.date}`}
                        x={closestDataPoint.date}
                        yAxisId="left"
                        stroke={strokeColor}
                        strokeDasharray="5 5"
                        strokeWidth={0.75}
                        opacity={0.9}
                        label={{
                          value: event.event,
                          position: 'top',
                          fill: strokeColor,
                          fontSize: 11,
                          offset: 5,
                        }}
                      />
                    )
                  })}
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="multiplier"
                  name="Money Multiplier (M2 / Monetary Base)"
                  stroke={COLORS.multiplier}
                  strokeWidth={2}
                  dot={((props: any) => {
                    // Color-code dots based on regime with gradient based on severity
                    if (props?.payload && props.payload.regime) {
                      const regime = props.payload.regime
                      const severity = props.payload.regimeSeverity ?? 0.5
                      // Only show dots for non-neutral regimes
                      if (regime !== 'neutral') {
                        const color = getRegimeColor(regime, severity)
                        return (
                          <circle
                            cx={props.cx}
                            cy={props.cy}
                            r={4}
                            fill={color}
                            stroke={color}
                            strokeWidth={2}
                          />
                        )
                      }
                    }
                    return false
                  }) as any}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="fedFunds"
                  name="Effective Fed Funds Rate (%)"
                  stroke={COLORS.fedFunds}
                  strokeWidth={2}
                  dot={false}
                />
                {/* Liquidity Impulse as solid line - uses right axis, same width as other lines */}
                {panel3Data.some(d => d.liquidityImpulse !== null) && (
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="liquidityImpulse"
                    name="Liquidity Impulse (%)"
                    stroke={COLORS.netLiquidity}
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                  />
                )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
              )}

            {/* Data Availability Warnings */}
            {analysis.metadata?.warnings && analysis.metadata.warnings.length > 0 && (
              <div className="mt-4 bg-yellow-900/20 border border-yellow-700 rounded-lg p-4">
                <div className="text-yellow-400 font-bold mb-2">⚠️ Data Warnings:</div>
                <ul className="list-disc list-inside space-y-1 text-sm text-yellow-300">
                  {analysis.metadata.warnings.map((warning: string, idx: number) => (
                    <li key={idx}>{warning}</li>
                  ))}
                </ul>
                <p className="mt-2 text-xs text-slate-500">Data is refreshed automatically at application startup.</p>
              </div>
            )}
          </div>
          </div>
        </main>

        {/* Liquidity Impulse Explanation Slide Panel */}
        <div className={`h-full bg-slate-900 border-l border-slate-700 flex flex-col transition-all duration-300 ${showLiquidityImpulseModal ? 'w-[20%] min-w-[320px]' : 'w-0 min-w-0 overflow-hidden'}`}>
          {showLiquidityImpulseModal && (
            <>
              {/* Panel Header */}
              <div className="flex-shrink-0 border-b border-slate-700 p-3 flex items-center justify-between bg-slate-800/50">
                <div className="flex items-center gap-2">
                  <span className="text-lg">💧</span>
                  <h2 className="text-sm font-bold text-blue-400">Liquidity Impulse: Real Money Supply Growth</h2>
                </div>
                <button 
                  onClick={() => setShowLiquidityImpulseModal(false)}
                  className="text-slate-400 hover:text-white transition-colors p-1 hover:bg-slate-700 rounded"
                  title="Close panel"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 5l7 7-7 7M5 5l7 7-7 7" />
                  </svg>
                </button>
              </div>

              {/* Content Area */}
              <div className="flex-1 overflow-y-auto p-3 space-y-4 text-slate-300">
                {/* Formula Section */}
                <div>
                  <h3 className="text-xl font-bold text-blue-400 mb-3">Formula</h3>
                  <div className="bg-slate-900 rounded p-4 font-mono text-lg text-center">
                    Liquidity Impulse = M2 YoY % - CPI YoY %
                  </div>
                  <p className="text-sm text-slate-400 mt-2">
                    This measures the <strong className="text-slate-200">real money supply growth</strong>—the growth in money supply adjusted for inflation. It represents the actual purchasing power expansion (or contraction) of the money supply.
                  </p>
                </div>

                {/* What It Measures Section */}
                <div>
                  <h3 className="text-xl font-bold text-green-400 mb-3">What It Measures</h3>
                  <div className="space-y-3 text-sm">
                    <div className="bg-slate-900/30 p-3 rounded">
                      <strong className="text-slate-200">Real Money Supply Growth:</strong>
                      <p className="text-slate-400 mt-1">
                        While M2 YoY % shows nominal money supply growth, Liquidity Impulse shows <strong>real</strong> growth by subtracting inflation. This tells you whether the money supply is actually expanding in purchasing power terms, not just nominal terms.
                      </p>
                    </div>
                    
                    <div className="bg-slate-900/30 p-3 rounded">
                      <strong className="text-slate-200">Monetary Policy Effectiveness:</strong>
                      <p className="text-slate-400 mt-1">
                        Indicates whether monetary expansion is translating into real economic stimulus. If M2 grows 5% but CPI grows 3%, the real money supply only grows 2%—less stimulative than it appears.
                      </p>
                    </div>
                  </div>
                </div>

                {/* Interpretation Section */}
                <div>
                  <h3 className="text-xl font-bold text-amber-400 mb-3">Interpretation</h3>
                  
                  <div className="space-y-3 text-sm">
                    <div className="bg-green-900/20 border-l-4 border-green-500 p-4 rounded">
                      <strong className="text-green-400 text-base">Positive Liquidity Impulse (Expansionary):</strong>
                      <ul className="text-slate-300 mt-2 space-y-1 list-disc list-inside">
                        <li>Real money supply is growing faster than inflation</li>
                        <li>Indicates <strong>expansionary monetary conditions</strong></li>
                        <li>More purchasing power available in the economy</li>
                        <li>Generally supportive of economic growth and asset prices</li>
                        <li>Can lead to increased spending, investment, and credit creation</li>
                      </ul>
                      <p className="text-slate-400 mt-2 text-xs">
                        <strong>Example:</strong> M2 grows 5% YoY, CPI grows 2% YoY → Liquidity Impulse = +3%. This means real money supply is expanding by 3%, providing genuine liquidity stimulus.
                      </p>
                    </div>
                    
                    <div className="bg-red-900/20 border-l-4 border-red-500 p-4 rounded">
                      <strong className="text-red-400 text-base">Negative Liquidity Impulse (Restrictive):</strong>
                      <ul className="text-slate-300 mt-2 space-y-1 list-disc list-inside">
                        <li>Inflation is growing faster than money supply</li>
                        <li>Indicates <strong>restrictive monetary conditions</strong> (real money supply shrinking)</li>
                        <li>Purchasing power is being eroded by inflation</li>
                        <li>Can signal monetary tightening or inflation outpacing money growth</li>
                        <li>May lead to reduced spending and economic contraction</li>
                      </ul>
                      <p className="text-slate-400 mt-2 text-xs">
                        <strong>Example:</strong> M2 grows 2% YoY, CPI grows 4% YoY → Liquidity Impulse = -2%. This means real money supply is contracting by 2%, indicating restrictive conditions despite nominal M2 growth.
                      </p>
                    </div>
                    
                    <div className="bg-slate-900/30 p-3 rounded">
                      <strong className="text-slate-200">Near Zero (Neutral):</strong>
                      <p className="text-slate-400 mt-1">
                        Money supply growth roughly matches inflation. Real money supply is stable—neither expansionary nor restrictive. This represents a neutral monetary stance.
                      </p>
                    </div>
                  </div>
                </div>

                {/* Economic Significance Section */}
                <div>
                  <h3 className="text-xl font-bold text-purple-400 mb-3">Economic Significance</h3>
                  
                  <div className="space-y-3 text-sm">
                    <div className="bg-slate-900/30 p-3 rounded">
                      <strong className="text-slate-200">1. Asset Price Impact:</strong>
                      <p className="text-slate-400 mt-1">
                        Positive liquidity impulse often correlates with rising asset prices (stocks, real estate) as excess liquidity seeks returns. Negative impulse can signal asset price pressure as real purchasing power contracts.
                      </p>
                    </div>
                    
                    <div className="bg-slate-900/30 p-3 rounded">
                      <strong className="text-slate-200">2. Economic Growth Indicator:</strong>
                      <p className="text-slate-400 mt-1">
                        Research shows that real money supply growth (liquidity impulse) has a positive but modest effect on economic growth. A 1% increase in real money supply is associated with approximately 0.03% rise in GDP growth.
                      </p>
                    </div>
                    
                    <div className="bg-slate-900/30 p-3 rounded">
                      <strong className="text-slate-200">3. Monetary Policy Transmission:</strong>
                      <p className="text-slate-400 mt-1">
                        Shows whether Fed policy is effectively creating real liquidity. During QE periods, high M2 growth with low inflation created strong positive impulses. During tightening, negative impulses indicate policy is effectively reducing real liquidity.
                      </p>
                    </div>
                    
                    <div className="bg-slate-900/30 p-3 rounded">
                      <strong className="text-slate-200">4. Inflation Expectations:</strong>
                      <p className="text-slate-400 mt-1">
                        When liquidity impulse is strongly positive, it can signal future inflationary pressures if money growth outpaces productive capacity. When negative, it may indicate deflationary risks or effective monetary tightening.
                      </p>
                    </div>
                  </div>
                </div>

                {/* Historical Context Section */}
                <div>
                  <h3 className="text-xl font-bold text-yellow-400 mb-3">Historical Context</h3>
                  <div className="bg-slate-900/50 p-4 rounded text-sm space-y-2">
                    <p className="text-slate-300">
                      <strong>2020 COVID-19 Period:</strong> M2 grew +24.4% YoY while CPI remained low, creating an extremely positive liquidity impulse (+20%+), flooding the economy with real purchasing power and contributing to asset price inflation.
                    </p>
                    <p className="text-slate-300">
                      <strong>2022-2023 Tightening:</strong> As the Fed raised rates and M2 growth slowed while CPI remained elevated, liquidity impulse turned negative, indicating restrictive monetary conditions and contributing to market volatility.
                    </p>
                    <p className="text-slate-300">
                      <strong>Normal Times:</strong> A healthy economy typically sees positive but moderate liquidity impulse (1-3%), indicating real money supply growth that supports economic expansion without excessive inflation.
                    </p>
                  </div>
                </div>

                {/* Relationship to Other Metrics Section */}
                <div>
                  <h3 className="text-xl font-bold text-cyan-400 mb-3">Relationship to Other Metrics</h3>
                  <div className="bg-slate-900/30 p-4 rounded text-sm space-y-2">
                    <div>
                      <strong className="text-slate-200">M2 Velocity:</strong>
                      <p className="text-slate-400 mt-1">Positive liquidity impulse combined with rising velocity indicates strong economic activity. Positive impulse with falling velocity suggests hoarding (liquidity trap).</p>
                    </div>
                    <div>
                      <strong className="text-slate-200">Money Multiplier:</strong>
                      <p className="text-slate-400 mt-1">Positive liquidity impulse with rising multiplier indicates effective credit creation. Negative impulse with falling multiplier suggests severe monetary tightening.</p>
                    </div>
                    <div>
                      <strong className="text-slate-200">Fed Funds Rate:</strong>
                      <p className="text-slate-400 mt-1">High positive impulse often occurs during low-rate periods. Negative impulse typically aligns with rate-hiking cycles as the Fed tightens monetary conditions.</p>
                    </div>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>

        {/* Money Multiplier Explanation Slide Panel */}
        <div className={`h-full bg-slate-900 border-l border-slate-700 flex flex-col transition-all duration-300 ${showMultiplierModal ? 'w-[20%] min-w-[320px]' : 'w-0 min-w-0 overflow-hidden'}`}>
          {showMultiplierModal && (
            <>
              {/* Panel Header */}
              <div className="flex-shrink-0 border-b border-slate-700 p-3 flex items-center justify-between bg-slate-800/50">
                <div className="flex items-center gap-2">
                  <span className="text-lg">💰</span>
                  <h2 className="text-sm font-bold text-amber-400">Money Multiplier: Formula & Significance</h2>
                </div>
                <button 
                  onClick={() => setShowMultiplierModal(false)}
                  className="text-slate-400 hover:text-white transition-colors p-1 hover:bg-slate-700 rounded"
                  title="Close panel"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 5l7 7-7 7M5 5l7 7-7 7" />
                  </svg>
                </button>
              </div>

              {/* Content Area */}
              <div className="flex-1 overflow-y-auto p-3 space-y-4 text-slate-300">
                {/* Formula Section */}
              <div>
                <h3 className="text-xl font-bold text-amber-400 mb-3">Formula</h3>
                <div className="bg-slate-900 rounded p-4 font-mono text-lg text-center">
                  Money Multiplier = M2 Money Supply / Monetary Base (M0)
                </div>
                <p className="text-sm text-slate-400 mt-2">
                  This ratio measures how effectively the banking system converts base money (reserves) into broad money (M2) through the lending process.
                </p>
              </div>

              {/* Transmission Mechanism Section */}
              <div>
                <h3 className="text-xl font-bold text-blue-400 mb-3">
                  🔄 Money Multiplier vs. Fed Funds Rate: The Transmission Mechanism
                </h3>
                
                <div className="space-y-4 text-sm">
                  <div>
                    <strong className="text-slate-200">The "Volume" Logic (Money Multiplier):</strong>
                    <p className="text-slate-400 mt-1">
                      Measures how much M2 money supply grows for every $1 increase in bank reserves. Traditional formula: <code className="bg-slate-900 px-2 py-1 rounded">m = 1/RR</code> (where RR is Reserve Requirement). Since March 2020, RR = 0% (mathematically "infinite"), but the multiplier collapsed because banks hold massive excess reserves instead of lending.
                    </p>
                  </div>
                  
                  <div>
                    <strong className="text-slate-200">The "Price" Logic (Effective Fed Funds Rate):</strong>
                    <p className="text-slate-400 mt-1">
                      The actual interest rate at which banks lend excess reserves to each other overnight. Represents the "opportunity cost" of money. High EFFR = incentive to lend. Near-zero EFFR = incentive to hoard (liquidity trap).
                    </p>
                  </div>
                  
                  <div className="bg-slate-900/50 p-4 rounded border-l-4 border-blue-500">
                    <strong className="text-slate-200">How They Interact:</strong>
                    <div className="mt-3 space-y-2 text-slate-400">
                      <div>
                        <strong className="text-slate-300">Normal Times:</strong>
                        <p className="ml-4">Fed lowers EFFR → Borrowing becomes cheaper → Banks find it profitable to lend → Money Multiplier stays healthy → Money supply expands into economy</p>
                      </div>
                      <div>
                        <strong className="text-slate-300">Liquidity Trap (Hoarding):</strong>
                        <p className="ml-4">Fed lowers EFFR to near-zero → Money Multiplier collapses because "reward" for lending is too low vs. risk → Banks keep excess reserves at Fed instead of lending → M2 may rise but Velocity and multiplier effect fall</p>
                      </div>
                    </div>
                    <div className="mt-3 text-slate-300 italic text-sm bg-slate-800/50 p-3 rounded">
                      <strong>Analogy:</strong> EFFR is the "gas pedal" (price of money), Money Multiplier is the "transmission" (volume expansion). In a liquidity trap, you can push the gas pedal to the floor (zero rates), but if the transmission is broken (low multiplier/hoarding), the car won't move (money doesn't reach the real economy).
                    </div>
                  </div>
                </div>
              </div>

              {/* Significance Section */}
              <div>
                <h3 className="text-xl font-bold text-green-400 mb-3">
                  📈 Significance of an Ascending (Rising) Money Multiplier:
                </h3>
                
                <div className="space-y-3 text-sm">
                  <div className="bg-slate-900/30 p-3 rounded">
                    <strong className="text-slate-200">1. Enhanced Credit Creation:</strong>
                    <p className="text-slate-400 mt-1">A rising multiplier indicates banks are lending more effectively—each dollar of base money (reserves) is supporting more M2 money supply through the lending process. This suggests increased confidence in the banking system and stronger credit demand.</p>
                  </div>
                  
                  <div className="bg-slate-900/30 p-3 rounded">
                    <strong className="text-slate-200">2. Economic Recovery Signal:</strong>
                    <p className="text-slate-400 mt-1">After financial crises (e.g., 2008-2009, 2020), a rising multiplier often signals recovery. Banks move from hoarding excess reserves to actively lending, indicating restored confidence and credit market normalization.</p>
                  </div>
                  
                  <div className="bg-slate-900/30 p-3 rounded">
                    <strong className="text-slate-200">3. Reduced Excess Reserves:</strong>
                    <p className="text-slate-400 mt-1">Banks are holding fewer excess reserves beyond required minimums, choosing to deploy capital into loans. This reflects improved risk appetite and stronger borrower demand.</p>
                  </div>
                  
                  <div className="bg-slate-900/30 p-3 rounded">
                    <strong className="text-slate-200">4. Effective Monetary Transmission:</strong>
                    <p className="text-slate-400 mt-1">A rising multiplier indicates that Fed policy (EFFR changes) is effectively transmitting through the banking system to the real economy. The "transmission mechanism" is working—policy changes are reaching businesses and consumers.</p>
                  </div>
                  
                  <div className="bg-slate-900/30 p-3 rounded">
                    <strong className="text-slate-200">5. QE Period Anomaly:</strong>
                    <p className="text-slate-400 mt-1">During Quantitative Easing (2020-2022), the multiplier often declined despite massive base money expansion because banks held excess reserves rather than lending. A rising multiplier post-QE indicates normalization and effective monetary transmission.</p>
                  </div>
                  
                  <div className="bg-slate-900/30 p-3 rounded">
                    <strong className="text-slate-200">6. Historical Context:</strong>
                    <p className="text-slate-400 mt-1">Pre-2008, the multiplier was typically 8-10. Post-2008, it fell to 3-4 due to excess reserves. A sustained rise back toward historical norms suggests a return to traditional banking dynamics and reduced Fed intervention.</p>
                  </div>
                </div>
              </div>

              {/* Modern Reality Section */}
              <div>
                <h3 className="text-xl font-bold text-purple-400 mb-3">
                  🔬 Modern Reality: Reserve Requirements & The Multiplier
                </h3>
                <div className="bg-slate-900/50 p-4 rounded text-sm space-y-2">
                  <p className="text-slate-300">
                    <strong>Key Change (March 2020):</strong> The Federal Reserve reduced reserve requirements to <strong className="text-red-400">0%</strong> for all depository institutions. Mathematically, this would make the theoretical multiplier "infinite" (m = 1/0), but the actual multiplier collapsed to historic lows (3-4 range).
                  </p>
                  <p className="text-slate-400">
                    <strong>Why it collapsed:</strong> Banks now hold massive excess reserves from QE, and lending is constrained by capital requirements and risk appetite rather than reserve ratios. The reserve requirement constraint no longer binds.
                  </p>
                </div>
              </div>

              {/* Relationship with Liquidity Impulse */}
              <div>
                <h3 className="text-xl font-bold text-cyan-400 mb-3">
                  🔗 Relationship with Liquidity Impulse
                </h3>
                <div className="bg-slate-900/50 p-4 rounded text-sm space-y-3">
                  <p className="text-slate-300">
                    <strong>How They Work Together:</strong> Money Multiplier shows the <strong>mechanism</strong> of money creation (credit system efficiency), while Liquidity Impulse shows the <strong>real value</strong> of that creation (purchasing power expansion).
                  </p>
                  
                  <div className="space-y-2 mt-3">
                    <div className="bg-green-900/20 border-l-4 border-green-500 p-3 rounded">
                      <strong className="text-green-400">Rising Multiplier + Positive Impulse:</strong>
                      <p className="text-slate-300 mt-1 text-xs">Ideal conditions - Efficient credit creation translating into real purchasing power expansion. Strong economic growth ahead.</p>
                    </div>
                    
                    <div className="bg-yellow-900/20 border-l-4 border-yellow-500 p-3 rounded">
                      <strong className="text-yellow-400">Rising Multiplier + Negative Impulse:</strong>
                      <p className="text-slate-300 mt-1 text-xs">Stagflation risk - Credit creation happening but inflation eroding real value. Growth without real purchasing power.</p>
                    </div>
                    
                    <div className="bg-blue-900/20 border-l-4 border-blue-500 p-3 rounded">
                      <strong className="text-blue-400">Falling Multiplier + Positive Impulse:</strong>
                      <p className="text-slate-300 mt-1 text-xs">QE period - Fed injecting liquidity directly, bypassing credit system. Real stimulus from balance sheet expansion, not lending.</p>
                    </div>
                    
                    <div className="bg-red-900/20 border-l-4 border-red-500 p-3 rounded">
                      <strong className="text-red-400">Falling Multiplier + Negative Impulse:</strong>
                      <p className="text-slate-300 mt-1 text-xs">Severe tightening - Both credit creation and real purchasing power contracting. Recessionary conditions.</p>
                    </div>
                  </div>
                  
                  <p className="text-slate-400 mt-3 text-xs italic">
                    <strong>Key Insight:</strong> Multiplier shows HOW money is created (credit mechanism), Impulse shows WHAT that creation means in real terms (purchasing power). Together they reveal monetary transmission effectiveness.
                  </p>
                </div>
              </div>
              </div>
            </>
          )}
        </div>

        {/* Regime Description Side Panel */}
        <div className={`h-full bg-slate-900 border-l border-slate-700 flex flex-col transition-all duration-300 ${selectedRegime ? 'w-[20%] min-w-[320px]' : 'w-0 min-w-0 overflow-hidden'}`}>
          {selectedRegime && (
            <>
              {/* Panel Header */}
              <div className="flex-shrink-0 border-b border-slate-700 p-3 flex items-center justify-between bg-slate-800/50">
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-bold">
                    {selectedRegime === 'expansion' && <span className="text-green-400">📈 Expansion</span>}
                    {selectedRegime === 'hoarding' && <span className="text-yellow-400">💰 Hoarding / Liquidity Trap</span>}
                    {selectedRegime === 'contraction' && <span className="text-red-400">📉 Contraction / Recession</span>}
                    {selectedRegime === 'tight_money' && <span className="text-purple-400">🔒 Tight Money / QT</span>}
                  </h2>
                </div>
                <button 
                  onClick={() => setSelectedRegime(null)}
                  className="text-slate-400 hover:text-white transition-colors p-1 hover:bg-slate-700 rounded"
                  title="Close panel"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 5l7 7-7 7M5 5l7 7-7 7" />
                  </svg>
                </button>
              </div>
            
              {/* Content Area */}
              <div className="flex-1 overflow-y-auto p-3 space-y-4 text-slate-300 text-sm">

              {selectedRegime === 'expansion' && (
                <div className="space-y-4">
                  <div>
                    <h3 className="text-base font-bold text-green-400 mb-2">Definition</h3>
                    <p className="text-xs leading-relaxed text-slate-400">
                      Pro-cyclical growth where both M2 Money Supply and M2 Velocity are rising, indicating healthy economic expansion driven by organic activity (not quantitative easing).
                    </p>
                  </div>
                  
                  <div>
                    <h3 className="text-base font-bold text-green-400 mb-2">Sub-Categories (5 Total)</h3>
                    <p className="text-[10px] text-slate-500 mb-2">Color intensity on chart indicates severity (darker = more severe).</p>
                    <div className="bg-slate-900 rounded p-4 space-y-3 text-sm">
                      <div className="border-l-4 border-green-600 pl-3">
                        <div className="font-bold text-green-400 mb-1">1. True Expansion (Strong)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 10% AND Velocity &gt; 4% AND Fed BS &lt; 15%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: High (0.9) - Strong organic growth</div>
                      </div>
                      <div className="border-l-4 border-green-500 pl-3">
                        <div className="font-bold text-green-400 mb-1">2. Moderate Expansion</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 8% AND Velocity &gt; 2%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Moderate (0.6) - Sustained recovery</div>
                      </div>
                      <div className="border-l-4 border-green-400 pl-3">
                        <div className="font-bold text-green-400 mb-1">3. Normal Expansion</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 5% AND Velocity &gt; 1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Normal (0.4) - Healthy growth</div>
                      </div>
                      <div className="border-l-4 border-green-400 pl-3">
                        <div className="font-bold text-green-400 mb-1">4. Normal Expansion (5-10% Range)</div>
                        <div className="text-slate-400 font-mono">M2 5-10% AND Velocity &gt; 1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Normal (0.4) - Normal M2 range</div>
                      </div>
                      <div className="border-l-4 border-green-300 pl-3">
                        <div className="font-bold text-green-400 mb-1">5. Weak Expansion</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 5% AND Velocity &gt; 0.5%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Low (0.2) - Moderate growth</div>
                      </div>
                    </div>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-green-400 mb-2">Academic Context</h3>
                    <p className="text-base leading-relaxed">
                      Expansion occurs when money supply growth is accompanied by increasing velocity, indicating that money is actively circulating in the economy. This represents genuine economic growth driven by increased spending, investment, and economic activity rather than artificial liquidity injections.
                    </p>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-green-400 mb-2">Key Indicators</h3>
                    <ul className="list-disc list-inside space-y-1 text-base">
                      <li>M2 growth above normal range (5-9%)</li>
                      <li>Velocity rising (money circulating faster)</li>
                      <li>Fed Balance Sheet not expanding rapidly (distinguishes from QE-driven growth)</li>
                      <li>Pro-cyclical behavior: both M2 and Velocity moving in same direction</li>
                    </ul>
                  </div>
                </div>
              )}

              {selectedRegime === 'hoarding' && (
                <div className="space-y-4 text-slate-300">
                  <div>
                    <h3 className="text-xl font-bold text-yellow-400 mb-2">Definition</h3>
                    <p className="text-base leading-relaxed">
                      M2 Money Supply is growing but money is not circulating (velocity declining or weak recovery), often driven by quantitative easing rather than organic economic activity. This represents a liquidity trap where money is being hoarded rather than spent.
                    </p>
                  </div>
                  
                  <div>
                    <h3 className="text-xl font-bold text-yellow-400 mb-2">Sub-Categories (8 Total)</h3>
                    <p className="text-sm text-slate-400 mb-3">Each sub-category represents different severity levels. Color intensity on chart indicates severity (darker = more severe).</p>
                    <div className="bg-slate-900 rounded p-4 space-y-2 text-sm max-h-96 overflow-y-auto">
                      <div className="border-l-4 border-yellow-700 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">1. QE-Driven Crisis Hoarding (Extreme)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 15% AND Fed BS &gt; 20% AND Velocity &lt; -2%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Extreme (1.0) - Example: 2020 COVID-19</div>
                      </div>
                      <div className="border-l-4 border-yellow-700 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">2. Crisis Hoarding (Extreme)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 15% AND Velocity &lt; -2%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Extreme (1.0) - Fallback when Fed BS data unavailable</div>
                      </div>
                      <div className="border-l-4 border-yellow-600 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">3. QE-Driven Hoarding (High)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 12% AND Fed BS &gt; 15% AND Velocity &lt; 2%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: High (0.8) - Example: 2020-2021 QE Period</div>
                      </div>
                      <div className="border-l-4 border-yellow-600 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">4. Post-QE Hoarding (High)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 12% AND Velocity &lt; 4% AND Fed BS &gt; 5%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: High (0.8) - Immediately after QE</div>
                      </div>
                      <div className="border-l-4 border-yellow-600 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">5. Strong Hoarding (High)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 12% AND Velocity &lt; -1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: High (0.8) - Significant hoarding</div>
                      </div>
                      <div className="border-l-4 border-yellow-500 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">6. Extended Hoarding (Moderate)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 10% AND Velocity &lt; 2%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Moderate (0.5) - Weak velocity recovery</div>
                      </div>
                      <div className="border-l-4 border-yellow-500 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">7. Moderate Hoarding (Moderate)</div>
                        <div className="text-slate-400 font-mono">M2 &gt; 10% AND Velocity &lt; -0.5%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Moderate (0.5) - Moderate hoarding</div>
                      </div>
                      <div className="border-l-4 border-yellow-400 pl-3">
                        <div className="font-bold text-yellow-400 mb-1">8. Weak Hoarding (Low)</div>
                        <div className="text-slate-400 font-mono">M2 5-10% AND Velocity &lt; -1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Low (0.3) - Normal M2 but velocity declining</div>
                      </div>
                    </div>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-yellow-400 mb-2">Academic Context</h3>
                    <p className="text-base leading-relaxed">
                      Hoarding represents a liquidity trap where monetary policy becomes less effective. Money supply expands (often through QE), but velocity declines as individuals and businesses prefer holding cash over spending or investing. This was famously observed during the Great Depression and the 2008-2009 financial crisis, and most recently during the COVID-19 pandemic (2020-2021).
                    </p>
                    <p className="text-base leading-relaxed mt-2">
                      <strong>Historical Example (2020 COVID-19):</strong> M2 grew +24.4% YoY, but velocity declined -19% (largest single-quarter decline in history), while Fed Balance Sheet expanded +115%. This massive QE injection did not translate into economic activity, as money was hoarded rather than spent.
                    </p>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-yellow-400 mb-2">Key Indicators</h3>
                    <ul className="list-disc list-inside space-y-1 text-base">
                      <li>M2 growth elevated (often &gt;10-15%)</li>
                      <li>Velocity declining or recovering weakly</li>
                      <li>Fed Balance Sheet expanding rapidly (QE-driven)</li>
                      <li>Counter-cyclical behavior: M2 rising but Velocity falling</li>
                      <li>Money accumulating in bank accounts rather than circulating</li>
                    </ul>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-yellow-400 mb-2">References</h3>
                    <p className="text-sm text-slate-400">
                      Anderson, R. G., Bordo, M. D., & Duca, J. V. (2016). Money and velocity during financial crises. NBER Working Paper 22100.
                    </p>
                  </div>
                </div>
              )}

              {selectedRegime === 'contraction' && (
                <div className="space-y-4 text-slate-300">
                  <div>
                    <h3 className="text-xl font-bold text-red-400 mb-2">Definition</h3>
                    <p className="text-base leading-relaxed">
                      Both M2 Money Supply and M2 Velocity are declining, indicating economic weakness or recession. In modern times (post-2008), M2 rarely goes negative due to Fed QE during crises, but velocity can decline significantly during recessions.
                    </p>
                  </div>
                  
                  <div>
                    <h3 className="text-xl font-bold text-red-400 mb-2">Sub-Categories (5 Total)</h3>
                    <p className="text-sm text-slate-400 mb-3">Each sub-category represents different severity levels. Color intensity on chart indicates severity (darker = more severe).</p>
                    <div className="bg-slate-900 rounded p-4 space-y-2 text-sm">
                      <div className="border-l-4 border-red-700 pl-3">
                        <div className="font-bold text-red-400 mb-1">1. Strong Contraction (Extreme)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 0% AND Velocity &lt; -1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Extreme (1.0) - Rare in modern times</div>
                      </div>
                      <div className="border-l-4 border-red-600 pl-3">
                        <div className="font-bold text-red-400 mb-1">2. Moderate Contraction (High)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 4% AND Velocity &lt; -1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: High (0.8) - Example: 2008-2009 Financial Crisis</div>
                      </div>
                      <div className="border-l-4 border-red-500 pl-3">
                        <div className="font-bold text-red-400 mb-1">3. Weak Contraction (Moderate)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 5% AND Velocity &lt; -2%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Moderate (0.5) - Fed prevents M2 from going negative</div>
                      </div>
                      <div className="border-l-4 border-red-500 pl-3">
                        <div className="font-bold text-red-400 mb-1">4. Extended Contraction (Moderate)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 4% AND Velocity &lt; -0.5%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Moderate (0.5) - Weak economy with mild velocity decline</div>
                      </div>
                      <div className="border-l-4 border-red-400 pl-3">
                        <div className="font-bold text-red-400 mb-1">5. Weak Contraction (4-5% Range) (Low)</div>
                        <div className="text-slate-400 font-mono">M2 4-5% AND Velocity &lt; -0.5%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Low (0.3) - Below normal range</div>
                      </div>
                    </div>
                    <p className="text-xs text-slate-400 mt-2">
                      Note: Thresholds updated to &lt;4% based on Federal Reserve historical standards (normal range 5-9%).
                    </p>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-red-400 mb-2">Academic Context</h3>
                    <p className="text-base leading-relaxed">
                      Contraction represents recessionary conditions where both the money supply and its velocity decline. This indicates reduced economic activity, decreased spending, and economic weakness. During modern recessions, the Federal Reserve typically implements QE to prevent M2 from going negative, but velocity still declines significantly.
                    </p>
                    <p className="text-base leading-relaxed mt-2">
                      <strong>Historical Example (2008-2009 Financial Crisis):</strong> M2 grew slowly (+3-5% YoY, not negative due to Fed QE), but velocity declined significantly (-14% YoY, from 1.989 in Q3 2007 to 1.712 in Q1 2009). This combination indicated severe economic contraction despite Fed intervention.
                    </p>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-red-400 mb-2">Key Indicators</h3>
                    <ul className="list-disc list-inside space-y-1 text-base">
                      <li>M2 growth below normal range (&lt;4%, below Fed's 5-9% normal range)</li>
                      <li>Velocity declining (money circulating slower)</li>
                      <li>Both indicators moving in same negative direction</li>
                      <li>Economic weakness and reduced spending</li>
                      <li>Often accompanied by Fed QE to prevent deeper contraction</li>
                    </ul>
                  </div>
                </div>
              )}

              {selectedRegime === 'tight_money' && (
                <div className="space-y-4 text-slate-300">
                  <div>
                    <h3 className="text-xl font-bold text-purple-400 mb-2">Definition</h3>
                    <p className="text-base leading-relaxed">
                      Restrictive monetary conditions where M2 growth is slow/negative and velocity is rising, often during quantitative tightening (QT) or rate hiking cycles. This represents a period where the Fed is actively reducing liquidity, but money that remains in circulation is being used more efficiently.
                    </p>
                  </div>
                  
                  <div>
                    <h3 className="text-xl font-bold text-purple-400 mb-2">Sub-Categories (4 Total)</h3>
                    <p className="text-sm text-slate-400 mb-3">Each sub-category represents different severity levels. Color intensity on chart indicates severity (darker = more severe).</p>
                    <div className="bg-slate-900 rounded p-4 space-y-2 text-sm">
                      <div className="border-l-4 border-purple-700 pl-3">
                        <div className="font-bold text-purple-400 mb-1">1. Strong Tight Money (Extreme)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 0% AND Velocity &gt; 2%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Extreme (0.9) - M2 contracting, velocity rising</div>
                      </div>
                      <div className="border-l-4 border-purple-600 pl-3">
                        <div className="font-bold text-purple-400 mb-1">2. Quantitative Tightening (QT) (High)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 4% AND Fed BS &lt; -5% AND Velocity &gt; 1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: High (0.8) - Example: 2022 QT Period</div>
                      </div>
                      <div className="border-l-4 border-purple-500 pl-3">
                        <div className="font-bold text-purple-400 mb-1">3. Moderate Tight Money (Moderate)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 4% AND Velocity &gt; 1.5%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Moderate (0.5) - Below normal range</div>
                      </div>
                      <div className="border-l-4 border-purple-400 pl-3">
                        <div className="font-bold text-purple-400 mb-1">4. Weak Tight Money (Low)</div>
                        <div className="text-slate-400 font-mono">M2 &lt; 5% AND Velocity &gt; 1%</div>
                        <div className="text-xs text-slate-500 mt-1">Severity: Low (0.3) - Slightly restrictive</div>
                      </div>
                    </div>
                    <p className="text-xs text-slate-400 mt-2">
                      Note: Thresholds updated to &lt;4% based on Federal Reserve historical standards (normal range 5-9%).
                    </p>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-purple-400 mb-2">Academic Context</h3>
                    <p className="text-base leading-relaxed">
                      Tight Money occurs when the Federal Reserve implements restrictive monetary policy, reducing the money supply (or slowing its growth) while velocity increases. This often happens during quantitative tightening (QT) periods when the Fed reduces its balance sheet, or during rate hiking cycles. The rising velocity indicates that the remaining money in circulation is being used more efficiently.
                    </p>
                    <p className="text-base leading-relaxed mt-2">
                      <strong>Historical Example (2022 QT Period):</strong> M2 growth slowed (near 0% by mid-2022), Fed Balance Sheet contracted (QT began in early 2022), while velocity recovered (1.166 → 1.255 by end of 2022). This combination indicated restrictive monetary policy with efficient use of remaining liquidity.
                    </p>
                  </div>

                  <div>
                    <h3 className="text-xl font-bold text-purple-400 mb-2">Key Indicators</h3>
                    <ul className="list-disc list-inside space-y-1 text-base">
                      <li>M2 growth below normal range (&lt;4%, below Fed's 5-9% normal range)</li>
                      <li>Velocity rising (money being used more efficiently)</li>
                      <li>Fed Balance Sheet contracting (QT) or stable</li>
                      <li>Counter-cyclical behavior: M2 slowing but Velocity rising</li>
                      <li>Indicates restrictive monetary policy</li>
                    </ul>
                  </div>
                </div>
              )}

              <div className="mt-6 pt-6 border-t border-slate-700">
                <p className="text-xs text-slate-400">
                  Classification based on Federal Reserve historical standards and academic research. 
                  Thresholds: M2 Normal Range 5-9% (Fed 1990 FOMC), Restrictive &lt;4%, Expansion &gt;10%, QE &gt;15%.
                </p>
              </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
