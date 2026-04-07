import { useState, useMemo, useRef, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  ReferenceArea,
  ComposedChart,
} from 'recharts'

// Types
interface YieldPoint {
  maturity: string
  maturityMonths: number
  yieldValue: number
}

interface YieldCurveSnapshot {
  date: string
  points: YieldPoint[]
  spread10y2y: number | null
  spread10y3m: number | null
  shape: 'NORMAL' | 'FLAT' | 'INVERTED' | 'STEEP'
}

interface SpreadData {
  date: string
  spread10y2y: number | null
  spread10y3m: number | null
  isInverted10y2y: boolean
  isInverted10y3m: boolean
}

interface CurveShapeAnalysis {
  shape: string
  confidence: number
  spread10y2y: number
  spread10y3m: number
  spread10y5y: number | null
  spread5y2y: number | null
  inversionDepth: number | null
  signal: string
  description: string
}

interface SurfaceDataPoint {
  date: string
  maturityMonths: number
  yieldValue: number
}

interface YieldCurveAnalysis {
  asOf: string
  current: YieldCurveSnapshot
  oneMonthAgo: YieldCurveSnapshot | null
  oneYearAgo: YieldCurveSnapshot | null
  shapeAnalysis: CurveShapeAnalysis | null
  spreadHistory: SpreadData[]
  surfaceData: SurfaceDataPoint[]
  recessionProbability: number | null
  dataPoints: Record<string, number>
}

// Colors
const COLORS = {
  current: '#22c55e',      // Green
  oneMonth: '#3b82f6',     // Blue  
  oneYear: '#9333ea',      // Purple
  spread10y2y: '#f59e0b',  // Amber
  spread10y3m: '#ef4444',  // Red
}

// Shape colors and info
const SHAPE_CONFIG: Record<string, { color: string; bgColor: string; emoji: string }> = {
  NORMAL: { color: 'text-green-400', bgColor: 'bg-green-500/20', emoji: '📈' },
  FLAT: { color: 'text-yellow-400', bgColor: 'bg-yellow-500/20', emoji: '➡️' },
  INVERTED: { color: 'text-red-400', bgColor: 'bg-red-500/20', emoji: '📉' },
  STEEP: { color: 'text-cyan-400', bgColor: 'bg-cyan-500/20', emoji: '🚀' },
}

// Maturity labels for X axis
const MATURITY_LABELS: Record<number, string> = {
  3: '3M',
  6: '6M',
  12: '1Y',
  24: '2Y',
  60: '5Y',
  120: '10Y',
  360: '30Y',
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

export default function YieldCurve() {
  const [showHelp, setShowHelp] = useState(false)
  const [hoveredCell, setHoveredCell] = useState<{ rowIndex: number; maturity: number; x: number; y: number } | null>(null)
  const heatmapRef = useRef<HTMLDivElement>(null)
  
  // Expanded chart state
  const [expandedChart, setExpandedChart] = useState<'heatmap' | 'yieldCurve' | 'spreads' | null>(null)

  const openExpandedChart = (chart: 'heatmap' | 'yieldCurve' | 'spreads') => {
    setExpandedChart(chart)
  }

  const closeExpandedChart = () => {
    setExpandedChart(null)
  }

  // Fetch yield curve analysis
  const { data: analysis, isLoading, error } = useQuery({
    queryKey: ['yield-curve-analysis'],
    queryFn: async () => {
      const response = await axios.get<YieldCurveAnalysis>('/api/yield-curve/analysis')
      return response.data
    },
    staleTime: 30 * 60 * 1000, // Data is fresh for 30 minutes
    refetchInterval: false,
    refetchOnWindowFocus: false,
  })

  // Prepare snapshot chart data
  const snapshotData = useMemo(() => {
    if (!analysis?.current?.points) return []
    
    const maturities = [3, 6, 12, 24, 60, 120, 360]
    
    return maturities.map(m => {
      const current = analysis.current.points.find(p => p.maturityMonths === m)
      const oneMonth = analysis.oneMonthAgo?.points.find(p => p.maturityMonths === m)
      const oneYear = analysis.oneYearAgo?.points.find(p => p.maturityMonths === m)
      
      return {
        maturity: MATURITY_LABELS[m],
        maturityMonths: m,
        current: current?.yieldValue ?? null,
        oneMonth: oneMonth?.yieldValue ?? null,
        oneYear: oneYear?.yieldValue ?? null,
      }
    })
  }, [analysis])

  // Prepare spread history data
  const spreadData = useMemo(() => {
    if (!analysis?.spreadHistory) return []
    
    return analysis.spreadHistory.map(s => ({
      date: new Date(s.date).toLocaleDateString('en-US', { month: 'numeric', year: '2-digit' }),
      fullDate: s.date,
      spread10y2y: s.spread10y2y,
      spread10y3m: s.spread10y3m,
      isInverted10y2y: s.isInverted10y2y,
      isInverted10y3m: s.isInverted10y3m,
    }))
  }, [analysis])

  // Helper function to get yield for a specific maturity
  const getYield = (maturityMonths: number, snapshot: YieldCurveSnapshot | null | undefined) => {
    if (!snapshot) return null
    return snapshot.points?.find(p => p.maturityMonths === maturityMonths)?.yieldValue ?? null
  }

  // Calculate key metrics for Panel 1: Dynamic Yield Curve
  const panel1Metrics = useMemo(() => {
    if (!analysis?.current) return null

    const y3M = getYield(3, analysis.current)
    const y2Y = getYield(24, analysis.current)
    const y10Y = getYield(120, analysis.current)
    const y30Y = getYield(360, analysis.current)

    const spread10y2y = analysis.current.spread10y2y
    const spread10y3m = analysis.current.spread10y3m

    // Calculate 10Y changes (basis points)
    const y10Y1M = analysis.oneMonthAgo ? getYield(120, analysis.oneMonthAgo) : null
    const y10Y1Y = analysis.oneYearAgo ? getYield(120, analysis.oneYearAgo) : null
    const change10Y1M = y10Y !== null && y10Y1M !== null ? (y10Y - y10Y1M) * 100 : null
    const change10Y1Y = y10Y !== null && y10Y1Y !== null ? (y10Y - y10Y1Y) * 100 : null

    return {
      y3M, y2Y, y10Y, y30Y,
      spread10y2y, spread10y3m,
      change10Y1M, change10Y1Y,
    }
  }, [analysis])

  // Calculate key metrics for Panel 2: Recession Clocks
  const panel2Metrics = useMemo(() => {
    if (!analysis?.current || !analysis?.spreadHistory) return null

    const spread10y2y = analysis.current.spread10y2y
    const spread10y3m = analysis.current.spread10y3m
    const isInverted10y2y = spread10y2y !== null && spread10y2y < 0
    const isInverted10y3m = spread10y3m !== null && spread10y3m < 0

    // Calculate inversion duration (days since inversion started)
    const calculateInversionDays = (isInverted: boolean, spreadHistory: typeof analysis.spreadHistory, spreadKey: 'spread10y2y' | 'spread10y3m') => {
      if (!isInverted) return 0
      let days = 0
      for (let i = spreadHistory.length - 1; i >= 0; i--) {
        const spread = spreadKey === 'spread10y2y' ? spreadHistory[i].spread10y2y : spreadHistory[i].spread10y3m
        if (spread !== null && spread < 0) {
          days++
        } else {
          break
        }
      }
      return days
    }

    const inversionDays10y2y = calculateInversionDays(isInverted10y2y, analysis.spreadHistory, 'spread10y2y')
    const inversionDays10y3m = calculateInversionDays(isInverted10y3m, analysis.spreadHistory, 'spread10y3m')

    // Calculate spread changes (basis points)
    const getSpread1M = () => {
      const oneMonthAgo = new Date()
      oneMonthAgo.setMonth(oneMonthAgo.getMonth() - 1)
      const closest = analysis.spreadHistory.reduce((closest, curr) => {
        const currDate = new Date(curr.date)
        const closestDate = new Date(closest.date)
        return Math.abs(currDate.getTime() - oneMonthAgo.getTime()) < Math.abs(closestDate.getTime() - oneMonthAgo.getTime()) ? curr : closest
      })
      return closest
    }
    const spread1M = getSpread1M()
    const change10y3m1M = spread10y3m !== null && spread1M.spread10y3m !== null ? (spread10y3m - spread1M.spread10y3m) * 100 : null
    const change10y3m1Y = spread10y3m !== null && analysis.spreadHistory[Math.max(0, analysis.spreadHistory.length - 365)]?.spread10y3m !== null 
      ? (spread10y3m - analysis.spreadHistory[Math.max(0, analysis.spreadHistory.length - 365)].spread10y3m!) * 100 : null

    // Calculate percentile (simplified - count values below current)
    const calculatePercentile = (current: number | null, spreadHistory: typeof analysis.spreadHistory, spreadKey: 'spread10y2y' | 'spread10y3m') => {
      if (current === null) return null
      const values = spreadHistory
        .map(s => spreadKey === 'spread10y2y' ? s.spread10y2y : s.spread10y3m)
        .filter((v): v is number => v !== null && v !== undefined)
        .sort((a, b) => a - b)
      if (values.length === 0) return null
      const belowCount = values.filter(v => v < current).length
      return Math.round((belowCount / values.length) * 100)
    }

    const percentile10y2y = calculatePercentile(spread10y2y, analysis.spreadHistory, 'spread10y2y')
    const percentile10y3m = calculatePercentile(spread10y3m, analysis.spreadHistory, 'spread10y3m')

    return {
      spread10y2y, spread10y3m,
      isInverted10y2y, isInverted10y3m,
      inversionDays10y2y, inversionDays10y3m,
      change10y3m1M, change10y3m1Y,
      percentile10y2y, percentile10y3m,
      recessionProbability: analysis.recessionProbability,
    }
  }, [analysis])

  // Calculate key metrics for Panel 3: Yield Surface Heatmap
  const panel3Metrics = useMemo(() => {
    if (!analysis?.current?.points) return null

    const yields = analysis.current.points.map(p => p.yieldValue).filter((y): y is number => y !== null && y !== undefined)
    if (yields.length === 0) return null

    const meanYield = yields.reduce((sum, y) => sum + y, 0) / yields.length
    const minYield = Math.min(...yields)
    const maxYield = Math.max(...yields)
    const yieldRange = maxYield - minYield

    const y3M = getYield(3, analysis.current)
    const y10Y = getYield(120, analysis.current)
    const y30Y = getYield(360, analysis.current)

    const spread10y2y = analysis.current.spread10y2y
    const spread10y3m = analysis.current.spread10y3m

    // Calculate trend (steepening/flattening) by comparing current spread to 1M ago
    const spread10y3m1M = analysis.oneMonthAgo ? 
      (getYield(120, analysis.oneMonthAgo) ?? 0) - (getYield(3, analysis.oneMonthAgo) ?? 0) : null
    const trend = spread10y3m !== null && spread10y3m1M !== null ? spread10y3m - spread10y3m1M : null
    const trendDirection = trend !== null ? (trend > 0 ? 'Steepening' : trend < 0 ? 'Flattening' : 'Stable') : null

    return {
      meanYield, minYield, maxYield, yieldRange,
      y3M, y10Y, y30Y,
      spread10y2y, spread10y3m,
      trend, trendDirection,
    }
  }, [analysis])

  // Prepare heatmap data (pivot surface data by date)
  const heatmapData = useMemo(() => {
    if (!analysis?.surfaceData) return []
    
    // Group data by date (daily grouping) - normalize to UTC to avoid timezone issues
    const byDate = new Map<string, { sortKey: number; dateLabel: string; fullDate: string; maturities: Map<number, number> }>()
    
    // Sort surface data by date first
    const sortedData = [...analysis.surfaceData].sort((a, b) => 
      new Date(a.date).getTime() - new Date(b.date).getTime()
    )
    
    for (const point of sortedData) {
      const date = new Date(point.date)
      // Normalize to UTC date to avoid timezone issues
      const utcYear = date.getUTCFullYear()
      const utcMonth = date.getUTCMonth() + 1
      const utcDay = date.getUTCDate()
      
      // Use YYYY-MM-DD as the key for daily grouping (UTC normalized)
      const dateKey = `${utcYear}-${String(utcMonth).padStart(2, '0')}-${String(utcDay).padStart(2, '0')}`
      
      if (!byDate.has(dateKey)) {
        // Format: M/YY for compact display
        const dateLabel = `${utcMonth}/${String(utcYear).slice(-2)}`
        byDate.set(dateKey, {
          sortKey: date.getTime(),
          dateLabel,
          fullDate: point.date,
          maturities: new Map()
        })
      }
      
      const dateEntry = byDate.get(dateKey)!
      dateEntry.maturities.set(point.maturityMonths, point.yieldValue)
    }
    
    // Convert to array format for chart, sorted by date
    return Array.from(byDate.values())
      .sort((a, b) => a.sortKey - b.sortKey)
      .map(({ dateLabel, fullDate, maturities }) => {
        const row: Record<string, any> = { date: dateLabel, fullDate }
        for (const [m, value] of maturities.entries()) {
          row[`m${m}`] = value
        }
        return row
      })
  }, [analysis])

  // Helper function to get yield for a specific maturity from current curve
  const getCurrentYield = (maturity: number): number | null => {
    if (!analysis?.current?.points) return null
    const point = analysis.current.points.find(p => p.maturityMonths === maturity)
    return point?.yieldValue ?? null
  }

  // Helper function to get all yields for a specific date row
  const getCurveForDate = (rowIndex: number): Map<number, number> => {
    const row = heatmapData[rowIndex]
    if (!row) return new Map()
    const curve = new Map<number, number>()
    for (const maturity of [3, 6, 12, 24, 60, 120, 360]) {
      const value = row[`m${maturity}`] as number | undefined
      if (value !== undefined) {
        curve.set(maturity, value)
      }
    }
    return curve
  }

  // Helper function to calculate historical context for a maturity
  const getHistoricalContext = (maturity: number): { min: number; max: number; values: number[] } => {
    const values: number[] = []
    for (const row of heatmapData) {
      const value = row[`m${maturity}`] as number | undefined
      if (value !== undefined) {
        values.push(value)
      }
    }
    if (values.length === 0) return { min: 0, max: 0, values: [] }
    return {
      min: Math.min(...values),
      max: Math.max(...values),
      values: values.sort((a, b) => a - b)
    }
  }

  // Helper function to calculate percentile (standard formula: % of values below this value)
  const calculatePercentile = (value: number, sortedValues: number[]): number => {
    if (sortedValues.length === 0) return 0
    if (sortedValues.length === 1) return value >= sortedValues[0] ? 100 : 0
    const index = sortedValues.findIndex(v => v >= value)
    if (index === -1) return 100
    if (index === 0) return 0
    // Standard percentile: (number of values below) / (total - 1) * 100
    return (index / (sortedValues.length - 1)) * 100
  }

  // Helper function to classify curve shape
  const classifyCurveShape = (curve: Map<number, number>): { shape: string; spread10y3m: number | null; spread10y2y: number | null } => {
    const y10 = curve.get(120)
    const y3m = curve.get(3)
    const y2y = curve.get(24)
    
    if (y10 === undefined || y3m === undefined) {
      return { shape: 'UNKNOWN', spread10y3m: null, spread10y2y: null }
    }
    
    const spread10y3m = y10 - y3m
    const spread10y2y = y2y !== undefined ? y10 - y2y : null
    
    if (spread10y3m < -0.1) {
      return { shape: 'INVERTED', spread10y3m, spread10y2y }
    } else if (spread10y3m < 0.5) {
      return { shape: 'FLAT', spread10y3m, spread10y2y }
    } else if (spread10y3m > 2.5) {
      return { shape: 'STEEP', spread10y3m, spread10y2y }
    } else {
      return { shape: 'NORMAL', spread10y3m, spread10y2y }
    }
  }

  if (isLoading) {
    return (
      <div className="h-full bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-amber-500 mx-auto mb-4" />
          <p className="text-slate-400">Loading Yield Curve Dynamics...</p>
        </div>
      </div>
    )
  }

  if (error || !analysis) {
    return (
      <div className="h-full bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-400 font-mono mb-4">Failed to load yield curve data</p>
          <p className="text-slate-500 text-sm">Data is refreshed automatically at startup</p>
        </div>
      </div>
    )
  }

  const shapeConfig = SHAPE_CONFIG[analysis.current.shape] || SHAPE_CONFIG.NORMAL

  return (
    <div className="h-full bg-slate-950 text-slate-100 flex flex-col overflow-hidden">
      {/* Main Content Area with Side Panel */}
      <div className="flex-1 flex overflow-hidden">
        {/* Dashboard Content */}
        <main className="flex-1 px-2 md:px-4 py-2 md:py-3 overflow-hidden transition-all duration-300">
          <div className="max-w-[2400px] mx-auto h-full flex flex-col overflow-hidden">
          {/* Header Row */}
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 sm:gap-4 mb-2 md:mb-3 flex-shrink-0">
          {/* Left: Title & Shape */}
          <div className="flex flex-wrap items-center gap-2 md:gap-4">
            <div className="flex items-center gap-2">
              <h1 className="text-lg md:text-xl lg:2xl:text-2xl font-bold text-slate-200">Yield Curve Dynamics</h1>
              <button
                onClick={() => setShowHelp(!showHelp)}
                className="text-slate-400 hover:text-white transition-colors p-1 hover:bg-slate-700 rounded"
                title="Show help panel"
              >
                ℹ️
              </button>
            </div>
            
            {/* Shape Badge - Only show if not NORMAL */}
            {analysis.current.shape !== 'NORMAL' && (
              <div className={`px-3 py-1.5 rounded-lg ${shapeConfig.bgColor} border border-slate-700`}>
                <span className="text-lg mr-2">{shapeConfig.emoji}</span>
                <span className={`font-bold ${shapeConfig.color}`}>{analysis.current.shape}</span>
              </div>
            )}
          </div>
          
          {/* Center: Common Metrics */}
          {panel1Metrics && (
            <div className="flex items-center gap-2 text-sm ml-auto">
              {/* Key Yields */}
              {panel1Metrics.y3M !== null && (
                <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50 text-right">
                  <div className="text-[18px] uppercase tracking-wide text-slate-400">3M</div>
                  <div className="text-[18px] font-mono font-bold text-blue-400">{panel1Metrics.y3M.toFixed(2)}%</div>
                </div>
              )}
              {panel1Metrics.y2Y !== null && (
                <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50 text-right">
                  <div className="text-[18px] uppercase tracking-wide text-slate-400">2Y</div>
                  <div className="text-[18px] font-mono font-bold text-cyan-400">{panel1Metrics.y2Y.toFixed(2)}%</div>
                </div>
              )}
              {panel1Metrics.y10Y !== null && (
                <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50 text-right">
                  <div className="text-[18px] uppercase tracking-wide text-slate-400">10Y</div>
                  <div className="text-[18px] font-mono font-bold text-green-400">{panel1Metrics.y10Y.toFixed(2)}%</div>
                </div>
              )}
              {panel1Metrics.y30Y !== null && (
                <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50 text-right">
                  <div className="text-[18px] uppercase tracking-wide text-slate-400">30Y</div>
                  <div className="text-[18px] font-mono font-bold text-purple-400">{panel1Metrics.y30Y.toFixed(2)}%</div>
                </div>
              )}
              {/* Key Spreads */}
              {panel1Metrics.spread10y2y !== null && (
                <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50 text-right">
                  <div className="text-[18px] uppercase tracking-wide text-slate-400">10Y-2Y</div>
                  <div className={`text-[18px] font-mono font-bold ${
                    panel1Metrics.spread10y2y < 0 ? 'text-red-400' : 
                    Math.abs(panel1Metrics.spread10y2y) < 0.25 ? 'text-yellow-400' : 'text-green-400'
                  }`}>
                    {panel1Metrics.spread10y2y > 0 ? '+' : ''}{panel1Metrics.spread10y2y.toFixed(2)}%
                    {panel1Metrics.spread10y2y < 0 ? ' 🔴' : Math.abs(panel1Metrics.spread10y2y) < 0.25 ? ' 🟡' : ''}
                  </div>
                </div>
              )}
              {panel1Metrics.spread10y3m !== null && (
                <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50 text-right">
                  <div className="text-[18px] uppercase tracking-wide text-slate-400">10Y-3M</div>
                  <div className={`text-[18px] font-mono font-bold ${
                    panel1Metrics.spread10y3m < 0 ? 'text-red-400' : 
                    Math.abs(panel1Metrics.spread10y3m) < 0.25 ? 'text-yellow-400' : 'text-green-400'
                  }`}>
                    {panel1Metrics.spread10y3m > 0 ? '+' : ''}{panel1Metrics.spread10y3m.toFixed(2)}%
                    {panel1Metrics.spread10y3m < 0 ? ' 🔴' : Math.abs(panel1Metrics.spread10y3m) < 0.25 ? ' 🟡' : ''}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Dashboard Grid */}
        <div className="flex-1 flex flex-col gap-3 overflow-hidden">
          {/* Row 1: Heatmap (55% height) */}
          <div className="flex-1 bg-slate-900/50 rounded-xl border border-slate-800 p-3 flex flex-col">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <h2 className="text-xl 2xl:text-2xl font-semibold text-slate-200">Yield Surface Heatmap</h2>
                <ExpandButton onClick={() => openExpandedChart('heatmap')} />
              </div>
              <div className="flex items-center gap-4">
                {/* Metrics - Chart Specific: Curve Statistics & Trend */}
                {panel3Metrics && (
                  <div className="flex items-center gap-3 text-sm text-slate-400">
                    {/* Curve Statistics */}
                    <div className="flex items-center gap-1">
                      <span className="text-slate-500">Mean:</span>
                      <span className="text-blue-400 font-mono font-bold">{panel3Metrics.meanYield.toFixed(2)}%</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <span className="text-slate-500">Range:</span>
                      <span className="text-cyan-400 font-mono font-bold">{panel3Metrics.yieldRange.toFixed(2)}%</span>
                    </div>
                    {/* Trend */}
                    {panel3Metrics.trendDirection && (
                      <>
                        <span className="text-slate-600">|</span>
                        <div className="flex items-center gap-1">
                          <span className="text-slate-500">Trend:</span>
                          <span className={`font-bold ${
                            panel3Metrics.trendDirection === 'Steepening' ? 'text-green-400' :
                            panel3Metrics.trendDirection === 'Flattening' ? 'text-red-400' : 'text-slate-400'
                          }`}>
                            {panel3Metrics.trendDirection === 'Steepening' ? '🔺' : panel3Metrics.trendDirection === 'Flattening' ? '🔻' : '➡️'} {panel3Metrics.trendDirection} (1M)
                          </span>
                        </div>
                      </>
                    )}
                  </div>
                )}
                {/* Color scale Legend - Rightmost */}
                <div className="flex items-center gap-4 text-[15px] text-slate-400">
                  <span>5 years of daily data</span>
                  <div className="flex items-center gap-1">
                    <span>0%</span>
                    <div className="flex h-2 w-16">
                      {[0, 1, 2, 3, 4, 5, 6].map(v => (
                        <div
                          key={v}
                          className="flex-1"
                          style={{ backgroundColor: `hsl(${200 - (v/6) * 160}, 70%, ${30 + (v/6) * 30}%)` }}
                        />
                      ))}
                    </div>
                    <span>6%+</span>
                  </div>
                </div>
              </div>
            </div>
            <div className="flex-1 flex flex-col min-h-0 overflow-hidden relative" ref={heatmapRef}>
              {/* Date labels */}
              <div className="flex pl-10 pr-8 mb-1">
                <div className="flex-1 flex justify-between text-[14px] text-slate-500 px-1">
                  {(() => {
                    // Always show first date, evenly spaced middle dates, and last date
                    const totalPoints = heatmapData.length
                    if (totalPoints === 0) return []
                    
                    const numLabels = 12
                    const step = Math.max(1, Math.floor(totalPoints / numLabels))
                    const indices = new Set<number>()
                    
                    // Always include first
                    indices.add(0)
                    // Add evenly spaced middle points
                    for (let i = step; i < totalPoints - 1; i += step) {
                      indices.add(i)
                    }
                    // Always include last
                    indices.add(totalPoints - 1)
                    
                    return Array.from(indices).sort((a, b) => a - b).map(i => ({
                      index: i,
                      data: heatmapData[i]
                    }))
                  })().map(({ index, data }) => (
                    <span key={index}>{data.date}</span>
                  ))}
                </div>
              </div>
              {/* Heatmap rows */}
              <div className="flex-1 flex flex-col">
                {[360, 120, 60, 24, 12, 6, 3].map(maturity => (
                  <div key={maturity} className="flex items-center flex-1 min-h-0">
                    <div className="w-10 shrink-0 text-[15px] text-slate-400 text-right pr-2">
                      {MATURITY_LABELS[maturity]}
                    </div>
                    <div className="flex-1 flex h-full pr-8">
                      {heatmapData.map((row, i) => {
                        const value = row[`m${maturity}`] as number | undefined
                        if (value === undefined) return <div key={i} className="flex-1 bg-slate-800" />
                        
                        const intensity = Math.min(1, Math.max(0, value / 6))
                        const hue = 200 - intensity * 160
                        
                        return (
                          <div
                            key={i}
                            className="flex-1 cursor-pointer hover:ring-1 hover:ring-white/50"
                            style={{ backgroundColor: `hsl(${hue}, 70%, ${30 + intensity * 30}%)` }}
                            onMouseEnter={(e) => {
                              const rect = e.currentTarget.getBoundingClientRect()
                              const containerRect = heatmapRef.current?.getBoundingClientRect()
                              if (containerRect) {
                                setHoveredCell({
                                  rowIndex: i,
                                  maturity,
                                  x: rect.left - containerRect.left,
                                  y: rect.top - containerRect.top
                                })
                              }
                            }}
                            onMouseLeave={() => setHoveredCell(null)}
                          />
                        )
                      })}
                    </div>
                  </div>
                ))}
              </div>

              {/* Custom Tooltip */}
              {hoveredCell && (() => {
                const row = heatmapData[hoveredCell.rowIndex]
                if (!row) return null
                
                const value = row[`m${hoveredCell.maturity}`] as number | undefined
                if (value === undefined) return null

                const currentYield = getCurrentYield(hoveredCell.maturity)
                const changeFromCurrent = currentYield !== null ? (value - currentYield) * 100 : null
                
                const historicalContext = getHistoricalContext(hoveredCell.maturity)
                const percentile = calculatePercentile(value, historicalContext.values)
                
                const curve = getCurveForDate(hoveredCell.rowIndex)
                const curveShape = classifyCurveShape(curve)
                
                const y3m = curve.get(3)
                const y2y = curve.get(24)
                const y10 = curve.get(120)
                const y30 = curve.get(360)
                
                const spread10y3m = y10 !== undefined && y3m !== undefined ? y10 - y3m : null
                const spread10y2y = y10 !== undefined && y2y !== undefined ? y10 - y2y : null
                const spread30y10y = y30 !== undefined && y10 !== undefined ? y30 - y10 : null
                
                const date = new Date(row.fullDate)
                const formattedDate = date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })
                
                const shapeConfig = SHAPE_CONFIG[curveShape.shape] || SHAPE_CONFIG.NORMAL
                
                // Calculate tooltip position: bottom of tooltip should be above the cell
                // Estimate tooltip height (~450px based on content)
                const tooltipHeight = 450
                const tooltipTop = hoveredCell.y - tooltipHeight - 10 // Position tooltip above cell with 10px gap
                const minTop = 10 // Minimum distance from top
                const maxTop = (heatmapRef.current?.clientHeight || 600) - tooltipHeight - 10 // Maximum top to prevent bottom cropping
                
                return (
                  <div
                    className="absolute z-50 bg-slate-800 border border-slate-600 rounded-lg shadow-2xl p-4 min-w-[320px] max-w-[400px]"
                    style={{
                      left: `${Math.min(hoveredCell.x + 15, (heatmapRef.current?.clientWidth || 800) - 330)}px`,
                      top: `${Math.max(minTop, Math.min(tooltipTop, maxTop))}px`,
                      pointerEvents: 'none'
                    }}
                  >
                    {/* Date Header */}
                    <div className="text-sm font-semibold text-slate-300 mb-3 border-b border-slate-700 pb-2 flex items-center justify-between">
                      <span>📅 {formattedDate}</span>
                      <span className={`px-2 py-1 rounded text-xs font-semibold ${shapeConfig.bgColor} ${shapeConfig.color} border ${shapeConfig.color.replace('text-', 'border-').replace('-400', '-500/30')}`}>
                        {shapeConfig.emoji} {curveShape.shape}
                      </span>
                    </div>
                    
                    {/* Primary Metric */}
                    <div className="mb-4">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-lg font-bold text-white">{MATURITY_LABELS[hoveredCell.maturity]} Yield</span>
                        <span className="text-xl font-mono font-bold text-amber-400">{value.toFixed(2)}%</span>
                      </div>
                      
                      {changeFromCurrent !== null && (
                        <div className="flex items-center gap-2 text-sm mb-1">
                          <span className="text-slate-400">vs Current:</span>
                          <span className={`font-mono font-semibold ${changeFromCurrent >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                            {changeFromCurrent >= 0 ? '↗' : '↘'} {Math.abs(changeFromCurrent).toFixed(0)} bps
                          </span>
                        </div>
                      )}
                      
                      <div className="text-xs text-slate-400">
                        Range: {historicalContext.min.toFixed(2)}% - {historicalContext.max.toFixed(2)}% ({percentile.toFixed(0)}th percentile)
                      </div>
                    </div>
                    
                    {/* Full Yield Curve */}
                    <div className="mb-4 border-t border-slate-700 pt-3">
                      <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wide">Full Yield Curve</div>
                      <div className="space-y-1 text-sm">
                        {[3, 6, 12, 24, 60, 120, 360].map(m => {
                          const curveValue = curve.get(m)
                          if (curveValue === undefined) return null
                          const isHovered = m === hoveredCell.maturity
                          return (
                            <div key={m} className={`flex justify-between ${isHovered ? 'text-amber-400 font-semibold' : 'text-slate-300'}`}>
                              <span>{MATURITY_LABELS[m]}:</span>
                              <span className="font-mono">{curveValue.toFixed(2)}%{isHovered ? ' ←' : ''}</span>
                            </div>
                          )
                        })}
                      </div>
                    </div>
                    
                    {/* Key Spreads */}
                    <div className="mb-4 border-t border-slate-700 pt-3">
                      <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wide">Key Spreads</div>
                      <div className="space-y-2 text-sm">
                        {spread10y3m !== null && (
                          <div className="flex justify-between items-center">
                            <span className="text-slate-300">10Y-3M:</span>
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-slate-200">{spread10y3m >= 0 ? '+' : ''}{spread10y3m.toFixed(2)}%</span>
                              <span className={`px-2 py-0.5 rounded text-xs font-semibold ${
                                spread10y3m < 0 
                                  ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                              }`}>
                                {spread10y3m < 0 ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                              </span>
                            </div>
                          </div>
                        )}
                        {spread10y2y !== null && (
                          <div className="flex justify-between items-center">
                            <span className="text-slate-300">10Y-2Y:</span>
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-slate-200">{spread10y2y >= 0 ? '+' : ''}{spread10y2y.toFixed(2)}%</span>
                              <span className={`px-2 py-0.5 rounded text-xs font-semibold ${
                                spread10y2y < 0 
                                  ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                              }`}>
                                {spread10y2y < 0 ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                              </span>
                            </div>
                          </div>
                        )}
                        {spread30y10y !== null && (
                          <div className="flex justify-between items-center">
                            <span className="text-slate-300">30Y-10Y:</span>
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-slate-200">{spread30y10y >= 0 ? '+' : ''}{spread30y10y.toFixed(2)}%</span>
                              <span className={`px-2 py-0.5 rounded text-xs font-semibold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30`}>
                                NORMAL 🟢
                              </span>
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                )
              })()}
            </div>
          </div>

          {/* Row 2: Yield Curve + Spreads (45% height) */}
          <div className="flex gap-3 min-h-0" style={{ flex: '0 0 45%' }}>
            {/* Dynamic Yield Curve */}
            <div className="flex-1 bg-slate-900/50 rounded-xl border border-slate-800 p-3 flex flex-col">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <h2 className="text-xl 2xl:text-2xl font-semibold text-slate-200">Dynamic Yield Curve</h2>
                  <ExpandButton onClick={() => openExpandedChart('yieldCurve')} />
                </div>
                <div className="flex items-center gap-4">
                  {/* Metrics - Chart Specific: Yield Changes */}
                  {panel1Metrics && (
                    <div className="flex items-center gap-3 text-sm text-slate-400">
                      {panel1Metrics.change10Y1M !== null && (
                        <div className="flex items-center gap-1">
                          <span className="text-slate-500">10Y:</span>
                          <span className={`font-mono font-bold ${panel1Metrics.change10Y1M >= 0 ? 'text-red-400' : 'text-green-400'}`}>
                            {panel1Metrics.change10Y1M > 0 ? '+' : ''}{Math.round(panel1Metrics.change10Y1M)} bps (1M)
                          </span>
                        </div>
                      )}
                      {panel1Metrics.change10Y1Y !== null && (
                        <div className="flex items-center gap-1">
                          <span className={`font-mono font-bold ${panel1Metrics.change10Y1Y >= 0 ? 'text-red-400' : 'text-green-400'}`}>
                            {panel1Metrics.change10Y1Y > 0 ? '+' : ''}{Math.round(panel1Metrics.change10Y1Y)} bps (1Y)
                          </span>
                        </div>
                      )}
                    </div>
                  )}
                  {/* Legend - Rightmost */}
                  <div className="flex items-center gap-3 text-[15px]">
                    <div className="flex items-center gap-1">
                      <div className="w-2 h-0.5 bg-green-500"></div>
                      <span className="text-slate-400">Current</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <div className="w-2 h-0.5 bg-blue-500" style={{ opacity: 0.7 }}></div>
                      <span className="text-slate-400">1M Ago</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <div className="w-2 h-0.5 bg-purple-500" style={{ opacity: 0.5 }}></div>
                      <span className="text-slate-400">1Y Ago</span>
                    </div>
                  </div>
                </div>
              </div>
              <div className="flex-1 min-h-0">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={snapshotData} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                    <XAxis 
                      dataKey="maturity" 
                      stroke="#9ca3af" 
                      tick={{ fill: '#9ca3af', fontSize: 15 }}
                    />
                    <YAxis 
                      stroke="#9ca3af" 
                      tick={{ fill: '#9ca3af', fontSize: 15 }}
                      domain={['auto', 'auto']}
                      width={45}
                    />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: 17 }}
                      content={({ active, payload }) => {
                        if (!active || !payload || payload.length === 0) return null
                        
                        const data = payload[0]?.payload as { maturity: string; maturityMonths: number; current: number | null; oneMonth: number | null; oneYear: number | null }
                        
                        if (!data) return null
                        
                        const { maturity, maturityMonths, current, oneMonth, oneYear } = data
                        
                        // Calculate changes (in basis points)
                        const change1M = current !== null && oneMonth !== null ? (current - oneMonth) * 100 : null
                        const change1Y = current !== null && oneYear !== null ? (current - oneYear) * 100 : null
                        
                        // Get yields for key maturities to calculate spreads
                        const getYield = (maturityMonths: number, snapshot: YieldCurveSnapshot | null | undefined) => {
                          if (!snapshot) return null
                          return snapshot.points?.find(p => p.maturityMonths === maturityMonths)?.yieldValue ?? null
                        }
                        
                        const current3M = getYield(3, analysis.current)
                        const current2Y = getYield(24, analysis.current)
                        const current10Y = getYield(120, analysis.current)
                        const current30Y = getYield(360, analysis.current)
                        
                        // Calculate relevant spreads based on maturity
                        const getRelevantSpreads = () => {
                          if (maturityMonths === 3) {
                            // 3M - show 10Y-3M spread
                            if (current3M !== null && current10Y !== null) {
                              const spread = current10Y - current3M
                              return [{
                                label: '10Y-3M',
                                value: spread,
                                isKey: true,
                              }]
                            }
                          } else if (maturityMonths === 24) {
                            // 2Y - show 10Y-2Y and 2Y-3M spreads
                            const spreads = []
                            if (current2Y !== null && current10Y !== null) {
                              spreads.push({
                                label: '10Y-2Y',
                                value: current10Y - current2Y,
                                isKey: true,
                              })
                            }
                            if (current2Y !== null && current3M !== null) {
                              spreads.push({
                                label: '2Y-3M',
                                value: current2Y - current3M,
                                isKey: false,
                              })
                            }
                            return spreads
                          } else if (maturityMonths === 120) {
                            // 10Y - show 10Y-3M, 10Y-2Y, 30Y-10Y spreads
                            const spreads = []
                            if (current10Y !== null && current3M !== null) {
                              spreads.push({
                                label: '10Y-3M',
                                value: current10Y - current3M,
                                isKey: true,
                              })
                            }
                            if (current10Y !== null && current2Y !== null) {
                              spreads.push({
                                label: '10Y-2Y',
                                value: current10Y - current2Y,
                                isKey: true,
                              })
                            }
                            if (current10Y !== null && current30Y !== null) {
                              spreads.push({
                                label: '30Y-10Y',
                                value: current30Y - current10Y,
                                isKey: false,
                              })
                            }
                            return spreads
                          } else if (maturityMonths === 360) {
                            // 30Y - show 30Y-10Y spread
                            if (current30Y !== null && current10Y !== null) {
                              return [{
                                label: '30Y-10Y',
                                value: current30Y - current10Y,
                                isKey: false,
                              }]
                            }
                          }
                          return []
                        }
                        
                        const relevantSpreads = getRelevantSpreads()
                        const isKeyMaturity = [3, 24, 120, 360].includes(maturityMonths)
                        
                        return (
                          <div className="bg-slate-800 border border-slate-600 rounded-lg p-3 shadow-xl text-sm">
                            <p className="text-slate-200 font-semibold mb-2 text-base">Maturity: {maturity}</p>
                            
                            {/* Current yield with change indicators */}
                            {current !== null && (
                              <div className="mb-2">
                                <div className="flex justify-between items-center mb-1">
                                  <span className="text-green-400 font-semibold">Current:</span>
                                  <span className="font-mono text-green-300 font-bold">{current.toFixed(2)}%</span>
                                </div>
                                {change1M !== null && (
                                  <div className="flex justify-between items-center text-xs ml-2">
                                    <span className="text-slate-400">vs 1M:</span>
                                    <span className={`font-mono font-semibold ${change1M >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                      {change1M >= 0 ? '↗' : '↘'} {Math.abs(change1M).toFixed(0)} bps
                                    </span>
                                  </div>
                                )}
                                {change1Y !== null && (
                                  <div className="flex justify-between items-center text-xs ml-2">
                                    <span className="text-slate-400">vs 1Y:</span>
                                    <span className={`font-mono font-semibold ${change1Y >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                      {change1Y >= 0 ? '↗' : '↘'} {Math.abs(change1Y).toFixed(0)} bps
                                    </span>
                                  </div>
                                )}
                              </div>
                            )}
                            
                            {/* Historical values */}
                            {(oneMonth !== null || oneYear !== null) && (
                              <div className="border-t border-slate-600 pt-2 mt-2 space-y-1">
                                {oneMonth !== null && (
                                  <div className="flex justify-between items-center">
                                    <span className="text-blue-400">1 Month Ago:</span>
                                    <span className="font-mono text-blue-300">{oneMonth.toFixed(2)}%</span>
                                  </div>
                                )}
                                {oneYear !== null && (
                                  <div className="flex justify-between items-center">
                                    <span className="text-purple-400">1 Year Ago:</span>
                                    <span className="font-mono text-purple-300">{oneYear.toFixed(2)}%</span>
                                  </div>
                                )}
                              </div>
                            )}
                            
                            {/* Key spreads for important maturities */}
                            {isKeyMaturity && relevantSpreads.length > 0 && (
                              <div className="border-t border-slate-600 pt-2 mt-2">
                                <div className="text-xs text-slate-400 mb-1">Key Spreads:</div>
                                {relevantSpreads.map((spread, idx) => (
                                  <div key={idx} className="flex justify-between items-center">
                                    <span className={`${spread.isKey ? 'text-amber-400 font-semibold' : 'text-slate-400'}`}>
                                      {spread.label}:
                                    </span>
                                    <span className={`font-mono ${spread.value < 0 ? 'text-red-400' : spread.value < 0.5 ? 'text-orange-400' : 'text-emerald-400'}`}>
                                      {spread.value.toFixed(2)}%
                                    </span>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="oneYear"
                      stroke={COLORS.oneYear}
                      strokeWidth={2}
                      strokeDasharray="5 5"
                      strokeOpacity={0.5}
                      dot={{ r: 2, fill: COLORS.oneYear, strokeWidth: 0 }}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="oneMonth"
                      stroke={COLORS.oneMonth}
                      strokeWidth={2}
                      strokeDasharray="3 3"
                      strokeOpacity={0.7}
                      dot={{ r: 2, fill: COLORS.oneMonth, strokeWidth: 0 }}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="current"
                      stroke={COLORS.current}
                      strokeWidth={3}
                      dot={{ r: 3, fill: COLORS.current, strokeWidth: 2, stroke: '#fff' }}
                      connectNulls
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Yield Curve Spreads */}
            <div className="flex-1 bg-slate-900/50 rounded-xl border border-slate-800 p-3 flex flex-col">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <h2 className="text-xl 2xl:text-2xl font-semibold text-slate-200">Yield Curve Spreads</h2>
                  <ExpandButton onClick={() => openExpandedChart('spreads')} />
                </div>
                <div className="flex items-center gap-4">
                  {/* Metrics - Chart Specific: Inversion Details & Historical Context */}
                  {panel2Metrics && (
                    <div className="flex items-center gap-3 text-sm text-slate-400">
                      {/* Inversion Status */}
                      {panel2Metrics.isInverted10y3m && panel2Metrics.inversionDays10y3m > 0 && (
                        <div className="flex items-center gap-1">
                          <span className="text-red-400 font-bold">🔴 INVERTED ({panel2Metrics.inversionDays10y3m}d)</span>
                        </div>
                      )}
                      {/* Spread Changes */}
                      {panel2Metrics.change10y3m1M !== null && (
                        <>
                          <span className="text-slate-600">|</span>
                          <div className="flex items-center gap-1">
                            <span className="text-slate-500">10Y-3M:</span>
                            <span className={`font-mono font-bold ${panel2Metrics.change10y3m1M >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                              {panel2Metrics.change10y3m1M > 0 ? '+' : ''}{Math.round(panel2Metrics.change10y3m1M)} bps (1M)
                            </span>
                          </div>
                        </>
                      )}
                      {/* Percentile */}
                      {panel2Metrics.percentile10y3m !== null && (
                        <div className="flex items-center gap-1">
                          <span className="text-slate-500">10Y-3M:</span>
                          <span className={`font-mono font-bold ${
                            panel2Metrics.percentile10y3m < 20 ? 'text-red-400' : 
                            panel2Metrics.percentile10y3m < 40 ? 'text-yellow-400' : 'text-green-400'
                          }`}>
                            {panel2Metrics.percentile10y3m}th %ile
                          </span>
                        </div>
                      )}
                    </div>
                  )}
                  {/* Legend - Rightmost */}
                  <div className="flex items-center gap-3 text-[15px]">
                    <div className="flex items-center gap-1">
                      <div className="w-2 h-0.5 bg-amber-500"></div>
                      <span className="text-slate-400">10Y-2Y</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <div className="w-2 h-0.5 bg-red-500"></div>
                      <span className="text-slate-400">10Y-3M</span>
                    </div>
                  </div>
                </div>
              </div>
              <div className="flex-1 min-h-0">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={spreadData} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                    <XAxis 
                      dataKey="date" 
                      stroke="#9ca3af" 
                      tick={{ fill: '#9ca3af', fontSize: 14 }}
                      interval={Math.floor(spreadData.length / 8)}
                    />
                    <YAxis 
                      stroke="#9ca3af" 
                      tick={{ fill: '#9ca3af', fontSize: 15 }}
                      domain={['auto', 'auto']}
                      width={35}
                    />
                    <ReferenceLine 
                      y={0} 
                      stroke="#ef4444" 
                      strokeWidth={2}
                      strokeDasharray="5 5"
                    />
                    <ReferenceArea
                      y1={0}
                      y2={-3}
                      fill="#ef4444"
                      fillOpacity={0.1}
                    />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: 17 }}
                      content={({ active, payload }) => {
                        if (!active || !payload || payload.length === 0) return null
                        
                        const data = payload[0]?.payload as {
                          date: string
                          fullDate: string
                          spread10y2y: number | null
                          spread10y3m: number | null
                          isInverted10y2y: boolean
                          isInverted10y3m: boolean
                        }
                        
                        if (!data) return null
                        
                        const { date, fullDate, spread10y2y, spread10y3m, isInverted10y2y, isInverted10y3m } = data
                        
                        // Format the full date nicely
                        const formattedDate = fullDate ? new Date(fullDate).toLocaleDateString('en-US', { 
                          month: 'long', 
                          day: 'numeric',
                          year: 'numeric' 
                        }) : date
                        
                        // Find current index to calculate change from previous point
                        const currentIndex = spreadData.findIndex(d => d.fullDate === fullDate)
                        const prevData = currentIndex > 0 ? spreadData[currentIndex - 1] : null
                        
                        // Calculate changes (in basis points)
                        const change10y2y = spread10y2y !== null && prevData && prevData.spread10y2y !== null 
                          ? (spread10y2y - prevData.spread10y2y) * 100 
                          : null
                        const change10y3m = spread10y3m !== null && prevData && prevData.spread10y3m !== null 
                          ? (spread10y3m - prevData.spread10y3m) * 100 
                          : null
                        
                        // Determine trend direction
                        const getTrendLabel = (change: number | null) => {
                          if (change === null) return null
                          if (change > 5) return 'steepening'
                          if (change < -5) return 'flattening'
                          if (change > 0) return 'widening'
                          return 'narrowing'
                        }
                        
                        return (
                          <div className="bg-slate-800 border border-slate-600 rounded-lg p-3 shadow-xl text-sm">
                            <p className="text-slate-200 font-semibold mb-3 text-base">📅 {formattedDate}</p>
                            
                            {/* 10Y-3M Spread */}
                            {spread10y3m !== null && (
                              <div className="mb-3">
                                <div className="flex justify-between items-center mb-1">
                                  <span className="text-red-400 font-semibold">10Y-3M Spread:</span>
                                  <span className={`font-mono font-bold ${
                                    isInverted10y3m ? 'text-red-400' : 'text-emerald-400'
                                  }`}>
                                    {spread10y3m.toFixed(2)}%
                                  </span>
                                </div>
                                <div className="flex items-center gap-2 text-xs">
                                  <span className={`px-2 py-0.5 rounded ${
                                    isInverted10y3m 
                                      ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                      : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                                  } font-semibold`}>
                                    {isInverted10y3m ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                                  </span>
                                  {change10y3m !== null && (
                                    <span className={`font-mono ${
                                      change10y3m >= 0 ? 'text-green-400' : 'text-red-400'
                                    }`}>
                                      {change10y3m >= 0 ? '↗' : '↘'} {Math.abs(change10y3m).toFixed(0)} bps ({getTrendLabel(change10y3m)})
                                    </span>
                                  )}
                                </div>
                                {isInverted10y3m && (
                                  <div className="text-xs text-amber-400 mt-1 ml-2">
                                    ⚠️ Recession Warning (Estrella-Mishkin Indicator)
                                  </div>
                                )}
                              </div>
                            )}
                            
                            {/* 10Y-2Y Spread */}
                            {spread10y2y !== null && (
                              <div className={spread10y3m !== null ? 'border-t border-slate-600 pt-3' : ''}>
                                <div className="flex justify-between items-center mb-1">
                                  <span className="text-amber-400 font-semibold">10Y-2Y Spread:</span>
                                  <span className={`font-mono font-bold ${
                                    isInverted10y2y ? 'text-red-400' : 'text-emerald-400'
                                  }`}>
                                    {spread10y2y.toFixed(2)}%
                                  </span>
                                </div>
                                <div className="flex items-center gap-2 text-xs">
                                  <span className={`px-2 py-0.5 rounded ${
                                    isInverted10y2y 
                                      ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                      : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                                  } font-semibold`}>
                                    {isInverted10y2y ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                                  </span>
                                  {change10y2y !== null && (
                                    <span className={`font-mono ${
                                      change10y2y >= 0 ? 'text-green-400' : 'text-red-400'
                                    }`}>
                                      {change10y2y >= 0 ? '↗' : '↘'} {Math.abs(change10y2y).toFixed(0)} bps ({getTrendLabel(change10y2y)})
                                    </span>
                                  )}
                                </div>
                                {isInverted10y2y && (
                                  <div className="text-xs text-amber-400 mt-1 ml-2">
                                    ⚠️ Curve Inversion Signal
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        )
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="spread10y2y"
                      stroke={COLORS.spread10y2y}
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="spread10y3m"
                      stroke={COLORS.spread10y3m}
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
          </div>
        </main>

        {/* Help Side Panel */}
        <div className={`h-full bg-slate-900 border-l border-slate-700 flex flex-col transition-all duration-300 ${showHelp ? 'w-[20%] min-w-[320px]' : 'w-0 min-w-0 overflow-hidden'}`}>
          {showHelp && (
            <>
              {/* Panel Header */}
              <div className="flex-shrink-0 border-b border-slate-700 p-3 flex items-center justify-between bg-slate-800/50">
                <div className="flex items-center gap-2">
                  <span className="text-lg">📊</span>
                  <h2 className="text-sm font-bold text-amber-400">Yield Curve Guide</h2>
                </div>
                <button 
                  onClick={() => setShowHelp(false)}
                  className="text-slate-400 hover:text-white transition-colors p-1 hover:bg-slate-700 rounded"
                  title="Close help panel"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 5l7 7-7 7M5 5l7 7-7 7" />
                  </svg>
                </button>
              </div>

              {/* Content Area */}
              <div className="flex-1 overflow-y-auto p-4 space-y-4 text-base text-slate-300">
              <div>
                <h3 className="text-xl 2xl:text-2xl font-bold text-amber-400 mb-2">What is the Yield Curve?</h3>
                <p className="text-sm text-slate-300 leading-relaxed">
                  The yield curve plots Treasury bond yields across maturities from 3 months to 30 years. 
                  Its shape reflects market expectations about future interest rates, inflation, and economic growth. 
                  Changes in the curve's shape signal shifts in economic outlook.
                </p>
              </div>
              
              <div>
                <h3 className="text-xl 2xl:text-2xl font-bold text-amber-400 mb-2">Key Spreads</h3>
                <div className="space-y-2 text-sm">
                  <div>
                    <p className="text-red-400 font-semibold mb-1 text-base">10Y-3M Spread (Estrella-Mishkin Indicator)</p>
                    <p className="text-slate-300 leading-relaxed">
                      The most reliable recession predictor. When inverted (negative), it signals high recession 
                      probability within 12-18 months. Has predicted every recession since 1970 with ~70% accuracy. 
                      Watch for un-inversion (spread turning positive) as the final signal before recession begins.
                    </p>
                  </div>
                  <div>
                    <p className="text-amber-400 font-semibold mb-1 text-base">10Y-2Y Spread</p>
                    <p className="text-slate-300 leading-relaxed">
                      Widely tracked intermediate-term indicator. Inversion signals curve inversion and often 
                      precedes economic slowdowns. Less reliable than 10Y-3M but still meaningful for curve dynamics.
                    </p>
                  </div>
                </div>
              </div>
              
              <div>
                <h3 className="text-xl 2xl:text-2xl font-bold text-green-400 mb-1">Normal Curve</h3>
                <p className="text-sm text-slate-300 leading-relaxed">
                  Upward-sloping: Long-term yields exceed short-term yields. Reflects healthy economic growth 
                  expectations, normal term premium, and standard monetary policy environment.
                </p>
              </div>
              
              <div>
                <h3 className="text-xl 2xl:text-2xl font-bold text-yellow-400 mb-1">Flat Curve</h3>
                <p className="text-sm text-slate-300 leading-relaxed">
                  Minimal difference between long and short-term yields. Signals economic uncertainty, 
                  potential policy transition, or market expectations of economic slowdown.
                </p>
              </div>
              
              <div>
                <h3 className="text-xl 2xl:text-2xl font-bold text-red-400 mb-1">Inverted Curve</h3>
                <p className="text-sm text-slate-300 leading-relaxed">
                  Downward-sloping: Short-term yields exceed long-term yields. Historically precedes recessions 
                  by 12-18 months. The deeper and longer the inversion, the stronger the recession signal. 
                  Duration and depth both matter for recession probability.
                </p>
              </div>
              
              <div>
                <h3 className="text-xl 2xl:text-2xl font-bold text-cyan-400 mb-1">Steep Curve</h3>
                <p className="text-sm text-slate-300 leading-relaxed">
                  Unusually wide positive spread between long and short rates. Often seen during economic 
                  recovery phases when monetary policy is accommodative and growth expectations are rising.
                </p>
              </div>
              
              <div>
                <h3 className="text-xl 2xl:text-2xl font-bold text-slate-200 mb-2">Reading the Charts</h3>
                <div className="space-y-2 text-sm">
                  <div>
                    <p className="text-slate-300 font-semibold mb-1 text-base">Dynamic Yield Curve</p>
                    <p className="text-slate-300 leading-relaxed">
                      Shows current curve vs 1 month and 1 year ago. Tooltip displays yields, changes in basis 
                      points, and key spreads for critical maturities. Hover over any point to see detailed metrics.
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-300 font-semibold mb-1 text-base">Yield Curve Spreads</p>
                    <p className="text-slate-300 leading-relaxed">
                      Historical tracking of 10Y-3M and 10Y-2Y spreads. Tooltip shows date, spread values, 
                      inversion status, and change trends. Red shading indicates inversion zone below zero.
                    </p>
                  </div>
                  <div>
                    <p className="text-slate-300 font-semibold mb-1 text-base">Yield Surface Heatmap</p>
                    <p className="text-slate-300 leading-relaxed">
                      5-year view of yield evolution across all maturities. Color intensity shows yield level. 
                      Hover over any cell to see the full yield curve for that date, key spreads, curve shape classification, 
                      and historical context including comparison to current yields and percentile ranking.
                    </p>
                  </div>
                </div>
              </div>
              </div>
          </>
        )}
        </div>
      </div>

      {/* Fullscreen Chart Modal */}
      {expandedChart && (
        <FullscreenChartModal
          chartType={expandedChart}
          analysis={analysis}
          snapshotData={snapshotData}
          spreadData={spreadData}
          heatmapData={heatmapData}
          hoveredCell={hoveredCell}
          setHoveredCell={setHoveredCell}
          heatmapRef={heatmapRef}
          panel1Metrics={panel1Metrics}
          panel2Metrics={panel2Metrics}
          panel3Metrics={panel3Metrics}
          onClose={closeExpandedChart}
        />
      )}
    </div>
  )
}

// Fullscreen Chart Modal Component
interface FullscreenChartModalProps {
  chartType: 'heatmap' | 'yieldCurve' | 'spreads'
  analysis: YieldCurveAnalysis | undefined
  snapshotData: any[]
  spreadData: any[]
  heatmapData: any[]
  hoveredCell: { rowIndex: number; maturity: number; x: number; y: number } | null
  setHoveredCell: (cell: { rowIndex: number; maturity: number; x: number; y: number } | null) => void
  heatmapRef?: React.RefObject<HTMLDivElement>
  panel1Metrics: any
  panel2Metrics: any
  panel3Metrics: any
  onClose: () => void
}

function FullscreenChartModal({
  chartType,
  analysis,
  snapshotData,
  spreadData,
  heatmapData,
  hoveredCell,
  setHoveredCell,
  panel1Metrics,
  panel2Metrics,
  panel3Metrics,
  onClose,
}: FullscreenChartModalProps) {
  const fullscreenHeatmapRef = useRef<HTMLDivElement>(null)
  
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
      case 'heatmap':
        return 'Yield Surface Heatmap'
      case 'yieldCurve':
        return 'Dynamic Yield Curve'
      case 'spreads':
        return 'Yield Curve Spreads'
    }
  }

  const getChartColor = () => {
    switch (chartType) {
      case 'heatmap':
        return 'text-slate-200'
      case 'yieldCurve':
        return 'text-slate-200'
      case 'spreads':
        return 'text-slate-200'
    }
  }

  return (
    <div className="fixed top-[64px] md:top-[72px] left-0 right-0 bottom-0 z-50 bg-slate-950 flex flex-col shadow-2xl">
      {/* Header */}
      <div className="flex-shrink-0 bg-slate-900 border-b border-slate-800 px-6 py-4 flex items-center justify-between">
        <h2 className={`text-2xl font-bold ${getChartColor()}`}>{getChartTitle()}</h2>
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

      {/* Chart Container */}
      <div className="flex-1 p-6 overflow-hidden">
        {chartType === 'yieldCurve' && snapshotData.length > 0 && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={snapshotData} margin={{ top: 20, right: 30, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis 
                  dataKey="maturity" 
                  stroke="#9ca3af" 
                  tick={{ fill: '#9ca3af', fontSize: 16 }}
                />
                <YAxis 
                  stroke="#9ca3af" 
                  tick={{ fill: '#9ca3af', fontSize: 16 }}
                  label={{ value: 'Yield %', angle: -90, position: 'insideLeft', fill: '#9ca3af', fontSize: 16 }}
                  domain={['auto', 'auto']}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '17px' }}
                  content={({ active, payload }) => {
                    if (!active || !payload || payload.length === 0) return null
                    
                    const data = payload[0]?.payload as { maturity: string; maturityMonths: number; current: number | null; oneMonth: number | null; oneYear: number | null }
                    
                    if (!data) return null
                    
                    const { maturity, maturityMonths, current, oneMonth, oneYear } = data
                    
                    // Calculate changes (in basis points)
                    const change1M = current !== null && oneMonth !== null ? (current - oneMonth) * 100 : null
                    const change1Y = current !== null && oneYear !== null ? (current - oneYear) * 100 : null
                    
                    // Get yields for key maturities to calculate spreads
                    const getYield = (maturityMonths: number, snapshot: YieldCurveSnapshot | null | undefined) => {
                      if (!snapshot) return null
                      return snapshot.points?.find(p => p.maturityMonths === maturityMonths)?.yieldValue ?? null
                    }
                    
                    const current3M = getYield(3, analysis?.current)
                    const current2Y = getYield(24, analysis?.current)
                    const current10Y = getYield(120, analysis?.current)
                    const current30Y = getYield(360, analysis?.current)
                    
                    // Calculate relevant spreads based on maturity
                    const getRelevantSpreads = () => {
                      if (maturityMonths === 3) {
                        // 3M - show 10Y-3M spread
                        if (current3M !== null && current10Y !== null) {
                          const spread = current10Y - current3M
                          return [{
                            label: '10Y-3M',
                            value: spread,
                            isKey: true,
                          }]
                        }
                      } else if (maturityMonths === 24) {
                        // 2Y - show 10Y-2Y and 2Y-3M spreads
                        const spreads = []
                        if (current2Y !== null && current10Y !== null) {
                          spreads.push({
                            label: '10Y-2Y',
                            value: current10Y - current2Y,
                            isKey: true,
                          })
                        }
                        if (current2Y !== null && current3M !== null) {
                          spreads.push({
                            label: '2Y-3M',
                            value: current2Y - current3M,
                            isKey: false,
                          })
                        }
                        return spreads
                      } else if (maturityMonths === 120) {
                        // 10Y - show 10Y-3M, 10Y-2Y, 30Y-10Y spreads
                        const spreads = []
                        if (current10Y !== null && current3M !== null) {
                          spreads.push({
                            label: '10Y-3M',
                            value: current10Y - current3M,
                            isKey: true,
                          })
                        }
                        if (current10Y !== null && current2Y !== null) {
                          spreads.push({
                            label: '10Y-2Y',
                            value: current10Y - current2Y,
                            isKey: true,
                          })
                        }
                        if (current10Y !== null && current30Y !== null) {
                          spreads.push({
                            label: '30Y-10Y',
                            value: current30Y - current10Y,
                            isKey: false,
                          })
                        }
                        return spreads
                      } else if (maturityMonths === 360) {
                        // 30Y - show 30Y-10Y spread
                        if (current30Y !== null && current10Y !== null) {
                          return [{
                            label: '30Y-10Y',
                            value: current30Y - current10Y,
                            isKey: false,
                          }]
                        }
                      }
                      return []
                    }
                    
                    const relevantSpreads = getRelevantSpreads()
                    const isKeyMaturity = [3, 24, 120, 360].includes(maturityMonths)
                    
                    return (
                      <div className="bg-slate-800 border border-slate-600 rounded-lg p-3 shadow-xl text-sm">
                        <p className="text-slate-200 font-semibold mb-2 text-base">Maturity: {maturity}</p>
                        
                        {/* Current yield with change indicators */}
                        {current !== null && (
                          <div className="mb-2">
                            <div className="flex justify-between items-center mb-1">
                              <span className="text-green-400 font-semibold">Current:</span>
                              <span className="font-mono text-green-300 font-bold">{current.toFixed(2)}%</span>
                            </div>
                            {change1M !== null && (
                              <div className="flex justify-between items-center text-xs ml-2">
                                <span className="text-slate-400">vs 1M:</span>
                                <span className={`font-mono font-semibold ${change1M >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                  {change1M >= 0 ? '↗' : '↘'} {Math.abs(change1M).toFixed(0)} bps
                                </span>
                              </div>
                            )}
                            {change1Y !== null && (
                              <div className="flex justify-between items-center text-xs ml-2">
                                <span className="text-slate-400">vs 1Y:</span>
                                <span className={`font-mono font-semibold ${change1Y >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                  {change1Y >= 0 ? '↗' : '↘'} {Math.abs(change1Y).toFixed(0)} bps
                                </span>
                              </div>
                            )}
                          </div>
                        )}
                        
                        {/* Historical values */}
                        {(oneMonth !== null || oneYear !== null) && (
                          <div className="border-t border-slate-600 pt-2 mt-2 space-y-1">
                            {oneMonth !== null && (
                              <div className="flex justify-between items-center">
                                <span className="text-blue-400">1 Month Ago:</span>
                                <span className="font-mono text-blue-300">{oneMonth.toFixed(2)}%</span>
                              </div>
                            )}
                            {oneYear !== null && (
                              <div className="flex justify-between items-center">
                                <span className="text-purple-400">1 Year Ago:</span>
                                <span className="font-mono text-purple-300">{oneYear.toFixed(2)}%</span>
                              </div>
                            )}
                          </div>
                        )}
                        
                        {/* Key spreads for important maturities */}
                        {isKeyMaturity && relevantSpreads.length > 0 && (
                          <div className="border-t border-slate-600 pt-2 mt-2">
                            <div className="text-xs text-slate-400 mb-1">Key Spreads:</div>
                            {relevantSpreads.map((spread, idx) => (
                              <div key={idx} className="flex justify-between items-center">
                                <span className={`${spread.isKey ? 'text-amber-400 font-semibold' : 'text-slate-400'}`}>
                                  {spread.label}:
                                </span>
                                <span className={`font-mono ${spread.value < 0 ? 'text-red-400' : spread.value < 0.5 ? 'text-orange-400' : 'text-emerald-400'}`}>
                                  {spread.value.toFixed(2)}%
                                </span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="oneYear"
                  stroke={COLORS.oneYear}
                  strokeWidth={2}
                  strokeDasharray="5 5"
                  strokeOpacity={0.6}
                  dot={{ r: 3, fill: COLORS.oneYear, strokeWidth: 0 }}
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey="oneMonth"
                  stroke={COLORS.oneMonth}
                  strokeWidth={2}
                  strokeDasharray="3 3"
                  strokeOpacity={0.7}
                  dot={{ r: 2, fill: COLORS.oneMonth, strokeWidth: 0 }}
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey="current"
                  stroke={COLORS.current}
                  strokeWidth={4}
                  dot={{ r: 4, fill: COLORS.current, strokeWidth: 2, stroke: '#fff' }}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartType === 'spreads' && spreadData.length > 0 && (
          <div className="h-full w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={spreadData} margin={{ top: 20, right: 30, left: 20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis 
                  dataKey="date" 
                  stroke="#9ca3af" 
                  tick={{ fill: '#9ca3af', fontSize: 16 }}
                  interval={Math.floor(spreadData.length / 12)}
                />
                <YAxis 
                  stroke="#9ca3af" 
                  tick={{ fill: '#9ca3af', fontSize: 16 }}
                  label={{ value: 'Spread %', angle: -90, position: 'insideLeft', fill: '#9ca3af', fontSize: 16 }}
                  domain={['auto', 'auto']}
                  width={50}
                />
                <ReferenceLine 
                  y={0} 
                  stroke="#ef4444" 
                  strokeWidth={3}
                  strokeDasharray="5 5"
                />
                <ReferenceArea
                  y1={0}
                  y2={-3}
                  fill="#ef4444"
                  fillOpacity={0.15}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', fontSize: '17px' }}
                  content={({ active, payload }) => {
                    if (!active || !payload || payload.length === 0) return null
                    
                    const data = payload[0]?.payload as {
                      date: string
                      fullDate: string
                      spread10y2y: number | null
                      spread10y3m: number | null
                      isInverted10y2y: boolean
                      isInverted10y3m: boolean
                    }
                    
                    if (!data) return null
                    
                    const { date, fullDate, spread10y2y, spread10y3m, isInverted10y2y, isInverted10y3m } = data
                    
                    // Format the full date nicely
                    const formattedDate = fullDate ? new Date(fullDate).toLocaleDateString('en-US', { 
                      month: 'long', 
                      day: 'numeric',
                      year: 'numeric' 
                    }) : date
                    
                    // Find current index to calculate change from previous point
                    const currentIndex = spreadData.findIndex(d => d.fullDate === fullDate)
                    const prevData = currentIndex > 0 ? spreadData[currentIndex - 1] : null
                    
                    // Calculate changes (in basis points)
                    const change10y2y = spread10y2y !== null && prevData && prevData.spread10y2y !== null 
                      ? (spread10y2y - prevData.spread10y2y) * 100 
                      : null
                    const change10y3m = spread10y3m !== null && prevData && prevData.spread10y3m !== null 
                      ? (spread10y3m - prevData.spread10y3m) * 100 
                      : null
                    
                    // Determine trend direction
                    const getTrendLabel = (change: number | null) => {
                      if (change === null) return null
                      if (change > 5) return 'steepening'
                      if (change < -5) return 'flattening'
                      if (change > 0) return 'widening'
                      return 'narrowing'
                    }
                    
                    return (
                      <div className="bg-slate-800 border border-slate-600 rounded-lg p-3 shadow-xl text-sm">
                        <p className="text-slate-200 font-semibold mb-3 text-base">📅 {formattedDate}</p>
                        
                        {/* 10Y-3M Spread */}
                        {spread10y3m !== null && (
                          <div className="mb-3">
                            <div className="flex justify-between items-center mb-1">
                              <span className="text-red-400 font-semibold">10Y-3M Spread:</span>
                              <span className={`font-mono font-bold ${
                                isInverted10y3m ? 'text-red-400' : 'text-emerald-400'
                              }`}>
                                {spread10y3m.toFixed(2)}%
                              </span>
                            </div>
                            <div className="flex items-center gap-2 text-xs">
                              <span className={`px-2 py-0.5 rounded ${
                                isInverted10y3m 
                                  ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                              } font-semibold`}>
                                {isInverted10y3m ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                              </span>
                              {change10y3m !== null && (
                                <span className={`font-mono ${
                                  change10y3m >= 0 ? 'text-green-400' : 'text-red-400'
                                }`}>
                                  {change10y3m >= 0 ? '↗' : '↘'} {Math.abs(change10y3m).toFixed(0)} bps ({getTrendLabel(change10y3m)})
                                </span>
                              )}
                            </div>
                            {isInverted10y3m && (
                              <div className="text-xs text-amber-400 mt-1 ml-2">
                                ⚠️ Recession Warning (Estrella-Mishkin Indicator)
                              </div>
                            )}
                          </div>
                        )}
                        
                        {/* 10Y-2Y Spread */}
                        {spread10y2y !== null && (
                          <div className={spread10y3m !== null ? 'border-t border-slate-600 pt-3' : ''}>
                            <div className="flex justify-between items-center mb-1">
                              <span className="text-amber-400 font-semibold">10Y-2Y Spread:</span>
                              <span className={`font-mono font-bold ${
                                isInverted10y2y ? 'text-red-400' : 'text-emerald-400'
                              }`}>
                                {spread10y2y.toFixed(2)}%
                              </span>
                            </div>
                            <div className="flex items-center gap-2 text-xs">
                              <span className={`px-2 py-0.5 rounded ${
                                isInverted10y2y 
                                  ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                  : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                              } font-semibold`}>
                                {isInverted10y2y ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                              </span>
                              {change10y2y !== null && (
                                <span className={`font-mono ${
                                  change10y2y >= 0 ? 'text-green-400' : 'text-red-400'
                                }`}>
                                  {change10y2y >= 0 ? '↗' : '↘'} {Math.abs(change10y2y).toFixed(0)} bps ({getTrendLabel(change10y2y)})
                                </span>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    )
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="spread10y2y"
                  stroke={COLORS.spread10y2y}
                  strokeWidth={3}
                  dot={false}
                  name="10Y-2Y"
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey="spread10y3m"
                  stroke={COLORS.spread10y3m}
                  strokeWidth={3}
                  dot={false}
                  name="10Y-3M"
                  connectNulls
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartType === 'heatmap' && heatmapData.length > 0 && (
          <div className="h-full w-full flex flex-col">
            {/* Heatmap Header Info */}
            {panel3Metrics && (
              <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-700">
                <div className="flex items-center gap-6 text-sm text-slate-400">
                  <div className="flex items-center gap-2">
                    <span className="text-slate-500">Mean:</span>
                    <span className="text-blue-400 font-mono font-bold">{panel3Metrics.meanYield.toFixed(2)}%</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-slate-500">Range:</span>
                    <span className="text-cyan-400 font-mono font-bold">{panel3Metrics.yieldRange.toFixed(2)}%</span>
                  </div>
                </div>
                <div className="flex items-center gap-3 text-base">
                  <span>0%</span>
                  <div className="flex h-3 w-24">
                    {[0, 1, 2, 3, 4, 5, 6].map(v => (
                      <div
                        key={v}
                        className="flex-1"
                        style={{ backgroundColor: `hsl(${200 - (v/6) * 160}, 70%, ${30 + (v/6) * 30}%)` }}
                      />
                    ))}
                  </div>
                  <span>6%+</span>
                </div>
              </div>
            )}
            
            {/* Heatmap */}
            <div ref={fullscreenHeatmapRef} className="flex-1 flex flex-col min-h-0 overflow-auto relative">
              <div className="flex pl-12 pr-12 mb-2">
                <div className="flex-1 flex justify-between text-base text-slate-500 px-1">
                  {(() => {
                    // Always show first date, evenly spaced middle dates, and last date
                    const totalPoints = heatmapData.length
                    if (totalPoints === 0) return []
                    
                    const numLabels = 20
                    const step = Math.max(1, Math.floor(totalPoints / numLabels))
                    const indices = new Set<number>()
                    
                    // Always include first
                    indices.add(0)
                    // Add evenly spaced middle points
                    for (let i = step; i < totalPoints - 1; i += step) {
                      indices.add(i)
                    }
                    // Always include last
                    indices.add(totalPoints - 1)
                    
                    return Array.from(indices).sort((a, b) => a - b).map(i => ({
                      index: i,
                      data: heatmapData[i]
                    }))
                  })().map(({ index, data }) => (
                    <span key={index}>{data.date}</span>
                  ))}
                </div>
              </div>
              <div className="flex-1 flex flex-col">
                {[360, 120, 60, 24, 12, 6, 3].map((maturity, maturityIndex) => (
                  <div key={maturity} className="flex items-center flex-1 min-h-[40px]">
                    <div className="w-12 shrink-0 text-base text-slate-400 text-right pr-3 font-semibold">
                      {MATURITY_LABELS[maturity]}
                    </div>
                    <div className="flex-1 flex h-full pr-12">
                      {heatmapData.map((row, i) => {
                        const value = row[`m${maturity}`] as number | undefined
                        if (value === undefined) return <div key={i} className="flex-1 bg-slate-800" />
                        
                        const intensity = Math.min(1, Math.max(0, value / 6))
                        const hue = 200 - intensity * 160
                        const isHovered = hoveredCell?.rowIndex === i && hoveredCell?.maturity === maturity
                        
                        return (
                          <div
                            key={i}
                            className={`flex-1 cursor-pointer ${isHovered ? 'ring-2 ring-white/70 z-10' : 'hover:ring-1 hover:ring-white/50'}`}
                            style={{ backgroundColor: `hsl(${hue}, 70%, ${30 + intensity * 30}%)` }}
                            onMouseEnter={(e) => {
                              const rect = e.currentTarget.getBoundingClientRect()
                              const containerRect = fullscreenHeatmapRef.current?.getBoundingClientRect()
                              if (containerRect) {
                                setHoveredCell({
                                  rowIndex: i,
                                  maturity,
                                  x: rect.left - containerRect.left,
                                  y: rect.top - containerRect.top
                                })
                              }
                            }}
                            onMouseLeave={() => setHoveredCell(null)}
                          />
                        )
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Hover Tooltip */}
            {hoveredCell && (() => {
              const row = heatmapData[hoveredCell.rowIndex]
              if (!row) return null
              
              const value = row[`m${hoveredCell.maturity}`] as number | undefined
              if (value === undefined) return null

              // Helper functions (same as main component)
              const getCurrentYield = (maturity: number): number | null => {
                if (!analysis?.current?.points) return null
                const point = analysis.current.points.find(p => p.maturityMonths === maturity)
                return point?.yieldValue ?? null
              }

              const getCurveForDate = (rowIndex: number): Map<number, number> => {
                const rowData = heatmapData[rowIndex]
                if (!rowData) return new Map()
                const curve = new Map<number, number>()
                for (const maturity of [3, 6, 12, 24, 60, 120, 360]) {
                  const val = rowData[`m${maturity}`] as number | undefined
                  if (val !== undefined) {
                    curve.set(maturity, val)
                  }
                }
                return curve
              }

              const getHistoricalContext = (maturity: number): { min: number; max: number; values: number[] } => {
                const values: number[] = []
                for (const rowData of heatmapData) {
                  const val = rowData[`m${maturity}`] as number | undefined
                  if (val !== undefined) {
                    values.push(val)
                  }
                }
                if (values.length === 0) return { min: 0, max: 0, values: [] }
                return {
                  min: Math.min(...values),
                  max: Math.max(...values),
                  values: values.sort((a, b) => a - b)
                }
              }

              const calculatePercentile = (value: number, sortedValues: number[]): number => {
                if (sortedValues.length === 0) return 0
                if (sortedValues.length === 1) return value >= sortedValues[0] ? 100 : 0
                const index = sortedValues.findIndex(v => v >= value)
                if (index === -1) return 100
                if (index === 0) return 0
                return (index / (sortedValues.length - 1)) * 100
              }

              const classifyCurveShape = (curve: Map<number, number>): { shape: string; spread10y3m: number | null; spread10y2y: number | null } => {
                const y10 = curve.get(120)
                const y3m = curve.get(3)
                const y2y = curve.get(24)
                
                if (y10 === undefined || y3m === undefined) {
                  return { shape: 'UNKNOWN', spread10y3m: null, spread10y2y: null }
                }
                
                const spread10y3m = y10 - y3m
                const spread10y2y = y2y !== undefined ? y10 - y2y : null
                
                if (spread10y3m < -0.1) {
                  return { shape: 'INVERTED', spread10y3m, spread10y2y }
                } else if (spread10y3m < 0.5) {
                  return { shape: 'FLAT', spread10y3m, spread10y2y }
                } else if (spread10y3m > 2.5) {
                  return { shape: 'STEEP', spread10y3m, spread10y2y }
                } else {
                  return { shape: 'NORMAL', spread10y3m, spread10y2y }
                }
              }

              const currentYield = getCurrentYield(hoveredCell.maturity)
              const changeFromCurrent = currentYield !== null ? (value - currentYield) * 100 : null
              
              const historicalContext = getHistoricalContext(hoveredCell.maturity)
              const percentile = calculatePercentile(value, historicalContext.values)
              
              const curve = getCurveForDate(hoveredCell.rowIndex)
              const curveShape = classifyCurveShape(curve)
              
              const y3m = curve.get(3)
              const y2y = curve.get(24)
              const y10 = curve.get(120)
              const y30 = curve.get(360)
              
              const spread10y3m = y10 !== undefined && y3m !== undefined ? y10 - y3m : null
              const spread10y2y = y10 !== undefined && y2y !== undefined ? y10 - y2y : null
              const spread30y10y = y30 !== undefined && y10 !== undefined ? y30 - y10 : null
              
              const date = new Date(row.fullDate)
              const formattedDate = date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })
              
              const shapeConfig = SHAPE_CONFIG[curveShape.shape] || SHAPE_CONFIG.NORMAL
              
              // Calculate tooltip position
              const tooltipHeight = 450
              const tooltipTop = hoveredCell.y - tooltipHeight - 10
              const minTop = 10
              const maxTop = (fullscreenHeatmapRef.current?.clientHeight || 600) - tooltipHeight - 10
              
              return (
                <div
                  className="absolute z-50 bg-slate-800 border border-slate-600 rounded-lg shadow-2xl p-4 min-w-[320px] max-w-[400px]"
                  style={{
                    left: `${Math.min(hoveredCell.x + 15, (fullscreenHeatmapRef.current?.clientWidth || 800) - 330)}px`,
                    top: `${Math.max(minTop, Math.min(tooltipTop, maxTop))}px`,
                    pointerEvents: 'none'
                  }}
                >
                  {/* Date Header */}
                  <div className="text-sm font-semibold text-slate-300 mb-3 border-b border-slate-700 pb-2 flex items-center justify-between">
                    <span>📅 {formattedDate}</span>
                    <span className={`px-2 py-1 rounded text-xs font-semibold ${shapeConfig.bgColor} ${shapeConfig.color} border ${shapeConfig.color.replace('text-', 'border-').replace('-400', '-500/30')}`}>
                      {shapeConfig.emoji} {curveShape.shape}
                    </span>
                  </div>
                  
                  {/* Primary Metric */}
                  <div className="mb-4">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-lg font-bold text-white">{MATURITY_LABELS[hoveredCell.maturity]} Yield</span>
                      <span className="text-xl font-mono font-bold text-amber-400">{value.toFixed(2)}%</span>
                    </div>
                    
                    {changeFromCurrent !== null && (
                      <div className="flex items-center gap-2 text-sm mb-1">
                        <span className="text-slate-400">vs Current:</span>
                        <span className={`font-mono font-semibold ${changeFromCurrent >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                          {changeFromCurrent >= 0 ? '↗' : '↘'} {Math.abs(changeFromCurrent).toFixed(0)} bps
                        </span>
                      </div>
                    )}
                    
                    <div className="text-xs text-slate-400">
                      Range: {historicalContext.min.toFixed(2)}% - {historicalContext.max.toFixed(2)}% ({percentile.toFixed(0)}th percentile)
                    </div>
                  </div>
                  
                  {/* Full Yield Curve */}
                  <div className="mb-4 border-t border-slate-700 pt-3">
                    <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wide">Full Yield Curve</div>
                    <div className="space-y-1 text-sm">
                      {[3, 6, 12, 24, 60, 120, 360].map(m => {
                        const curveValue = curve.get(m)
                        if (curveValue === undefined) return null
                        const isHovered = m === hoveredCell.maturity
                        return (
                          <div key={m} className={`flex justify-between ${isHovered ? 'text-amber-400 font-semibold' : 'text-slate-300'}`}>
                            <span>{MATURITY_LABELS[m]}:</span>
                            <span className="font-mono">{curveValue.toFixed(2)}%{isHovered ? ' ←' : ''}</span>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                  
                  {/* Key Spreads */}
                  <div className="mb-4 border-t border-slate-700 pt-3">
                    <div className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wide">Key Spreads</div>
                    <div className="space-y-2 text-sm">
                      {spread10y3m !== null && (
                        <div className="flex justify-between items-center">
                          <span className="text-slate-300">10Y-3M:</span>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-slate-200">{spread10y3m >= 0 ? '+' : ''}{spread10y3m.toFixed(2)}%</span>
                            <span className={`px-2 py-0.5 rounded text-xs font-semibold ${
                              spread10y3m < 0 
                                ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                            }`}>
                              {spread10y3m < 0 ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                            </span>
                          </div>
                        </div>
                      )}
                      {spread10y2y !== null && (
                        <div className="flex justify-between items-center">
                          <span className="text-slate-300">10Y-2Y:</span>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-slate-200">{spread10y2y >= 0 ? '+' : ''}{spread10y2y.toFixed(2)}%</span>
                            <span className={`px-2 py-0.5 rounded text-xs font-semibold ${
                              spread10y2y < 0 
                                ? 'bg-red-500/20 text-red-400 border border-red-500/30' 
                                : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                            }`}>
                              {spread10y2y < 0 ? 'INVERTED 🔴' : 'NORMAL 🟢'}
                            </span>
                          </div>
                        </div>
                      )}
                      {spread30y10y !== null && (
                        <div className="flex justify-between items-center">
                          <span className="text-slate-300">30Y-10Y:</span>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-slate-200">{spread30y10y >= 0 ? '+' : ''}{spread30y10y.toFixed(2)}%</span>
                            <span className="px-2 py-0.5 rounded text-xs font-semibold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
                              NORMAL 🟢
                            </span>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )
            })()}
          </div>
        )}
      </div>
    </div>
  )
}
