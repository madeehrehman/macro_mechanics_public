import { useState, useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import {
  ScatterChart,
  Scatter,
  Line,
  ComposedChart,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  ReferenceArea,
  Cell,
  Brush,
} from 'recharts'

// Types
interface ChartCDataPoint {
  date: string
  moveIndex: number
  tltReturn: number
  tenYearYield: number
  yieldBand: string
  spyReturn?: number | null
  spyClose?: number | null
  correlation20d?: number | null
  regime?: string | null
  fedFunds?: number | null
  yield2y?: number | null
  cpiYoy?: number | null
  spread2y10y?: number | null
  spread3m10y?: number | null
  vix?: number | null
  tltPrice?: number | null
}

interface MoveTltDivergence {
  timestamp: string
  moveIndex: number
  tltPrice: number
  tltDailyReturn: number
  correlation20d: number
  tlt52wLow: number
  tlt52wHigh: number
  divergenceSignal: string | null
  yieldBand: string
}

interface WealthEffectAnalysis {
  asOf: string
  currentDivergence: MoveTltDivergence | null
  chartCData: ChartCDataPoint[]
}

// NEW: Macro RL Agent regime types
interface RegimeProbability {
  regime: string
  probability: number
  color: string
}

interface RegimeFeature {
  feature: string
  value: number
}

interface CurrentRegimeResponse {
  regime: string
  regime_description: string
  regime_color: string
  confidence: number
  probabilities: RegimeProbability[]
  top_features: RegimeFeature[]
  timestamp: string
  model_info: Record<string, string>
}

interface RegimeHistoryPoint {
  date: string
  regime: string
  confidence: number
  color: string
}

interface RegimeHistoryResponse {
  history: RegimeHistoryPoint[]
  regime_counts: Record<string, number>
  date_range: { start: string; end: string }
}

// MOVE level colors
const MOVE_LEVEL_COLORS = {
  low: '#22c55e',
  moderate: '#f59e0b',
  high: '#f97316',
  extreme: '#ef4444',
}

// Rule-Based Regime Colors (13 regimes)
const REGIME_COLORS: Record<string, string> = {
  'LIQUIDITY_CRISIS': '#DC2626',    // Red - systemic crisis
  'EQUITY_CRISIS': '#EF4444',       // Red-400
  'STAGFLATION': '#EA580C',         // Orange-red  
  'BOND_BEAR_MARKET': '#F97316',    // Orange
  'INFLATION_STRESS': '#F59E0B',    // Amber
  'HAWKISH': '#EAB308',             // Yellow
  'RATE_NORMALIZATION': '#84CC16',  // Lime
  'DOVISH_PIVOT': '#22C55E',        // Green
  'FLIGHT_TO_QUALITY': '#6366F1',   // Indigo
  'TIGHTENING_PLATEAU': '#8B5CF6',  // Violet
  'GOLDILOCKS': '#10B981',          // Emerald
  'RISK_ON': '#06B6D4',             // Cyan
  'TRANSITIONAL': '#64748B',        // Slate
}

// Map backend regime names to display info (13 rule-based regimes)
const REGIME_DISPLAY: Record<string, { name: string; emoji: string; description: string }> = {
  'LIQUIDITY_CRISIS': { name: 'LIQUIDITY CRISIS', emoji: '', description: 'Extreme volatility in bonds and equities - systemic stress' },
  'EQUITY_CRISIS': { name: 'EQUITY CRISIS', emoji: '', description: 'Equity market stress - bonds relatively calm' },
  'STAGFLATION': { name: 'STAGFLATION', emoji: '', description: 'High rates + positive correlation + elevated vol + inflation' },
  'BOND_BEAR_MARKET': { name: 'BOND BEAR', emoji: '', description: 'Bond volatility elevated, equities calm' },
  'INFLATION_STRESS': { name: 'INFLATION STRESS', emoji: '', description: 'Inflation elevated, bonds don\'t hedge' },
  'HAWKISH': { name: 'HAWKISH', emoji: '', description: 'Fed tightening cycle - inflation fight' },
  'RATE_NORMALIZATION': { name: 'RATE NORM', emoji: '', description: 'Fed easing from restrictive - soft landing' },
  'DOVISH_PIVOT': { name: 'DOVISH', emoji: '', description: 'Accommodative policy - growth support' },
  'FLIGHT_TO_QUALITY': { name: 'FLIGHT TO QUALITY', emoji: '', description: 'Bonds hedging equities - risk-off dynamics' },
  'TIGHTENING_PLATEAU': { name: 'TIGHT PLATEAU', emoji: '', description: 'Rates restrictive, inflation moderating' },
  'GOLDILOCKS': { name: 'GOLDILOCKS', emoji: '', description: 'Low vol, 2% inflation, supportive policy' },
  'RISK_ON': { name: 'RISK ON', emoji: '', description: 'Normal risk appetite - both markets risk-on' },
  'TRANSITIONAL': { name: 'TRANSITIONAL', emoji: '', description: 'Mixed signals - regime in transition' },
}

// All 13 rule-based regimes (in risk order)
const ALL_REGIME_KEYS = [
  'LIQUIDITY_CRISIS',
  'EQUITY_CRISIS',
  'STAGFLATION',
  'BOND_BEAR_MARKET',
  'INFLATION_STRESS',
  'HAWKISH',
  'TIGHTENING_PLATEAU',
  'RATE_NORMALIZATION',
  'DOVISH_PIVOT',
  'FLIGHT_TO_QUALITY',
  'GOLDILOCKS',
  'RISK_ON',
  'TRANSITIONAL',
]

const getMoveColor = (moveIndex: number): string => {
  if (moveIndex >= 150) return MOVE_LEVEL_COLORS.extreme
  if (moveIndex >= 100) return MOVE_LEVEL_COLORS.high
  if (moveIndex >= 70) return MOVE_LEVEL_COLORS.moderate
  return MOVE_LEVEL_COLORS.low
}

// Unified Tooltip Component for all charts
// Ensures consistency and avoids date gaps by using syncId
const createUnifiedTooltip = (chartDataFull: any[], currentMove?: number | null) => {
  return ({ active, payload, label }: { active?: boolean; payload?: any[]; label?: string }) => {
    if (!active || !payload || !payload.length || !label) return null

    // Find the data point by date to ensure we show complete information
    // This ensures all charts show the same date's data when using syncId
    const data = chartDataFull.find((d: any) => d.date === label) || payload[0]?.payload
  
  if (!data) return null

  // Get previous day data for change calculations
  const currentIndex = chartDataFull.findIndex((d: any) => d.date === label)
  const prevData = currentIndex > 0 ? chartDataFull[currentIndex - 1] : null

  // Format date
  const date = new Date(label)
  const formattedDate = date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })
  const dayOfWeek = date.toLocaleDateString('en-US', { weekday: 'long' })

  // MOVE calculations
  const moveLevel = data.moveIndex >= 150 ? 'CRISIS' : 
                    data.moveIndex >= 100 ? 'HIGH' : 
                    data.moveIndex >= 70 ? 'ELEVATED' : 'LOW'
  const moveColor = data.moveIndex >= 150 ? 'text-red-400' : 
                    data.moveIndex >= 100 ? 'text-orange-400' : 
                    data.moveIndex >= 70 ? 'text-amber-400' : 'text-emerald-400'
  const changeFromPrev = prevData && prevData.moveIndex ? data.moveIndex - prevData.moveIndex : null
  const changeFromCurrent = currentMove ? data.moveIndex - currentMove : null

  // VIX calculations
  const vixLevel = data.vix != null ? (data.vix >= 40 ? 'EXTREME' : data.vix >= 30 ? 'HIGH' : data.vix >= 20 ? 'ELEVATED' : 'NORMAL') : null
  const vixColor = data.vix != null ? (data.vix >= 40 ? 'text-red-400' : data.vix >= 30 ? 'text-orange-400' : data.vix >= 20 ? 'text-amber-400' : 'text-emerald-400') : 'text-slate-400'

  // MOVE/VIX ratio
  const moveVixRatio = data.moveIndex != null && data.vix != null && data.vix > 0 ? (data.moveIndex / data.vix).toFixed(2) : null
  const ratioInterpretation = moveVixRatio ? (
    parseFloat(moveVixRatio) > 8 ? 'Bond stress dominant' :
    parseFloat(moveVixRatio) < 3 ? 'Equity stress dominant' :
    parseFloat(moveVixRatio) > 6 ? 'Bond stress elevated' :
    'Balanced volatility'
  ) : null

  // Returns
  const tltColor = (data.tltReturn ?? 0) >= 0 ? 'text-blue-400' : 'text-red-400'
  const spyColor = (data.spyReturn ?? 0) >= 0 ? 'text-emerald-400' : 'text-red-400'

  // Quadrant analysis (for returns chart)
  const spyUp = (data.spyReturn ?? 0) > 0
  const tltUp = (data.tltReturn ?? 0) > 0
  let quadrant = ''
  let quadrantColor = ''
  let quadrantInterpretation = ''
  if (spyUp && tltUp) { 
    quadrant = 'Q1: Goldilocks'
    quadrantColor = 'text-cyan-400'
    quadrantInterpretation = 'Both assets rallying - ideal conditions'
  } else if (!spyUp && tltUp) { 
    quadrant = 'Q2: Flight to Quality'
    quadrantColor = 'text-emerald-400'
    quadrantInterpretation = 'Bonds hedging - risk-off behavior'
  } else if (!spyUp && !tltUp) { 
    quadrant = 'Q3: Liquidity Crisis'
    quadrantColor = 'text-red-400'
    quadrantInterpretation = 'Both assets falling - systemic stress'
  } else { 
    quadrant = 'Q4: Risk-On'
    quadrantColor = 'text-amber-400'
    quadrantInterpretation = 'Stocks up, bonds down - growth expectations'
  }

  // Correlation interpretation
  const corrInterpretation = data.correlation20d != null ? (
    data.correlation20d < -0.3 ? 'Negative: Bonds hedging stocks effectively' :
    data.correlation20d > 0.3 ? 'Positive: Bonds not hedging - duration risk' :
    'Mixed: Bonds providing partial hedge'
  ) : null

  // Regime display
  const regimeInfo = data.regime ? REGIME_DISPLAY[data.regime] : null

  return (
    <div className="bg-slate-800 border border-slate-600 rounded-lg p-4 shadow-xl min-w-[320px] max-w-[400px] text-sm">
      {/* Date Header */}
      <div className="mb-3 border-b border-slate-700 pb-2">
        <p className="text-slate-200 font-bold text-base">{formattedDate}</p>
        <p className="text-slate-400 text-xs">{dayOfWeek}</p>
      </div>

      <div className="space-y-3">
        {/* Volatility Section */}
        <div className="space-y-2">
          <div className="text-slate-300 font-semibold text-xs uppercase tracking-wide">Volatility</div>
          
          {/* MOVE Index */}
          <div className="flex justify-between items-center">
            <span className="text-amber-400">MOVE Index:</span>
            <div className="flex items-center gap-2">
              <span className={`font-mono font-bold ${moveColor}`}>{data.moveIndex?.toFixed(1)}</span>
              <span className={`text-xs px-1.5 py-0.5 rounded ${moveColor.replace('text-', 'bg-').replace('-400', '-400/20')}`}>
                {moveLevel}
              </span>
            </div>
          </div>

          {/* VIX Index */}
          {data.vix != null && (
            <div className="flex justify-between items-center">
              <span className="text-purple-400">VIX Index:</span>
              <div className="flex items-center gap-2">
                <span className={`font-mono font-bold ${vixColor}`}>{data.vix.toFixed(2)}</span>
                {vixLevel && (
                  <span className={`text-xs px-1.5 py-0.5 rounded ${vixColor.replace('text-', 'bg-').replace('-400', '-400/20')}`}>
                    {vixLevel}
                  </span>
                )}
              </div>
            </div>
          )}

          {/* MOVE/VIX Ratio */}
          {moveVixRatio && (
            <div className="flex justify-between items-center pt-1 border-t border-slate-700/50">
              <span className="text-slate-400 text-xs">MOVE/VIX Ratio:</span>
              <div className="flex flex-col items-end">
                <span className="font-mono font-semibold text-slate-300">{moveVixRatio}</span>
                {ratioInterpretation && (
                  <span className="text-xs text-slate-400 italic">{ratioInterpretation}</span>
                )}
              </div>
            </div>
          )}

          {/* MOVE Changes */}
          {(changeFromPrev !== null || changeFromCurrent !== null) && (
            <div className="pt-1 border-t border-slate-700/50 space-y-1">
              {changeFromPrev !== null && (
                <div className="flex justify-between items-center">
                  <span className="text-slate-400 text-xs">vs Previous:</span>
                  <span className={`font-mono text-xs font-semibold ${changeFromPrev >= 0 ? 'text-red-400' : 'text-green-400'}`}>
                    {changeFromPrev >= 0 ? '+' : ''}{Math.abs(changeFromPrev).toFixed(1)}
                  </span>
                </div>
              )}
              {changeFromCurrent !== null && (
                <div className="flex justify-between items-center">
                  <span className="text-slate-400 text-xs">vs Current:</span>
                  <span className={`font-mono text-xs font-semibold ${changeFromCurrent >= 0 ? 'text-red-400' : 'text-green-400'}`}>
                    {changeFromCurrent >= 0 ? '+' : ''}{Math.abs(changeFromCurrent).toFixed(1)}
                  </span>
                </div>
              )}
            </div>
          )}

          {/* Crisis Warning */}
          {data.moveIndex >= 140 && (
            <div className="pt-2 border-t border-red-500/30">
              <div className="text-xs text-red-400 font-semibold">
                LIQUIDITY CRISIS - Extreme bond volatility indicating systemic stress
              </div>
            </div>
          )}
        </div>

        {/* Market Prices & Returns */}
        <div className="space-y-2 pt-2 border-t border-slate-700">
          <div className="text-slate-300 font-semibold text-xs uppercase tracking-wide">Market Data</div>
          
          {/* SPY */}
          {data.spyClose != null && (
            <div className="flex justify-between items-center">
              <span className="text-emerald-400">SPY Close:</span>
              <span className="font-mono font-bold text-emerald-300">${data.spyClose.toFixed(2)}</span>
            </div>
          )}

          {data.spyReturn != null && (
            <div className="flex justify-between items-center">
              <span className="text-slate-400 text-xs">SPY Return:</span>
              <span className={`font-mono font-semibold ${spyColor}`}>
                {data.spyReturn >= 0 ? '+' : ''}{data.spyReturn.toFixed(2)}%
              </span>
            </div>
          )}

          {/* TLT */}
          {data.tltPrice != null && (
            <div className="flex justify-between items-center">
              <span className="text-blue-400">TLT Price:</span>
              <span className="font-mono font-bold text-blue-300">${data.tltPrice.toFixed(2)}</span>
            </div>
          )}

          {data.tltReturn != null && (
            <div className="flex justify-between items-center">
              <span className="text-slate-400 text-xs">TLT Return:</span>
              <span className={`font-mono font-semibold ${tltColor}`}>
                {data.tltReturn >= 0 ? '+' : ''}{data.tltReturn.toFixed(2)}%
              </span>
            </div>
          )}

          {/* Quadrant (if both returns available) */}
          {data.tltReturn != null && data.spyReturn != null && (
            <div className="pt-2 border-t border-slate-700/50">
              <div className="flex justify-between items-center mb-1">
                <span className="text-slate-400 text-xs font-semibold">Quadrant:</span>
                <span className={`font-semibold text-xs ${quadrantColor}`}>{quadrant}</span>
              </div>
              <div className="text-xs text-slate-400 italic">
                {quadrantInterpretation}
              </div>
            </div>
          )}
        </div>

        {/* Fixed Income Metrics */}
        <div className="space-y-2 pt-2 border-t border-slate-700">
          <div className="text-slate-300 font-semibold text-xs uppercase tracking-wide">Fixed Income</div>
          
          {data.tenYearYield != null && (
            <div className="flex justify-between items-center">
              <span className="text-amber-400">10Y Yield:</span>
              <span className="text-amber-300 font-mono font-semibold">{data.tenYearYield.toFixed(2)}%</span>
            </div>
          )}

          {data.yield2y != null && (
            <div className="flex justify-between items-center">
              <span className="text-slate-400 text-xs">2Y Yield:</span>
              <span className="text-slate-300 font-mono">{data.yield2y.toFixed(2)}%</span>
            </div>
          )}

          {data.spread2y10y != null && (
            <div className="flex justify-between items-center">
              <span className="text-slate-400 text-xs">2Y-10Y Spread:</span>
              <span className={`font-mono text-xs ${data.spread2y10y < 0 ? 'text-red-400' : 'text-green-400'}`}>
                {data.spread2y10y >= 0 ? '+' : ''}{data.spread2y10y.toFixed(2)}%
              </span>
            </div>
          )}

          {data.spread3m10y != null && (
            <div className="flex justify-between items-center">
              <span className="text-slate-400 text-xs">3M-10Y Spread:</span>
              <span className={`font-mono text-xs ${data.spread3m10y < 0 ? 'text-red-400' : 'text-green-400'}`}>
                {data.spread3m10y >= 0 ? '+' : ''}{data.spread3m10y.toFixed(2)}%
              </span>
            </div>
          )}

          {data.correlation20d != null && (
            <div className="pt-2 border-t border-slate-700/50">
              <div className="flex justify-between items-center mb-1">
                <span className="text-slate-400 text-xs font-semibold">20d Correlation:</span>
                <span className={`font-mono text-xs font-semibold ${
                  data.correlation20d < -0.3 ? 'text-emerald-400' : 
                  data.correlation20d < 0 ? 'text-amber-400' : 
                  data.correlation20d > 0.3 ? 'text-red-400' : 'text-slate-300'
                }`}>{data.correlation20d.toFixed(2)}</span>
              </div>
              {corrInterpretation && (
                <div className="text-xs text-slate-400 italic">
                  {corrInterpretation}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Macro Context */}
        <div className="space-y-2 pt-2 border-t border-slate-700">
          <div className="text-slate-300 font-semibold text-xs uppercase tracking-wide">Macro Context</div>
          
          {data.fedFunds != null && (
            <div className="flex justify-between items-center">
              <span className="text-blue-400">Fed Funds:</span>
              <span className="text-blue-300 font-mono font-semibold">{data.fedFunds.toFixed(2)}%</span>
            </div>
          )}

          {data.cpiYoy != null && (
            <div className="flex justify-between items-center">
              <span className="text-orange-400">CPI YoY:</span>
              <span className="text-orange-300 font-mono font-semibold">{data.cpiYoy.toFixed(1)}%</span>
            </div>
          )}
        </div>

        {/* Regime */}
        {regimeInfo && (
          <div className="pt-2 border-t border-purple-500/30">
            <div className="flex justify-between items-center mb-1">
              <span className="text-purple-400 font-semibold">Regime:</span>
              <span className="text-purple-300 font-semibold">
                {regimeInfo.name}
              </span>
            </div>
            <div className="text-xs text-slate-400 italic">
              {regimeInfo.description}
            </div>
          </div>
        )}
      </div>
    </div>
  )
  }
}

export default function LiquidityMap() {
  const [viewMode, setViewMode] = useState<'timeline' | 'scatter'>('timeline')
  const [zoomRange, setZoomRange] = useState<[number, number] | null>(null)
  const [showRegimeEducation, setShowRegimeEducation] = useState(false)
  const [selectedRegimes, setSelectedRegimes] = useState<Set<string>>(new Set()) // Empty = show all
  const [timeRange, setTimeRange] = useState<'1y' | '3y' | '5y' | 'All'>('All')

  // Fetch current regime (rule-based system)
  const { data: currentRegimeData, isLoading: isLoadingRegime, error: regimeError } = useQuery({
    queryKey: ['regime-current'],
    queryFn: async () => {
      const response = await axios.get<CurrentRegimeResponse>('/api/regime/current')
      return response.data
    },
    staleTime: 5 * 60 * 1000, // Consider fresh for 5 minutes
    refetchInterval: false, // Don't auto-refetch
  })

  // Fetch regime history (rule-based, all data from 2016)
  const { data: regimeHistory, isLoading: isLoadingHistory, error: historyError } = useQuery({
    queryKey: ['regime-history'],
    queryFn: async () => {
      const response = await axios.get<RegimeHistoryResponse>('/api/regime/history')
      return response.data
    },
    staleTime: 10 * 60 * 1000, // Consider fresh for 10 minutes
    refetchInterval: false, // Don't auto-refetch
  })

  // Fetch chart data (MOVE/TLT/SPY/VIX + rule-based regimes)
  const { data: chartDataApi, isLoading: isLoadingChart, error: chartError } = useQuery({
    queryKey: ['regime-chart-data'],
    queryFn: async () => {
      const response = await axios.get<{
        data: Array<{
          date: string
          move: number | null
          tlt: number | null
          spy: number | null
          vix: number | null
          regime: string
          confidence: number
          color: string
        }>
        date_range: { start: string; end: string }
      }>('/api/regime/chart-data')
      return response.data
    },
    staleTime: 10 * 60 * 1000, // Consider fresh for 10 minutes
    refetchInterval: false, // Don't auto-refetch
  })

  // Build regime lookup from new API
  const regimeLookup = useMemo(() => {
    const lookup: Record<string, { regime: string; confidence: number }> = {}
    if (regimeHistory?.history) {
      regimeHistory.history.forEach(point => {
        lookup[point.date] = { regime: point.regime, confidence: point.confidence }
      })
    }
    return lookup
  }, [regimeHistory?.history])

  // Full dataset from chart-data endpoint (includes MOVE/TLT/SPY/VIX + regimes)
  const chartDataFull = useMemo(() => {
    if (!chartDataApi?.data?.length) return []
    const data = chartDataApi.data
    const totalPoints = data.length
    
    // Calculate returns
    const processed = data.map((point, index) => {
      const prevPoint = index > 0 ? data[index - 1] : null
      
      // Calculate daily returns
      const tltReturn = prevPoint?.tlt && point.tlt 
        ? ((point.tlt - prevPoint.tlt) / prevPoint.tlt) * 100 
        : 0
      const spyReturn = prevPoint?.spy && point.spy 
        ? ((point.spy - prevPoint.spy) / prevPoint.spy) * 100 
        : 0
      
      return {
        date: point.date,
        regime: point.regime,
        regimeConfidence: point.confidence,
        color: point.color,
        // MOVE/VIX
        moveIndex: point.move,
        vix: point.vix,
        // SPY/TLT prices (for charts)
        spyClose: point.spy,
        tltPrice: point.tlt,
        spy: point.spy,
        tlt: point.tlt,
        // Returns (for scatter/returns chart) - use API values or calculate
        tltReturn: (point as any).tltReturn ?? tltReturn,
        spyReturn: (point as any).spyReturn ?? spyReturn,
        // Fixed Income data (from API)
        tenYearYield: (point as any).tenYearYield ?? null,
        yield2y: (point as any).yield2y ?? null,
        spread2y10y: (point as any).spread2y10y ?? null,
        spread3m10y: (point as any).spread3m10y ?? null,
        correlation20d: (point as any).correlation20d ?? null,
        // Macro Context data (from API)
        fedFunds: (point as any).fedFunds ?? null,
        cpiYoy: (point as any).cpiYoy ?? null,
        // Metadata
        recency: totalPoints > 1 ? index / (totalPoints - 1) : 1,
        isRecent: index >= totalPoints - 5,
        isToday: index === totalPoints - 1,
      }
    })
    
    // Apply time range filter
    let filtered = processed
    if (timeRange !== 'All') {
      const today = new Date()
      const cutoffDate = new Date()
      
      switch (timeRange) {
        case '1y':
          cutoffDate.setFullYear(today.getFullYear() - 1)
          break
        case '3y':
          cutoffDate.setFullYear(today.getFullYear() - 3)
          break
        case '5y':
          cutoffDate.setFullYear(today.getFullYear() - 5)
          break
      }
      
      filtered = processed.filter(point => {
        const pointDate = new Date(point.date)
        return pointDate >= cutoffDate
      })
    }
    
    // Recalculate recency relative to filtered dataset
    const filteredLength = filtered.length
    return filtered.map((point, index) => ({
      ...point,
      recency: filteredLength > 1 ? index / (filteredLength - 1) : 1,
      isRecent: index >= filteredLength - 5,
      isToday: index === filteredLength - 1,
    }))
  }, [chartDataApi?.data, timeRange])

  // Get all unique regimes
  const allRegimes = useMemo(() => {
    const regimes = new Set<string>()
    chartDataFull.forEach(point => {
      if (point.regime) regimes.add(point.regime)
    })
    return Array.from(regimes).sort()
  }, [chartDataFull])

  // Calculate regime counts - prioritize RL Agent history if available
  const regimeCounts = useMemo(() => {
    // Use API regime counts if available
    if (regimeHistory?.regime_counts && Object.keys(regimeHistory.regime_counts).length > 0) {
      return regimeHistory.regime_counts
    }
    // Fallback to chart data
    const counts: Record<string, number> = {}
    chartDataFull.forEach(point => {
      if (point.regime) {
        counts[point.regime] = (counts[point.regime] || 0) + 1
      }
    })
    return counts
  }, [chartDataFull, regimeHistory?.regime_counts])

  const totalDataPoints = chartDataFull.length

  // Filtered data based on zoom and regime selection (for scatter)
  const chartData = useMemo(() => {
    if (!chartDataFull.length) return []
    
    let filtered = chartDataFull
    
    if (zoomRange) {
      const [startIdx, endIdx] = zoomRange
      filtered = filtered.slice(Math.max(0, startIdx), Math.min(chartDataFull.length, endIdx + 1))
    }
    
    // Apply regime filter only in scatter mode
    if (viewMode === 'scatter' && selectedRegimes.size > 0) {
      filtered = filtered.filter(point => point.regime && selectedRegimes.has(point.regime))
    }
    
    return filtered
  }, [chartDataFull, zoomRange, viewMode, selectedRegimes])

  // Toggle regime selection
  const toggleRegime = (regime: string) => {
    setSelectedRegimes(prev => {
      const next = new Set(prev)
      if (next.has(regime)) {
        next.delete(regime)
      } else {
        next.add(regime)
      }
      return next
    })
  }

  // Select/deselect all regimes
  const selectAllRegimes = () => setSelectedRegimes(new Set(allRegimes))
  const clearRegimeFilter = () => setSelectedRegimes(new Set())

  // Wait for regime and chart data (all from DB - fast)
  if (isLoadingRegime || isLoadingHistory || isLoadingChart) {
    return (
      <div className="h-full bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <div className="w-8 h-8 border-2 border-purple-500 border-t-transparent rounded-full animate-spin mx-auto mb-2" />
          <p className="text-slate-400 text-sm">Loading Market Regimes...</p>
        </div>
      </div>
    )
  }

  if (regimeError || historyError || chartError) {
    return (
      <div className="h-full bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-400 font-mono mb-4">Failed to load regime data</p>
          <p className="text-slate-500 text-sm">Please check API server is running</p>
        </div>
      </div>
    )
  }

  // Use rule-based regime prediction
  const currentRegime = currentRegimeData?.regime || chartDataFull[chartDataFull.length - 1]?.regime || 'TRANSITIONAL'
  const currentRegimeConfidence = currentRegimeData?.confidence || 50
  const latestData = chartDataFull[chartDataFull.length - 1]

  return (
    <div className="h-full bg-slate-950 text-slate-100 flex flex-col overflow-hidden">
      {/* Main Content Area */}
      <div className="flex-1 flex overflow-hidden">
        <main className="flex-1 p-2 md:p-4 overflow-hidden">
          <div className="h-full max-w-[2400px] mx-auto flex flex-col">
            {/* Header - aligned with content below */}
            <div className="flex flex-col sm:flex-row gap-2 md:gap-4 flex-shrink-0 mb-2 md:mb-3">
              {/* Left section - aligns with Chart Area (flex-1) */}
              <div className="flex-1 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
                <div>                  
                </div>
          
                {/* Current Regime & Metrics Cards */}
                {currentRegimeData && (
                  <div className="flex items-center gap-2">
                    {/* Current Regime Card */}
                    <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50">
                      <div className="text-[18px] uppercase tracking-wide text-slate-400">Rule-Based Regime</div>
                      <div className="text-[18px] font-mono font-bold text-right" style={{ color: currentRegimeData.regime_color }}>
                        {currentRegimeData.regime.replace(/_/g, ' ')}
                      </div>
                    </div>
                    
                    {/* VIX Card */}
                    {latestData?.vix != null && (
                      <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50">
                        <div className="text-[18px] uppercase tracking-wide text-slate-400">VIX</div>
                        <div className={`text-[18px] font-mono font-bold text-right ${
                          latestData.vix >= 40 ? 'text-red-400' :
                          latestData.vix >= 30 ? 'text-orange-400' :
                          latestData.vix >= 20 ? 'text-amber-400' : 'text-emerald-400'
                        }`}>
                          {latestData.vix.toFixed(2)}
                        </div>
                      </div>
                    )}
                    
                    {/* Fed Funds Card */}
                    {latestData?.fedFunds != null && (
                      <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50">
                        <div className="text-[18px] uppercase tracking-wide text-slate-400">Fed Funds</div>
                        <div className="text-[18px] font-mono font-bold text-blue-400 text-right">
                          {latestData.fedFunds.toFixed(2)}%
                        </div>
                      </div>
                    )}
                    
                    {/* CPI Card */}
                    {latestData?.cpiYoy != null && (
                      <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50">
                        <div className="text-[18px] uppercase tracking-wide text-slate-400">CPI YoY</div>
                        <div className={`text-[18px] font-mono font-bold text-right ${
                          latestData.cpiYoy >= 5 ? 'text-red-400' :
                          latestData.cpiYoy >= 3 ? 'text-orange-400' : 'text-emerald-400'
                        }`}>
                          {latestData.cpiYoy.toFixed(1)}%
                        </div>
                      </div>
                    )}
                    
                    {/* Yield Curve Card */}
                    {latestData?.spread2y10y != null && (
                      <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50">
                        <div className="text-[18px] uppercase tracking-wide text-slate-400">2Y-10Y</div>
                        <div className={`text-[18px] font-mono font-bold text-right ${
                          latestData.spread2y10y < 0 ? 'text-red-400' : 'text-emerald-400'
                        }`}>
                          {latestData.spread2y10y >= 0 ? '+' : ''}{latestData.spread2y10y.toFixed(2)}%
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Right section - aligns with Side Panel (w-80) */}
              <div className="w-80 flex-shrink-0 flex flex-col gap-2">
                {/* Top Row: Time Range Filter - Full Width */}
                <div className="flex rounded-lg overflow-hidden border border-slate-700 w-full">
                  {(['1y', '3y', '5y', 'All'] as const).map((range) => (
                    <button
                      key={range}
                      onClick={() => {
                        setTimeRange(range)
                        setZoomRange(null) // Reset zoom when changing time range
                      }}
                      className={`flex-1 px-2.5 py-1.5 text-xs font-medium transition-colors ${
                        timeRange === range
                          ? 'bg-cyan-600 text-white'
                          : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                      }`}
                    >
                      {range}
                    </button>
                  ))}
                </div>
                
                {/* Bottom Row: View Mode Toggle - Full Width */}
                <div className="flex rounded-lg overflow-hidden border border-slate-700 w-full">
                  <button
                    onClick={() => setViewMode('timeline')}
                    className={`flex-1 px-3 py-1.5 text-xs font-medium transition-colors ${
                      viewMode === 'timeline'
                        ? 'bg-purple-600 text-white'
                        : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                    }`}
                  >
                    Timeline
                  </button>
                  <button
                    onClick={() => setViewMode('scatter')}
                    className={`flex-1 px-3 py-1.5 text-xs font-medium transition-colors ${
                      viewMode === 'scatter'
                        ? 'bg-purple-600 text-white'
                        : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                    }`}
                  >
                    Scatter
                  </button>
                </div>
              </div>
            </div>

            {/* Main Content */}
            <div className="flex-1 flex gap-4 min-h-0 overflow-hidden">
              {/* Chart Area */}
              <div className="flex-1 bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden">
            {viewMode === 'timeline' ? (
              /* Timeline View */
              <div className="flex-1 flex flex-col gap-1 overflow-hidden">
                {/* MOVE - VIX Volatility Chart */}
                <div className="h-[32%] min-h-[120px]">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-xl 2xl:text-2xl font-semibold text-amber-400">MOVE - VIX Volatility</span>
                  </div>
                  <ResponsiveContainer width="100%" height="90%">
                    <ComposedChart data={chartDataFull} syncId="liquidityMap">
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                      <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 14 }} hide />
                      <YAxis 
                        yAxisId="left" 
                        stroke="#f59e0b" 
                        tick={{ fill: '#f59e0b', fontSize: 15 }} 
                        domain={[50, 200]} 
                        width={35}
                        tickFormatter={(value) => value.toFixed(0)}
                      />
                      <YAxis 
                        yAxisId="right" 
                        orientation="right" 
                        stroke="#8b5cf6" 
                        tick={{ fill: '#8b5cf6', fontSize: 15 }} 
                        domain={['auto', 'auto']} 
                        width={35}
                        tickFormatter={(value) => value.toFixed(1)}
                      />
                      <Tooltip
                        content={createUnifiedTooltip(chartDataFull, undefined)}
                      />
                      <ReferenceArea yAxisId="left" y1={0} y2={70} fill="#22c55e" fillOpacity={0.1} />
                      <ReferenceArea yAxisId="left" y1={70} y2={100} fill="#f59e0b" fillOpacity={0.1} />
                      <ReferenceArea yAxisId="left" y1={100} y2={200} fill="#ef4444" fillOpacity={0.15} />
                      <ReferenceLine yAxisId="left" y={70} stroke="#22c55e" strokeDasharray="3 3" strokeWidth={1} />
                      <ReferenceLine yAxisId="left" y={100} stroke="#f59e0b" strokeDasharray="3 3" strokeWidth={1} />
                      <Line yAxisId="left" type="monotone" dataKey="moveIndex" stroke="#f59e0b" strokeWidth={2} dot={false} />
                      {chartDataFull.some(d => d.vix != null) && (
                        <Line yAxisId="right" type="monotone" dataKey="vix" stroke="#8b5cf6" strokeWidth={2} dot={false} />
                      )}
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>

                {/* SPY Index Chart */}
                <div className="h-[32%] min-h-[120px]">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-xl 2xl:text-2xl font-semibold text-emerald-400">SPY Index (S&P 500)</span>
                  </div>
                  <ResponsiveContainer width="100%" height="90%">
                    <ComposedChart data={chartDataFull} syncId="liquidityMap">
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                      <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 14 }} hide />
                      <YAxis yAxisId="left" stroke="#22c55e" tick={{ fill: '#22c55e', fontSize: 15 }} domain={['auto', 'auto']} width={45} tickFormatter={(v) => `$${v}`} />
                      <YAxis yAxisId="right" orientation="right" stroke="#3b82f6" tick={{ fill: '#3b82f6', fontSize: 15 }} domain={['auto', 'auto']} width={45} tickFormatter={(v) => `$${v}`} />
                      {/* Tooltip removed - synced with first chart via syncId */}
                      <Line yAxisId="left" type="monotone" dataKey="spyClose" stroke="#22c55e" strokeWidth={2} dot={false} />
                      {chartDataFull.some(d => d.tltPrice != null) && (
                        <Line yAxisId="right" type="monotone" dataKey="tltPrice" stroke="#3b82f6" strokeWidth={2} dot={false} />
                      )}
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>

                {/* TLT/SPY Returns Chart */}
                <div className="h-[36%] min-h-[140px]">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-xl 2xl:text-2xl font-semibold text-blue-400">TLT - SPY Daily Returns (%)</span>
                  </div>
                  <ResponsiveContainer width="100%" height="85%">
                    <ComposedChart data={chartDataFull} syncId="liquidityMap">
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                      <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 14 }} tickFormatter={(v) => v.substring(5)} />
                      <YAxis 
                        yAxisId="left" 
                        stroke="#3b82f6" 
                        tick={{ fill: '#3b82f6', fontSize: 15 }} 
                        domain={[-6, 6]} 
                        tickFormatter={(v) => `${v.toFixed(1)}%`} 
                        width={35} 
                      />
                      <YAxis 
                        yAxisId="right" 
                        orientation="right" 
                        stroke="#22c55e" 
                        tick={{ fill: '#22c55e', fontSize: 15 }} 
                        domain={[-6, 6]} 
                        tickFormatter={(v) => `${v.toFixed(1)}%`} 
                        width={35} 
                      />
                      {/* Tooltip removed - synced with first chart via syncId */}
                      <ReferenceLine yAxisId="left" y={0} stroke="#475569" strokeWidth={1} />
                      <Line yAxisId="left" type="monotone" dataKey="tltReturn" stroke="#3b82f6" strokeWidth={1.5} dot={false} />
                      <Line yAxisId="right" type="monotone" dataKey="spyReturn" stroke="#22c55e" strokeWidth={1.5} dot={false} opacity={0.7} />
                      <Brush 
                        dataKey="date" 
                        height={20} 
                        stroke="#475569" 
                        fill="#1e293b"
                        startIndex={zoomRange ? Math.max(0, zoomRange[0]) : 0}
                        endIndex={zoomRange ? Math.min(chartDataFull.length - 1, zoomRange[1]) : (chartDataFull.length > 0 ? chartDataFull.length - 1 : 0)}
                        onChange={(e: any) => {
                          console.log('Brush onChange called:', e, 'chartDataFull length:', chartDataFull.length)
                          if (!chartDataFull || chartDataFull.length === 0) {
                            console.log('No data, returning')
                            return
                          }
                          
                          // Brush onChange receives an object with startIndex and endIndex
                          // These indices are relative to the parent chart's data (chartDataFull)
                          if (e && typeof e === 'object') {
                            const startIdx = e.startIndex !== undefined ? Math.max(0, Math.floor(e.startIndex)) : undefined
                            const endIdx = e.endIndex !== undefined ? Math.min(chartDataFull.length - 1, Math.floor(e.endIndex)) : undefined
                            
                            console.log('Processed indices:', { startIdx, endIdx, original: { start: e.startIndex, end: e.endIndex } })
                            
                            if (startIdx !== undefined && endIdx !== undefined && startIdx <= endIdx && startIdx >= 0 && endIdx < chartDataFull.length) {
                              console.log('Setting zoomRange to:', [startIdx, endIdx])
                              setZoomRange([startIdx, endIdx])
                            } else {
                              console.log('Invalid indices, resetting zoom')
                              setZoomRange(null)
                            }
                          } else {
                            console.log('Invalid onChange event, resetting zoom')
                            setZoomRange(null)
                          }
                        }} 
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ) : (
              /* Scatter View - SPY vs TLT Returns */
              <div className="flex-1 flex flex-col">
                {/* Header with title */}
                <div className="flex items-center justify-between gap-2 mb-2 flex-shrink-0">
                  <div className="flex items-center gap-2">
                    <span className="text-slate-300 text-sm font-semibold">SPY vs TLT Daily Returns</span>
                    <span className="text-slate-500 text-xs">Color = Regime • Size = recency</span>
                  </div>
                  {selectedRegimes.size > 0 && (
                    <button
                      onClick={clearRegimeFilter}
                      className="text-[10px] text-purple-400 hover:text-purple-300 px-2 py-0.5 rounded border border-purple-500/30 hover:border-purple-500/50"
                    >
                      Clear Filter ({selectedRegimes.size})
                    </button>
                  )}
                </div>
                
                {/* Regime Filter Row */}
                <div className="flex flex-wrap gap-1 mb-2 flex-shrink-0">
                  {ALL_REGIME_KEYS.map(regimeKey => {
                    const display = REGIME_DISPLAY[regimeKey] || { name: regimeKey, emoji: '' }
                    const count = regimeCounts[regimeKey] || 0
                    const isSelected = selectedRegimes.size === 0 || selectedRegimes.has(regimeKey)
                    const hasData = count > 0
                    
                    return (
                      <button
                        key={regimeKey}
                        onClick={() => hasData && toggleRegime(regimeKey)}
                        disabled={!hasData}
                        className={`px-2 py-0.5 rounded text-[15px] font-medium transition-all flex items-center gap-1 ${
                          !hasData 
                            ? 'opacity-30 cursor-not-allowed bg-slate-800/30 text-slate-600' 
                            : isSelected
                            ? 'opacity-100 border'
                            : 'opacity-40 hover:opacity-70 bg-slate-800/50'
                        }`}
                        style={hasData && isSelected ? { 
                          backgroundColor: `${REGIME_COLORS[regimeKey]}20`,
                          borderColor: `${REGIME_COLORS[regimeKey]}50`,
                          color: REGIME_COLORS[regimeKey]
                        } : {}}
                      >
                        <span>{display.name}</span>
                        <span className="text-slate-500">({count})</span>
                      </button>
                    )
                  })}
                </div>
                
                {/* Chart */}
                <ResponsiveContainer width="100%" height="100%" className="flex-1 min-h-0">
                  <ScatterChart margin={{ top: 20, right: 20, bottom: 20, left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                    <XAxis 
                      type="number" 
                      dataKey="spyReturn" 
                      name="SPY Return" 
                      domain={[-6, 12]} 
                      stroke="#22c55e"
                      tick={{ fill: '#22c55e', fontSize: 14 }}
                      tickFormatter={(v) => `${Math.round(v)}%`}
                      label={{ value: 'SPY Daily Return (%)', position: 'bottom', fill: '#22c55e', fontSize: 15 }}
                      allowDecimals={false}
                    />
                    <YAxis 
                      type="number" 
                      dataKey="tltReturn" 
                      name="TLT Return" 
                      domain={[-5, 5]} 
                      stroke="#3b82f6"
                      tick={{ fill: '#3b82f6', fontSize: 14 }}
                      tickFormatter={(v) => `${Math.round(v)}%`}
                      label={{ value: 'TLT Daily Return (%)', angle: -90, position: 'insideLeft', fill: '#3b82f6', fontSize: 15 }}
                      allowDecimals={false}
                    />
                    <Tooltip
                      content={({ active, payload }) => {
                        // For scatter chart, use unified tooltip by finding data from chartDataFull
                        if (active && payload && payload.length) {
                          const data = payload[0]?.payload as any
                          // Use unified tooltip with the date from the payload data
                          return createUnifiedTooltip(chartDataFull, undefined)({ 
                            active, 
                            payload: [{ payload: data }], 
                            label: data.date 
                          })
                        }
                        return null
                      }}
                    />
                    {/* Quadrant lines */}
                    <ReferenceLine x={0} stroke="#475569" strokeWidth={1} />
                    <ReferenceLine y={0} stroke="#475569" strokeWidth={1} />
                    {/* Quadrant labels */}
                    <ReferenceArea x1={0} x2={6} y1={0} y2={5} fill="#06b6d4" fillOpacity={0.1} />
                    <ReferenceArea x1={-6} x2={0} y1={0} y2={5} fill="#22c55e" fillOpacity={0.1} />
                    <ReferenceArea x1={-6} x2={0} y1={-5} y2={0} fill="#ef4444" fillOpacity={0.1} />
                    <ReferenceArea x1={0} x2={6} y1={-5} y2={0} fill="#f59e0b" fillOpacity={0.1} />
                    <Scatter name="Returns" data={chartData} fill="#8884d8">
                      {chartData.map((entry, index) => {
                        const regime = (entry as any).regime || 'TRANSITIONAL'
                        return (
                          <Cell 
                            key={`cell-${index}`} 
                            fill={REGIME_COLORS[regime] || '#6b7280'}
                            opacity={0.3 + (entry as any).recency * 0.7}
                            r={(entry as any).isToday ? 8 : (entry as any).isRecent ? 5 : 3}
                          />
                        )
                      })}
                    </Scatter>
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            )}

          </div>

          {/* Side Panel */}
          <div className="w-80 flex-shrink-0 space-y-3 overflow-y-auto custom-scrollbar">
            {/* Market Regimes - All 13 */}
            <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-3">
              <h4 
                className="text-[15px] font-semibold text-cyan-400 uppercase tracking-wider mb-2 flex items-center justify-between cursor-pointer hover:text-cyan-300 transition-colors"
                onClick={() => setShowRegimeEducation(true)}
                title="Click to learn about market regimes"
              >
                <span>Market Regimes</span>
                <span className="text-slate-500">{totalDataPoints} days</span>
                <span className="text-cyan-500 hover:text-cyan-300">ⓘ</span>
              </h4>
              <div className="space-y-1">
                {ALL_REGIME_KEYS.map(regimeKey => {
                  const count = regimeCounts[regimeKey] || 0
                  const display = REGIME_DISPLAY[regimeKey] || { name: regimeKey, emoji: '', description: '' }
                  
                  return (
                    <div
                      key={regimeKey}
                      className="w-full flex items-center gap-1.5 py-0.5"
                    >
                      <span 
                        className="text-[15px] flex-1 text-left truncate"
                        style={{ color: REGIME_COLORS[regimeKey] || '#6b7280' }}
                      >
                        {display.name}
                      </span>
                      <span className="text-[15px] text-slate-500 font-mono w-8 text-right">{count}</span>
                      <div className="w-16 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                        <div 
                          className="h-full rounded-full"
                          style={{ 
                            width: `${totalDataPoints > 0 ? Math.max((count / totalDataPoints * 100), count > 0 ? 2 : 0) : 0}%`,
                            backgroundColor: REGIME_COLORS[regimeKey] || '#6b7280'
                          }}
                        />
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* History - Crisis Events from Data */}
            <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-3">
              <h4 className="text-[15px] font-semibold text-red-400 uppercase tracking-wider mb-2">
                History
              </h4>
              <div className="space-y-2 text-[14px]">
                <div className="flex gap-2">
                  <span className="text-amber-500 font-bold w-10">2008</span>
                  <span className="text-slate-400">MOVE 264 → bonds rallied (flight to safety)</span>
                </div>
                <div className="flex gap-2">
                  <span className="text-amber-500 font-bold w-10">2020</span>
                  <span className="text-slate-400">MOVE 164 → broke briefly, but QE saved it</span>
                </div>
                <div className="flex gap-2">
                  <span className="text-amber-500 font-bold w-10">2021</span>
                  <span className="text-slate-400">Oct 4: MOVE 102.7, TLT -30% (peak→trough)</span>
                </div>
                <div className="flex gap-2">
                  <span className="text-red-500 font-bold w-10">2022!</span>
                  <span className="text-red-400">bonds hit -30% with sustained elevated MOVE (avg 114, peak 163.7)</span>
                </div>
                <div className="flex gap-2">
                  <span className="text-amber-500 font-bold w-10">2023</span>
                  <span className="text-slate-400">Mar 20: MOVE 182.6 SVB crisis, flight to safety!</span>
                </div>
                <div className="flex gap-2">
                  <span className="text-amber-500 font-bold w-10">2024</span>
                  <span className="text-slate-400">Apr 4: MOVE 119.9 tariff panic Apr 2...</span>
                </div>
              </div>
            </div>

            {/* Quadrant Guide (Scatter view) */}
            {viewMode === 'scatter' && (
              <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-3">
                <h4 className="text-[15px] font-semibold text-blue-400 uppercase tracking-wider mb-2">
                  Return Quadrants
                </h4>
                <div className="space-y-1.5 text-[15px]">
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded bg-cyan-500/30 border border-cyan-500/50" />
                    <span className="text-cyan-400">Q1: Goldilocks</span>
                    <span className="text-slate-500 ml-auto">SPY↑ TLT↑</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded bg-emerald-500/30 border border-emerald-500/50" />
                    <span className="text-emerald-400">Q2: Flight</span>
                    <span className="text-slate-500 ml-auto">SPY↓ TLT↑</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded bg-red-500/30 border border-red-500/50" />
                    <span className="text-red-400">Q3: Crisis</span>
                    <span className="text-slate-500 ml-auto">SPY↓ TLT↓</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded bg-amber-500/30 border border-amber-500/50" />
                    <span className="text-amber-400">Q4: Risk-On</span>
                    <span className="text-slate-500 ml-auto">SPY↑ TLT↓</span>
                  </div>
                </div>
              </div>
            )}

            {/* Data Info */}
            <div className="text-[14px] text-slate-600 text-center flex-shrink-0 mt-2">
              Data: {chartDataApi?.date_range ? `${chartDataApi.date_range.start} to ${chartDataApi.date_range.end}` : 'Loading...'} • {chartDataFull.length} points
            </div>
          </div>
            </div>
          </div>
        </main>

        {/* Help Side Panel */}
        <div className={`h-full bg-slate-900 border-l border-slate-700 flex flex-col transition-all duration-300 ${showRegimeEducation ? 'w-[20%] min-w-[320px]' : 'w-0 min-w-0 overflow-hidden'}`}>
          {showRegimeEducation && (
            <>
              {/* Panel Header */}
              <div className="flex-shrink-0 border-b border-slate-700 p-3 flex items-center justify-between bg-slate-800/50">
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-bold text-purple-400">Market Regime Guide</h2>
                </div>
                <button 
                  onClick={() => setShowRegimeEducation(false)}
                  className="text-slate-400 hover:text-white transition-colors p-1 hover:bg-slate-700 rounded"
                  title="Close help panel"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 5l7 7-7 7M5 5l7 7-7 7" />
                  </svg>
                </button>
              </div>

              {/* Content Area */}
              <div className="flex-1 overflow-y-auto p-4 space-y-4 text-sm text-slate-300 custom-scrollbar">
                {/* Methodology Overview */}
                <div className="mb-6 p-4 bg-slate-800/50 rounded-xl border border-slate-700/50">
                  <h3 className="text-sm font-semibold text-cyan-400 mb-2 flex items-center gap-2">
                    Classification Methodology
                  </h3>
                  <p className="text-xs text-slate-300 leading-relaxed">
                    Regimes are classified using <span className="text-amber-400 font-semibold">level-based indicators</span>, not daily returns. 
                    This approach focuses on the Fed's <span className="text-emerald-400">current policy stance</span> (Fed Funds Rate), 
                    <span className="text-red-400"> inflation levels</span> (CPI YoY), 
                    <span className="text-blue-400"> yield curve shape</span> (spreads), 
                    <span className="text-orange-400"> bond market volatility</span> (MOVE Index),
                    and <span className="text-purple-400"> equity market volatility</span> (VIX Index).
                  </p>
                  <div className="mt-3 grid grid-cols-5 gap-2 text-[10px]">
                    <div className="bg-slate-900/50 rounded p-2 border border-slate-600/30">
                      <div className="text-amber-400 font-semibold">Fed Funds</div>
                      <div className="text-slate-400">Current policy rate</div>
                    </div>
                    <div className="bg-slate-900/50 rounded p-2 border border-slate-600/30">
                      <div className="text-red-400 font-semibold">CPI YoY%</div>
                      <div className="text-slate-400">Inflation pressure</div>
                    </div>
                    <div className="bg-slate-900/50 rounded p-2 border border-slate-600/30">
                      <div className="text-blue-400 font-semibold">Yield Curve</div>
                      <div className="text-slate-400">2Y-10Y spread</div>
                    </div>
                    <div className="bg-slate-900/50 rounded p-2 border border-slate-600/30">
                      <div className="text-orange-400 font-semibold">MOVE Index</div>
                      <div className="text-slate-400">Bond volatility</div>
                    </div>
                    <div className="bg-slate-900/50 rounded p-2 border border-slate-600/30">
                      <div className="text-purple-400 font-semibold">VIX Index</div>
                      <div className="text-slate-400">Equity volatility</div>
                    </div>
                  </div>
                </div>

                {/* Regime Grid */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* SYSTEMIC LIQUIDITY CRISIS */}
                  <div className="bg-gradient-to-br from-red-900/30 to-red-950/30 rounded-xl border border-red-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-red-400">SYSTEMIC LIQUIDITY CRISIS</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-red-300 font-semibold">Trigger:</span> MOVE ≥ 140 & VIX ≥ 30 (OR MOVE ≥ 160)
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Extreme volatility in both bonds and equities indicating systemic stress. Both markets stressed simultaneously - 
                      true systemic crisis. Treasury market dysfunction, forced deleveraging, or panic across asset classes.
                      <span className="text-red-300"> Examples: Mar 2020 COVID crash (MOVE 164, VIX 80+), Mar 2023 SVB crisis (MOVE 182.6, VIX 26).</span>
                    </p>
                    <div className="mt-2 text-[10px] text-red-400/80">Priority 1 - Overrides all other regimes</div>
                  </div>

                  {/* EQUITY CRISIS */}
                  <div className="bg-gradient-to-br from-red-900/20 to-orange-950/20 rounded-xl border border-red-400/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-red-400">EQUITY CRISIS</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-red-300 font-semibold">Trigger:</span> VIX ≥ 40 + MOVE &lt; 100 + MOVE/VIX &lt; 3
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Equity market stress without systemic bond market participation. Equity-specific volatility spike 
                      while bond markets remain relatively calm. Sector rotations, tech corrections, or equity-specific events.
                      <span className="text-red-300"> Examples: Q4 2018 correction (VIX 35+, MOVE moderate), tech sell-offs.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-red-400/80">Equity stress, bonds relatively calm</div>
                  </div>

                  {/* STAGFLATION */}
                  <div className="bg-gradient-to-br from-red-900/20 to-orange-950/20 rounded-xl border border-red-400/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-red-400">STAGFLATION</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-red-300 font-semibold">Trigger:</span> MOVE ≥ 100 + Fed Funds &gt; 4% + Positive correlation + CPI &gt; 3% + VIX ≥ 20
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      The worst-case scenario: high rates, elevated volatility in both markets, and bonds failing to hedge equities. 
                      Both stocks and bonds sell off together. Inflation elevated while growth stalls.
                      <span className="text-red-300"> Historical analog: 1970s stagflation, 2022 bond bear market (high MOVE & VIX).</span>
                    </p>
                    <div className="mt-2 text-[10px] text-red-400/80">Bonds don't protect portfolios - both markets stressed</div>
                  </div>

                  {/* BOND BEAR MARKET */}
                  <div className="bg-gradient-to-br from-orange-900/30 to-amber-950/30 rounded-xl border border-orange-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-orange-400">BOND BEAR MARKET</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-orange-300 font-semibold">Trigger:</span> MOVE ≥ 120 + VIX &lt; 25 + MOVE/VIX &gt; 6 + Fed Funds &gt; 3.5%
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Bond-specific stress without equity participation. High bond volatility while equities remain relatively calm. 
                      Typically occurs during aggressive Fed hiking cycles or bond market structural issues.
                      <span className="text-orange-300"> Classic example: 2022 bond bear market (MOVE 160+, VIX 20-30, MOVE/VIX ~6-8).</span>
                    </p>
                    <div className="mt-2 text-[10px] text-orange-400/80">Bond stress dominant - duration risk high</div>
                  </div>

                  {/* INFLATION STRESS */}
                  <div className="bg-gradient-to-br from-orange-900/30 to-amber-950/30 rounded-xl border border-orange-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-orange-400">INFLATION STRESS</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-orange-300 font-semibold">Trigger:</span> Fed Funds &gt; 4% + CPI &gt; 3% + Positive correlation + VIX &lt; 30
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Inflation elevated above target with Fed at restrictive levels. Bonds are risky as 
                      they lose value with rising rates. Equity volatility moderate (not extreme). Duration risk is high.
                      <span className="text-orange-300"> 2022 was dominated by this regime as CPI hit 9%.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-orange-400/80">Duration is the enemy - equity vol moderate</div>
                  </div>

                  {/* HAWKISH */}
                  <div className="bg-gradient-to-br from-amber-900/30 to-yellow-950/30 rounded-xl border border-amber-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-amber-400">HAWKISH</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-amber-300 font-semibold">Trigger:</span> Fed Funds &gt; 3.5% + CPI &gt; 3% + VIX &lt; 25 + MOVE &lt; 100
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Fed in active tightening mode fighting inflation. Rates are restrictive and inflation 
                      remains above target. Markets not yet stressed (low volatility). Expect continued pressure on duration assets.
                      <span className="text-amber-300"> Characterized most of 2022-2023 as Fed hiked to 5.5%.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-amber-400/80">Fed fighting inflation - markets orderly</div>
                  </div>

                  {/* TIGHTENING PLATEAU */}
                  <div className="bg-gradient-to-br from-amber-900/20 to-slate-900/30 rounded-xl border border-amber-400/20 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-amber-300">TIGHTENING PLATEAU</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-amber-200 font-semibold">Trigger:</span> Fed Funds &gt; 4% + CPI 2-3.5% + VIX &lt; 25 + MOVE &lt; 110
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Fed holding rates at restrictive levels while inflation moderates toward target. 
                      Volatility normalizing (low VIX and MOVE). The "pause" phase before potential pivot.
                      <span className="text-amber-200"> Late 2023 - early 2024 exemplified this regime.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-amber-300/80">Waiting game - volatility normalizing</div>
                  </div>

                  {/* RATE NORMALIZATION */}
                  <div className="bg-gradient-to-br from-sky-900/30 to-blue-950/30 rounded-xl border border-sky-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-sky-400">RATE NORMALIZATION</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-sky-300 font-semibold">Trigger:</span> Fed Funds 2.5-4.5% + CPI &lt; 3.5% + Inverted curve + VIX &lt; 20 + MOVE &lt; 90
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      The "soft landing" scenario. Fed cutting rates from restrictive levels while inflation 
                      moderates. Low volatility confirms soft landing narrative. Bond-friendly as duration benefits from falling rates.
                      <span className="text-sky-300"> 2024 rate cuts exemplify this transition.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-sky-400/80">Sweet spot for duration - low vol confirms soft landing</div>
                  </div>

                  {/* DOVISH */}
                  <div className="bg-gradient-to-br from-emerald-900/30 to-green-950/30 rounded-xl border border-emerald-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-emerald-400">DOVISH</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-emerald-300 font-semibold">Trigger:</span> Fed Funds &lt; 2.5% + CPI &lt; 3% + VIX &lt; 20 + MOVE &lt; 80
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Accommodative monetary policy with controlled inflation. Low volatility confirms accommodative policy working. 
                      Growth-supportive environment. Low rates encourage risk-taking across asset classes.
                      <span className="text-emerald-300"> 2020-2021 ZIRP era was peak dovish.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-emerald-400/80">Risk-on environment - low vol confirms policy working</div>
                  </div>

                  {/* FLIGHT TO QUALITY */}
                  <div className="bg-gradient-to-br from-emerald-900/20 to-teal-950/20 rounded-xl border border-emerald-400/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-emerald-400">FLIGHT TO QUALITY</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-emerald-300 font-semibold">Trigger:</span> Correlation &lt; -0.2 + (MOVE ≥ 80 OR VIX ≥ 20)
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Classic risk-off behavior: stocks fall while bonds rally as investors seek safety. 
                      Treasuries fulfill their hedge function. Negative stock-bond correlation during stress (elevated vol in bonds or equities).
                      <span className="text-emerald-300"> The traditional "60/40 works" environment.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-emerald-400/80">Bonds protect - risk-off dynamics</div>
                  </div>

                  {/* GOLDILOCKS */}
                  <div className="bg-gradient-to-br from-cyan-900/30 to-sky-950/30 rounded-xl border border-cyan-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-cyan-400">GOLDILOCKS</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-cyan-300 font-semibold">Trigger:</span> MOVE &lt; 80 + VIX &lt; 15 + CPI 1-2.5% + Fed Funds &lt; 3% + Negative correlation
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      "Not too hot, not too cold" - the ideal macro environment. Low volatility in both markets, 
                      inflation at target, accommodative policy, bonds hedge equities (negative correlation). Rare and valuable regime.
                      <span className="text-cyan-300"> Mid-2010s pre-COVID exemplified this state.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-cyan-400/80">Perfect conditions - both markets calm, bonds hedge</div>
                  </div>

                  {/* RISK-ON */}
                  <div className="bg-gradient-to-br from-green-900/30 to-emerald-950/30 rounded-xl border border-green-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <h4 className="text-lg font-bold text-green-400">RISK-ON</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-green-300 font-semibold">Trigger:</span> MOVE &lt; 90 + VIX &lt; 20 + CPI &lt; 3%
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Normal risk appetite conditions. Low volatility in both markets, no major stress signals. 
                      Both equities and bonds in risk-on mode. Markets functioning normally with typical risk-on behavior.
                      <span className="text-green-300"> Default state during calm periods.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-green-400/80">Normal markets - both markets risk-on</div>
                  </div>
                </div>

                {/* Priority Order */}
                <div className="mt-6 p-4 bg-slate-800/50 rounded-xl border border-slate-700/50">
                  <h3 className="text-sm font-semibold text-violet-400 mb-3 flex items-center gap-2">
                    Classification Priority Order
                  </h3>
                  <div className="flex flex-wrap gap-2 text-[10px]">
                    <span className="px-2 py-1 bg-red-900/40 text-red-400 rounded border border-red-500/30">1. SYSTEMIC CRISIS</span>
                    <span className="px-2 py-1 bg-red-900/30 text-red-400 rounded border border-red-400/30">2. EQUITY CRISIS</span>
                    <span className="px-2 py-1 bg-red-900/20 text-red-400 rounded border border-red-400/30">3. STAGFLATION</span>
                    <span className="px-2 py-1 bg-orange-900/30 text-orange-400 rounded border border-orange-500/30">4. BOND BEAR MARKET</span>
                    <span className="px-2 py-1 bg-orange-900/20 text-orange-400 rounded border border-orange-400/30">5. INFLATION STRESS</span>
                    <span className="px-2 py-1 bg-amber-900/30 text-amber-400 rounded border border-amber-500/30">6. HAWKISH</span>
                    <span className="px-2 py-1 bg-amber-900/20 text-amber-300 rounded border border-amber-400/30">7. TIGHTENING PLATEAU</span>
                    <span className="px-2 py-1 bg-sky-900/30 text-sky-400 rounded border border-sky-500/30">8. RATE NORMALIZATION</span>
                    <span className="px-2 py-1 bg-emerald-900/30 text-emerald-400 rounded border border-emerald-500/30">9. DOVISH</span>
                    <span className="px-2 py-1 bg-emerald-900/20 text-emerald-400 rounded border border-emerald-400/30">10. FLIGHT TO QUALITY</span>
                    <span className="px-2 py-1 bg-cyan-900/30 text-cyan-400 rounded border border-cyan-500/30">11. GOLDILOCKS</span>
                    <span className="px-2 py-1 bg-green-900/30 text-green-400 rounded border border-green-500/30">12. RISK-ON</span>
                    <span className="px-2 py-1 bg-slate-700/50 text-slate-400 rounded border border-slate-500/30">13. TRANSITIONAL</span>
                  </div>
                  <p className="mt-3 text-[10px] text-slate-500">
                    Higher priority regimes override lower ones. A SYSTEMIC LIQUIDITY CRISIS (MOVE ≥ 140 & VIX ≥ 30, OR MOVE ≥ 160) always takes precedence regardless of other conditions.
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

