import { useState, useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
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

// Types
interface WealthComposition {
  timestamp: string
  equityValueT: number
  realEstateValueT: number
  netWorthT: number
  wealthRatio: number
  equityPct: number
  realEstatePct: number
  warningLevel: string
}

interface EquityRiskPremium {
  timestamp: string
  forwardPE: number  // This is CAPE from Shiller data
  tenYearYield: number
  earningsYield: number
  erp: number
  adjustedErp: number
  yieldRegime: string
  capeZone: string  // Primary valuation signal
  erpStatus: string
  rawErpStatus: string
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

interface ChartADataPoint {
  date: string
  equityPct: number
  realEstatePct: number
  wealthRatio: number
  warningLevel: string
}

interface ChartBDataPoint {
  date: string
  tenYearYield: number
  twoYearYield?: number | null  // 2-Year Treasury Yield
  threeMonthYield?: number | null  // 3-Month Treasury Yield (Most Reliable Recession Indicator)
  sixMonthYield?: number | null  // 6-Month Treasury Yield
  thirtyYearYield?: number | null  // 30-Year Treasury Yield
  cape: number  // Shiller CAPE (P/E10)
  erp: number
  adjustedErp: number
  earningsYield: number
  yieldRegime: string
  capeZone: string  // Primary valuation signal
  erpStatus: string
  rawErpStatus: string
}

interface ChartCDataPoint {
  date: string
  moveIndex: number
  tltReturn: number
  tenYearYield: number
  yieldBand: string
  spyReturn?: number | null  // SPY daily return
  spyClose?: number | null  // SPY close price
  correlation20d?: number | null  // 20-day rolling correlation
  
  // Level-based regime classification (from backend)
  regime?: string | null  // GOLDILOCKS, HAWKISH, STAGFLATION, etc.
  fedFunds?: number | null  // Federal Funds Rate
  yield2y?: number | null  // 2-Year Treasury Yield
  cpiYoy?: number | null  // CPI YoY% (blended headline + core)
  spread2y10y?: number | null  // 2Y-10Y yield curve spread
  spread3m10y?: number | null  // 3M-10Y spread (recession indicator)
}

// NEW: Z.1 B.103 Household Balance Sheet
interface HouseholdBalanceSheet {
  timestamp: string
  totalAssets: number
  equities: number
  realEstate: number
  pensions: number
  deposits: number
  totalLiabilities: number
  mortgages: number
  consumerCredit: number
  netWorth: number
  equityAllocationPct: number
  realEstateAllocationPct: number
  pensionAllocationPct: number
  depositAllocationPct: number
  leverageRatio: number
  mortgageLtv: number
  creditToDeposits: number
  liquidRatio: number
  leverageStatus: string
  liquidityStatus: string
}

interface ChartDDataPoint {
  date: string
  totalAssets: number
  equities: number
  realEstate: number
  pensions: number
  deposits: number
  totalLiabilities: number
  mortgages: number
  consumerCredit: number
  netWorth: number
  equityAllocationPct: number
  realEstateAllocationPct: number
  pensionAllocationPct: number
  depositAllocationPct: number
  leverageRatio: number
  mortgageLtv: number
  creditToDeposits: number
  liquidRatio: number
  leverageStatus: string
  liquidityStatus: string
}

interface DataFreshness {
  equities: string | null
  realEstate: string | null
  netWorth: string | null
  tenYearYield: string | null
  hyIndex: string | null
}

interface WealthEffectAnalysis {
  asOf: string
  currentWealth: WealthComposition | null
  currentErp: EquityRiskPremium | null
  currentDivergence: MoveTltDivergence | null
  currentBalanceSheet: HouseholdBalanceSheet | null
  chartAData: ChartADataPoint[]
  chartBData: ChartBDataPoint[]
  chartCData: ChartCDataPoint[]
  chartDData: ChartDDataPoint[]
  dotcomErpLevel: number
  historicalErpAvg: number
  dataFreshness: DataFreshness
  dataPoints: Record<string, number>
}

// Color palette inspired by financial terminals
const COLORS = {
  equity: '#22c55e',      // Green for equities
  realEstate: '#3b82f6',  // Blue for real estate
  yield: '#f59e0b',       // Amber for yield
  erp: '#8b5cf6',         // Purple for ERP
  warning: '#ef4444',     // Red for warnings
  danger: '#dc2626',      // Dark red for danger
  neutral: '#6b7280',     // Gray
  background: '#0f172a',  // Dark slate
  card: '#1e293b',        // Slate card
  text: '#f1f5f9',        // Light text
}

// Yield band colors for scatter plot (kept for reference/timeline)
const YIELD_BAND_COLORS: Record<string, string> = {
  low: '#22c55e',         // Green - low yield
  moderate: '#3b82f6',    // Blue - moderate
  target_range: '#f59e0b', // Amber - target range (4.10-4.20%)
  elevated: '#f97316',    // Orange - elevated
  high: '#ef4444',        // Red - high yield
}

// MOVE level colors for scatter plot (Option A: Cross-Asset Regime Map)
const MOVE_LEVEL_COLORS = {
  low: '#22c55e',      // Green - MOVE < 70 (calm)
  moderate: '#f59e0b', // Amber - MOVE 70-100 (elevated)
  high: '#f97316',     // Orange - MOVE 100-150 (high stress)
  extreme: '#ef4444',  // Red - MOVE >= 150 (crisis)
}

// Helper to get MOVE level color
const getMoveColor = (moveIndex: number): string => {
  if (moveIndex >= 150) return MOVE_LEVEL_COLORS.extreme
  if (moveIndex >= 100) return MOVE_LEVEL_COLORS.high
  if (moveIndex >= 70) return MOVE_LEVEL_COLORS.moderate
  return MOVE_LEVEL_COLORS.low
}

// Helper to get MOVE level label
const getMoveLevel = (moveIndex: number): string => {
  if (moveIndex >= 150) return 'extreme'
  if (moveIndex >= 100) return 'high'
  if (moveIndex >= 70) return 'moderate'
  return 'low'
}

export default function WealthEffect() {
  const [activeChart, setActiveChart] = useState<'A' | 'B' | 'D'>('A')
  const [liquidityViewMode, setLiquidityViewMode] = useState<'timeline' | 'scatter'>('timeline')
  const [liquidityZoomRange, setLiquidityZoomRange] = useState<[number, number] | null>(null)
  const [selectedRegimes, setSelectedRegimes] = useState<Set<string>>(new Set()) // Empty set = show all
  const [showRegimeEducation, setShowRegimeEducation] = useState(false) // Educational popup
  const [collapsedPanels, setCollapsedPanels] = useState<Set<string>>(new Set()) // Track collapsed help panels

  // Fetch analysis data (cached - no refetching on focus/navigation)
  const { data: analysis, isLoading: analysisLoading, error: analysisError } = useQuery({
    queryKey: ['wealth-effect-analysis'],
    queryFn: async () => {
      const response = await axios.get<WealthEffectAnalysis>('/api/wealth-effect/analysis')
      return response.data
    },
    staleTime: 30 * 60 * 1000, // Data is fresh for 30 minutes
    refetchInterval: false, // Don't auto-refetch
    refetchOnWindowFocus: false, // Don't refetch when window regains focus
  })

  // Memoized chart data
  const chartAData = useMemo(() => {
    if (!analysis?.chartAData) return []
    // Sample every 4th point for quarterly data display
    return analysis.chartAData.filter((_, i) => i % 1 === 0)
  }, [analysis?.chartAData])

  const chartBData = useMemo(() => {
    if (!analysis?.chartBData) return []
    // Sample monthly data for readability (every 3rd point)
    // But always include the last point to show latest data
    const filtered = analysis.chartBData.filter((_, i) => i % 3 === 0)
    const lastPoint = analysis.chartBData[analysis.chartBData.length - 1]
    // Only add last point if it's not already included
    if (filtered.length === 0 || filtered[filtered.length - 1].date !== lastPoint.date) {
      filtered.push(lastPoint)
    }
    return filtered
  }, [analysis?.chartBData])

  // Calculate move intensity based on magnitude thresholds
  const calculateIntensity = useMemo(() => {
    return (spyReturn: number, tltReturn: number): 'Strong' | 'Moderate' | 'Marginal' => {
      const spyAbs = Math.abs(spyReturn)
      const tltAbs = Math.abs(tltReturn)
      
      // Strong: SPY > 1.0% OR TLT > 0.75%
      if (spyAbs > 1.0 || tltAbs > 0.75) return 'Strong'
      // Moderate: SPY > 0.3% OR TLT > 0.25%
      if (spyAbs > 0.3 || tltAbs > 0.25) return 'Moderate'
      // Marginal: small moves
      return 'Marginal'
    }
  }, [])

  // Yield Environment Classification (academic framework)
  // Based on Campbell, Sunderam & Viceira research on stock-bond correlation drivers
  const getYieldEnvironment = useMemo(() => {
    return (tenYearYield: number): { level: 'Low' | 'Mid' | 'High', description: string } => {
      if (tenYearYield < 2.5) {
        return { level: 'Low', description: 'Deflation regime - bonds = safe haven' }
      } else if (tenYearYield < 4.0) {
        return { level: 'Mid', description: 'Neutral - depends on trajectory' }
      } else {
        return { level: 'High', description: 'Inflation regime - bonds = risky' }
      }
    }
  }, [])

  // Behavior Classification: Is this quadrant EXPECTED or ATYPICAL given the environment?
  // Academic insight: Stock-bond correlation depends on what's driving markets
  // - Growth shocks → negative correlation (bonds hedge stocks)
  // - Inflation shocks → positive correlation (both hurt by rates)
  const _getBehaviorType = useMemo(() => {
    return (
      quadrant: 'Q1' | 'Q2' | 'Q3' | 'Q4',
      yieldEnv: 'Low' | 'Mid' | 'High',
      correlation: number | null | undefined
    ): { type: 'Expected' | 'Atypical' | 'Crisis' | 'Unusual', emoji: string, color: string } => {
      const corr = correlation ?? 0
      const isNegativeCorrelation = corr < -0.1
      const isPositiveCorrelation = corr > 0.1
      
      // Q3 (Liquidity Crisis) analysis - most critical
      if (quadrant === 'Q3') {
        if (yieldEnv === 'Low') {
          // In low-yield env, bonds SHOULD rally when stocks fall
          // Q3 here is a TRUE crisis signal
          return { type: 'Crisis', emoji: '⛔', color: 'text-red-500' }
        } else if (yieldEnv === 'High') {
          // In high-yield env, both can fall together (inflation shock)
          // Q3 is more "expected" but still concerning
          if (isPositiveCorrelation) {
            return { type: 'Expected', emoji: '⚡', color: 'text-amber-400' }
          }
          return { type: 'Atypical', emoji: '⚠️', color: 'text-orange-400' }
        } else {
          // Mid yield - depends on correlation regime
          if (isNegativeCorrelation) {
            return { type: 'Atypical', emoji: '⚠️', color: 'text-orange-400' }
          }
          return { type: 'Expected', emoji: '⚡', color: 'text-amber-400' }
        }
      }
      
      // Q2 (Flight to Quality) analysis
      if (quadrant === 'Q2') {
        if (yieldEnv === 'Low' || isNegativeCorrelation) {
          // Expected in deflation/negative correlation regime
          return { type: 'Expected', emoji: '✅', color: 'text-emerald-400' }
        } else if (yieldEnv === 'High') {
          // Surprising - growth fear overriding inflation
          return { type: 'Atypical', emoji: '🔄', color: 'text-cyan-400' }
        }
        return { type: 'Expected', emoji: '✅', color: 'text-emerald-400' }
      }
      
      // Q4 (Risk-On) analysis
      if (quadrant === 'Q4') {
        // Generally expected during expansion/normalization
        if (yieldEnv === 'High') {
          return { type: 'Expected', emoji: '✅', color: 'text-emerald-400' }
        }
        return { type: 'Expected', emoji: '✅', color: 'text-emerald-400' }
      }
      
      // Q1 (Goldilocks) analysis
      if (quadrant === 'Q1') {
        // Unusual - typically only in QE/Fed easing regimes
        if (yieldEnv === 'Low') {
          return { type: 'Unusual', emoji: '🤔', color: 'text-violet-400' }
        } else if (yieldEnv === 'High') {
          return { type: 'Unusual', emoji: '🤔', color: 'text-violet-400' }
        }
        return { type: 'Unusual', emoji: '🤔', color: 'text-violet-400' }
      }
      
      return { type: 'Expected', emoji: '✅', color: 'text-slate-400' }
    }
  }, [])

  // Map backend regime names to display info
  const _getRegimeDisplay = useMemo(() => {
    return (regime: string | null | undefined): { 
      name: string, emoji: string, color: string, bgColor: string, description: string 
    } => {
      switch (regime) {
        case 'LIQUIDITY_CRISIS':
          return { name: 'LIQUIDITY CRISIS', emoji: '🔥', color: 'text-red-500', bgColor: 'bg-red-900/40', description: 'MOVE >140 - systemic stress' }
        case 'STAGFLATION':
          return { name: 'STAGFLATION', emoji: '💀', color: 'text-red-400', bgColor: 'bg-red-900/30', description: 'High rates + bonds don\'t hedge' }
        case 'INFLATION_STRESS':
          return { name: 'INFLATION STRESS', emoji: '🔥', color: 'text-orange-400', bgColor: 'bg-orange-900/30', description: 'CPI >3%, bonds risky' }
        case 'HAWKISH':
          return { name: 'HAWKISH', emoji: '🦅', color: 'text-amber-400', bgColor: 'bg-amber-900/30', description: 'Fed Funds >3.5%, CPI >3%' }
        case 'RATE_NORMALIZATION':
          return { name: 'RATE NORMALIZATION', emoji: '📉', color: 'text-sky-400', bgColor: 'bg-sky-900/30', description: 'Fed cutting from restrictive' }
        case 'TIGHTENING_PLATEAU':
          return { name: 'TIGHTENING PLATEAU', emoji: '⏸️', color: 'text-amber-300', bgColor: 'bg-amber-900/20', description: 'Rates high, inflation moderating' }
        case 'DOVISH_PIVOT':
          return { name: 'DOVISH', emoji: '🕊️', color: 'text-emerald-400', bgColor: 'bg-emerald-900/30', description: 'Fed Funds <2.5%, accommodative' }
        case 'RECESSION_WATCH':
          return { name: 'RECESSION WATCH', emoji: '⚠️', color: 'text-amber-400', bgColor: 'bg-amber-900/30', description: 'Curve deeply inverted' }
        case 'FLIGHT_TO_QUALITY':
          return { name: 'FLIGHT TO QUALITY', emoji: '↗', color: 'text-emerald-400', bgColor: 'bg-emerald-900/30', description: 'Bonds hedging equities' }
        case 'GOLDILOCKS':
          return { name: 'GOLDILOCKS', emoji: '✨', color: 'text-cyan-400', bgColor: 'bg-cyan-900/30', description: 'Low vol, controlled inflation' }
        case 'RISK_ON':
          return { name: 'RISK-ON', emoji: '📈', color: 'text-green-400', bgColor: 'bg-green-900/30', description: 'Normal conditions' }
        case 'TRANSITIONAL':
        default:
          return { name: 'TRANSITIONAL', emoji: '🔄', color: 'text-slate-400', bgColor: 'bg-slate-800/30', description: 'Mixed signals' }
      }
    }
  }, [])

  // Full dataset with recency metadata - use backend's regime classification
  const chartCDataFull = useMemo(() => {
    if (!analysis?.chartCData) return []
    const data = analysis.chartCData
    const totalPoints = data.length
    
    return data.map((point, index) => {
      // Use backend's regime, which is based on comprehensive Fed/CPI/yield analysis
      // The API sends 'regime' field (e.g., "HAWKISH", "GOLDILOCKS", etc.)
      const regime = point.regime ?? 'TRANSITIONAL'
      return {
        ...point,
        recency: totalPoints > 1 ? index / (totalPoints - 1) : 1,
        isRecent: index >= totalPoints - 5,
        isToday: index === totalPoints - 1,
        regime, // Backend-computed regime
      }
    })
  }, [analysis?.chartCData])

  // Get all unique regimes from data
  const allRegimes = useMemo(() => {
    const regimes = new Set<string>()
    chartCDataFull.forEach(point => {
      if ((point as any).regime) {
        regimes.add((point as any).regime)
      }
    })
    return Array.from(regimes).sort()
  }, [chartCDataFull])

  // Calculate regime counts for the side panel
  const _regimeCounts = useMemo(() => {
    const counts: Record<string, number> = {}
    chartCDataFull.forEach(point => {
      const regime = (point as any).regime
      if (regime) {
        counts[regime] = (counts[regime] || 0) + 1
      }
    })
    return counts
  }, [chartCDataFull])

  // Total data points for percentage calculation
  const _totalDataPoints = chartCDataFull.length

  // Filtered data based on zoom range and selected regimes (default: show all)
  // Note: For Brush to work correctly, we need to track indices relative to full dataset
  const _chartCData = useMemo(() => {
    if (!chartCDataFull.length) return []
    
    let filtered = chartCDataFull
    
    // Apply zoom filter
    if (liquidityZoomRange) {
      const [startIdx, endIdx] = liquidityZoomRange
      filtered = filtered.slice(Math.max(0, startIdx), Math.min(chartCDataFull.length, endIdx + 1))
    }
    
    // Apply regime filter (empty set = show all)
    if (selectedRegimes.size > 0) {
      filtered = filtered.filter(point => {
        const regime = (point as any).regime
        return regime && selectedRegimes.has(regime)
      })
    }
    
    return filtered
  }, [chartCDataFull, liquidityZoomRange, selectedRegimes])

  // Toggle regime selection
  const _toggleRegime = (regime: string) => {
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

  // Select all regimes
  const _selectAllRegimes = () => {
    setSelectedRegimes(new Set(allRegimes))
  }

  // Deselect all regimes (show all)
  const _deselectAllRegimes = () => {
    setSelectedRegimes(new Set())
  }

  // Status badge colors
  const _getStatusColor = (status: string) => {
    switch (status.toLowerCase()) {
      case 'active':
      case 'high':
      case 'fragile':
        return 'bg-red-500/20 text-red-400 border-red-500/30'
      case 'medium':
      case 'elevated':
        return 'bg-amber-500/20 text-amber-400 border-amber-500/30'
      default:
        return 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
    }
  }

  if (analysisLoading) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-amber-500 mx-auto mb-4" />
          <p className="text-slate-400 font-mono">Loading Wealth Analysis...</p>
        </div>
      </div>
    )
  }

  if (analysisError) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-400 font-mono mb-4">Failed to load analysis</p>
          <p className="text-slate-500 text-sm">Please refresh data from the Data Ingestion panel</p>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full bg-slate-950 text-slate-100 flex flex-col overflow-hidden">
      <main className="flex-1 max-w-[2400px] w-full mx-auto px-2 md:px-4 py-2 md:py-3 flex flex-col overflow-hidden">
        {/* Chart Tabs Row */}
        <div className="flex items-center justify-end gap-4 flex-shrink-0 mb-2">
          {/* Chart Tabs */}
          <div className="flex gap-1.5">
            {[
              { id: 'A', label: 'Wealth Composition', desc: 'Equities and Real Estate' },
              { id: 'B', label: 'Pressure Gauge', desc: 'Yields & ERP' },
              { id: 'D', label: 'Balance Sheet', desc: 'Z.1 B.103 Full View' },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveChart(tab.id as 'A' | 'B' | 'D')}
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

        {/* Chart Container - Fills remaining space */}
        <div className="flex-1 bg-slate-900/50 rounded-xl border border-slate-800 p-4 overflow-hidden">
          {activeChart === 'A' && (
            <div className="flex gap-4 h-full">
              {/* Main Chart Area */}
              <div className="flex-1 flex flex-col min-w-0">
                <div className="flex items-start justify-between mb-2">
                  <div>
                    <h3 className="text-xl 2xl:text-2xl font-semibold text-slate-200">
                      Household Wealth Composition
                    </h3>
                    <p className="text-slate-500 text-base 2xl:text-lg">
                      Equities and Real Estate as % of Net Worth (1990–Present)
                    </p>
                  </div>
                  {/* Current metrics - card style */}
                  {analysis?.currentWealth && (
                    <div className="flex gap-2">
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">Equities</span>
                        <div className="text-lg font-mono font-bold text-emerald-400">
                          {analysis.currentWealth.equityPct.toFixed(1)}%
                        </div>
                      </div>
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">Real Estate</span>
                        <div className="text-lg font-mono font-bold text-blue-400">
                          {analysis.currentWealth.realEstatePct.toFixed(1)}%
                        </div>
                      </div>
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">Ratio</span>
                        <div className={`text-lg font-mono font-bold ${
                          analysis.currentWealth.wealthRatio >= 1.0 ? 'text-red-400' :
                          analysis.currentWealth.wealthRatio >= 0.8 ? 'text-amber-400' : 'text-emerald-400'
                        }`}>
                          {analysis.currentWealth.wealthRatio.toFixed(3)}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
                
                {/* Chart - fills available space */}
                <div className="flex-1 min-h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartAData} margin={{ top: 20, right: 10, left: 10, bottom: 20 }}>
                      <defs>
                        <linearGradient id="colorEquity" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={COLORS.equity} stopOpacity={0.7}/>
                          <stop offset="95%" stopColor={COLORS.equity} stopOpacity={0.1}/>
                        </linearGradient>
                        <linearGradient id="colorRealEstate" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={COLORS.realEstate} stopOpacity={0.7}/>
                          <stop offset="95%" stopColor={COLORS.realEstate} stopOpacity={0.1}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                      <XAxis
                        dataKey="date"
                        stroke="#64748b"
                        tick={{ fill: '#94a3b8', fontSize: 11 }}
                        tickFormatter={(value) => value.substring(0, 4)}
                      />
                      <YAxis
                        stroke="#64748b"
                        tick={{ fill: '#94a3b8', fontSize: 11 }}
                        tickFormatter={(value) => `${value.toFixed(0)}%`}
                        domain={[0, 40]}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#1e293b',
                          border: '1px solid #475569',
                          borderRadius: '12px',
                          color: '#f1f5f9',
                          padding: '12px 16px',
                          boxShadow: '0 10px 40px rgba(0,0,0,0.5)',
                        }}
                        labelFormatter={(label) => `📅 ${label}`}
                        formatter={(value: number, name: string, props) => {
                          const ratio = props.payload?.wealthRatio?.toFixed(3) || 'N/A'
                          return [
                            `${value.toFixed(1)}%`,
                            name === 'equityPct' ? `Equities (Ratio: ${ratio})` : 'Real Estate'
                          ]
                        }}
                      />
                      
                      {/* Historical Event Annotations - positioned to avoid overlap */}
                      {/* Dot-Com Bubble (1999-2000) - Peak equity overweight */}
                      <ReferenceArea
                        x1="1999-03-31"
                        x2="2000-09-30"
                        fill="#ef4444"
                        fillOpacity={0.15}
                        label={{ value: '📉 Dot-Com', fill: '#ef4444', fontSize: 18, position: 'insideTopLeft', fontWeight: 'bold' }}
                      />
                      {/* Housing Bubble Peak (2006-2007) - Real estate at max */}
                      <ReferenceArea
                        x1="2006-03-31"
                        x2="2007-06-30"
                        fill="#f59e0b"
                        fillOpacity={0.15}
                        label={{ value: '🏠 Housing Peak', fill: '#f59e0b', fontSize: 18, position: 'insideBottomRight', fontWeight: 'bold' }}
                      />
                      {/* GFC (2008-2009) - Crash period */}
                      <ReferenceArea
                        x1="2008-09-30"
                        x2="2009-03-31"
                        fill="#dc2626"
                        fillOpacity={0.15}
                        label={{ value: '💥 GFC', fill: '#dc2626', fontSize: 18, position: 'insideTopLeft', fontWeight: 'bold' }}
                      />
                      {/* COVID Crash (2020) - V-shaped recovery */}
                      <ReferenceArea
                        x1="2020-03-31"
                        x2="2020-06-30"
                        fill="#8b5cf6"
                        fillOpacity={0.15}
                        label={{ value: '🦠 COVID', fill: '#8b5cf6', fontSize: 18, position: 'insideTopLeft', fontWeight: 'bold' }}
                      />
                      {/* 2021-2022 Peak & Correction - Latest flip */}
                      <ReferenceArea
                        x1="2021-09-30"
                        x2="2022-06-30"
                        fill="#f97316"
                        fillOpacity={0.12}
                        label={{ value: '📉 2022', fill: '#f97316', fontSize: 18, position: 'insideBottomLeft', fontWeight: 'bold' }}
                      />
                      
                      {/* Overlapping Areas (not stacked) for direct comparison */}
                      <Area
                        type="monotone"
                        dataKey="realEstatePct"
                        stroke={COLORS.realEstate}
                        strokeWidth={2}
                        fill="url(#colorRealEstate)"
                        name="realEstatePct"
                      />
                      <Area
                        type="monotone"
                        dataKey="equityPct"
                        stroke={COLORS.equity}
                        strokeWidth={2}
                        fill="url(#colorEquity)"
                        name="equityPct"
                      />
                      
                      {/* Reference line where lines cross (flip point) */}
                      <ReferenceLine 
                        y={27} 
                        stroke="#64748b" 
                        strokeDasharray="8 4"
                        strokeWidth={1}
                        label={{ value: '~27% Crossover Zone', fill: '#64748b', fontSize: 10, position: 'insideRight' }} 
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
                
                {/* Bottom legend bar */}
                <div className="mt-2 flex gap-4">
                  <div className="flex items-center gap-1.5">
                    <div className="w-4 h-2 rounded" style={{ backgroundColor: COLORS.equity }} />
                    <span className="text-slate-400 text-xs">Equities (Corporate Stocks)</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <div className="w-4 h-2 rounded" style={{ backgroundColor: COLORS.realEstate }} />
                    <span className="text-slate-400 text-xs">Real Estate (Home Values)</span>
                  </div>
                </div>
              </div>
              
              {/* Educational Side Panel */}
              <div className="w-72 2xl:w-80 flex-shrink-0 space-y-2 overflow-y-auto custom-scrollbar">
                {/* What This Chart Shows */}
                <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-cyan-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-cyan-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('what-this-shows')) {
                          next.delete('what-this-shows')
                        } else {
                          next.add('what-this-shows')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('what-this-shows') ? '▶' : '▼'}</span>
                    What This Shows
                  </h4>
                  {!collapsedPanels.has('what-this-shows') && (
                  <div className="space-y-1.5 text-xs text-slate-400 leading-snug">
                    <p><span className="text-emerald-400">Green</span> = % of household wealth in stocks</p>
                    <p><span className="text-blue-400">Blue</span> = % of household wealth in homes</p>
                    <p>When <span className="text-emerald-400">green</span> crosses above <span className="text-blue-400">blue</span>, it's called a <span className="text-red-400">"Wealth Flip"</span></p>
                  </div>
                  )}
                </div>
                
                {/* The Wealth Flip Signal */}
                <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-amber-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-amber-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('wealth-flip')) {
                          next.delete('wealth-flip')
                        } else {
                          next.add('wealth-flip')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('wealth-flip') ? '▶' : '▼'}</span>
                    The "Wealth Flip"
                  </h4>
                  {!collapsedPanels.has('wealth-flip') && (
                  <div className="space-y-1.5 text-xs text-slate-400 leading-snug">
                    <p><span className="text-slate-200">Ratio &gt; 1.0</span> = Equities exceed Real Estate</p>
                    <p>This has <span className="text-amber-300">only happened twice</span> since 1990:</p>
                    <div className="pl-2 border-l-2 border-amber-700/50 space-y-1 mt-1">
                      <p><span className="text-red-400">2000</span>: Dot-Com crash followed</p>
                      <p><span className="text-orange-400">2021</span>: 2022 bear market followed</p>
                    </div>
                    <p className="mt-1">Current: <span className={analysis?.currentWealth?.wealthRatio && analysis.currentWealth.wealthRatio >= 1.0 ? 'text-red-400 font-bold' : 'text-emerald-400'}>{analysis?.currentWealth?.wealthRatio?.toFixed(3) || 'N/A'}</span></p>
                    <p className="mt-2 pt-2 border-t border-amber-700/30">
                      The <span className="text-amber-300">"Wealth Flip"</span> is an early indicator of significant deleveraging. When equities exceed real estate, significant deleveraging typically follows within <span className="text-amber-300">12-18 months</span>.
                    </p>
                  </div>
                  )}
                </div>
                
                {/* Mean Reversion Thesis */}
                <div className="bg-slate-800/60 rounded-lg border border-violet-700/30 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-violet-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-violet-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('mean-reversion')) {
                          next.delete('mean-reversion')
                        } else {
                          next.add('mean-reversion')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('mean-reversion') ? '▶' : '▼'}</span>
                    Mean Reversion
                  </h4>
                  {!collapsedPanels.has('mean-reversion') && (
                  <div className="space-y-1.5 text-xs text-slate-400 leading-snug">
                    <p>Historically, the ratio <span className="text-slate-200">reverts to ~0.6-0.7</span> (real estate dominant)</p>
                    <p>After the 2021 flip to <span className="text-red-400">1.17</span>, it corrected to <span className="text-amber-400">0.79</span> in 2022</p>
                    <p>Now at <span className={analysis?.currentWealth?.wealthRatio && analysis.currentWealth.wealthRatio >= 1.0 ? 'text-red-400' : 'text-amber-400'}>{analysis?.currentWealth?.wealthRatio?.toFixed(2) || 'N/A'}</span> → another flip in progress</p>
                  </div>
                  )}
                </div>
                
                {/* Historical Timeline */}
                <div className="bg-slate-800/60 rounded-lg border border-rose-700/30 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-rose-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-rose-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('key-events')) {
                          next.delete('key-events')
                        } else {
                          next.add('key-events')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('key-events') ? '▶' : '▼'}</span>
                    Key Events
                  </h4>
                  {!collapsedPanels.has('key-events') && (
                  <div className="space-y-1 text-xs">
                    <div className="flex gap-2">
                      <span className="text-slate-500 font-mono w-10 flex-shrink-0">1990</span>
                      <span className="text-slate-400">Ratio 0.30 (RE dominated 3:1)</span>
                    </div>
                    <div className="flex gap-2">
                      <span className="text-red-400 font-mono w-10 flex-shrink-0">2000</span>
                      <span className="text-slate-400">Near-flip (0.92) → Crash</span>
                    </div>
                    <div className="flex gap-2">
                      <span className="text-amber-400 font-mono w-10 flex-shrink-0">2006</span>
                      <span className="text-slate-400">RE peak (0.52) → GFC</span>
                    </div>
                    <div className="flex gap-2">
                      <span className="text-emerald-400 font-mono w-10 flex-shrink-0">2009</span>
                      <span className="text-slate-400">Post-GFC low (0.46)</span>
                    </div>
                    <div className="flex gap-2">
                      <span className="text-red-400 font-mono w-10 flex-shrink-0">2021</span>
                      <span className="text-slate-400">Historic flip (1.17) → Correction</span>
                    </div>
                    <div className="flex gap-2">
                      <span className="text-violet-400 font-mono w-10 flex-shrink-0">Now</span>
                      <span className="text-slate-400">Re-flipped to {analysis?.currentWealth?.wealthRatio?.toFixed(2) || '?'}</span>
                    </div>
                  </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {activeChart === 'B' && (
            <div className="flex gap-4 h-full">
              {/* Main Chart Area - Split into two stacked charts */}
              <div className="flex-1 flex flex-col min-w-0">
                <div className="flex items-start justify-between mb-2">
                  <div>
                    <h3 className="text-xl 2xl:text-2xl font-semibold text-slate-200">
                      The Pressure Gauge
                    </h3>                   
                  </div>
                  {/* Current metrics - card style */}
                  {analysis?.currentErp && (
                    <div className="flex items-center gap-2">
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">CAPE</span>
                        <span className={`text-lg font-mono font-bold ${
                          analysis.currentErp.forwardPE > 35 ? 'text-red-400' :
                          analysis.currentErp.forwardPE > 25 ? 'text-orange-400' :
                          analysis.currentErp.forwardPE > 18 ? 'text-emerald-400' : 'text-blue-400'
                        }`}>
                          {analysis.currentErp.forwardPE.toFixed(1)}x
                        </span>
                      </div>
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">ERP</span>
                        <span className={`text-lg font-mono font-bold ${
                          analysis.currentErp.erp < 0 ? 'text-red-400' :
                          analysis.currentErp.erp < 2 ? 'text-amber-400' : 'text-emerald-400'
                        }`}>{analysis.currentErp.erp.toFixed(2)}%</span>
                      </div>
                      {chartBData.length > 0 && chartBData[chartBData.length - 1]?.threeMonthYield != null && (
                        <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                          <span className="text-slate-500 text-[18px] uppercase tracking-wide block">3M</span>
                          <span className="text-lg font-mono font-bold text-cyan-400">{chartBData[chartBData.length - 1].threeMonthYield?.toFixed(2)}%</span>
                        </div>
                      )}
                      {chartBData.length > 0 && chartBData[chartBData.length - 1]?.sixMonthYield != null && (
                        <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                          <span className="text-slate-500 text-[18px] uppercase tracking-wide block">6M</span>
                          <span className="text-lg font-mono font-bold text-teal-400">{chartBData[chartBData.length - 1].sixMonthYield?.toFixed(2)}%</span>
                        </div>
                      )}
                      {chartBData.length > 0 && chartBData[chartBData.length - 1]?.twoYearYield != null && (
                        <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                          <span className="text-slate-500 text-[18px] uppercase tracking-wide block">2Y</span>
                          <span className="text-lg font-mono font-bold text-blue-400">{chartBData[chartBData.length - 1].twoYearYield?.toFixed(2)}%</span>
                        </div>
                      )}
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">10Y</span>
                        <span className="text-lg font-mono font-bold text-amber-400">{analysis.currentErp.tenYearYield.toFixed(2)}%</span>
                      </div>
                      {chartBData.length > 0 && chartBData[chartBData.length - 1]?.thirtyYearYield != null && (
                        <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                          <span className="text-slate-500 text-[18px] uppercase tracking-wide block">30Y</span>
                          <span className="text-lg font-mono font-bold text-purple-400">{chartBData[chartBData.length - 1].thirtyYearYield?.toFixed(2)}%</span>
                        </div>
                      )}
                      {/* Spread Metrics with Color Coding */}
                      {chartBData.length > 0 && chartBData[chartBData.length - 1]?.threeMonthYield != null && analysis.currentErp.tenYearYield != null && (
                        <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                          <span className="text-slate-500 text-[18px] uppercase tracking-wide block">10Y-3M</span>
                          <span className={`text-lg font-mono font-bold ${
                            (analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].threeMonthYield || 0)) < 0 ? 'text-red-400' :
                            (analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].threeMonthYield || 0)) < 0.5 ? 'text-orange-400' : 'text-emerald-400'
                          }`}>
                            {(analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].threeMonthYield || 0)).toFixed(2)}%
                          </span>
                        </div>
                      )}
                      {chartBData.length > 0 && chartBData[chartBData.length - 1]?.twoYearYield != null && analysis.currentErp.tenYearYield != null && (
                        <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                          <span className="text-slate-500 text-[18px] uppercase tracking-wide block">10Y-2Y</span>
                          <span className={`text-lg font-mono font-bold ${
                            (analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].twoYearYield || 0)) < 0 ? 'text-red-400' : 'text-emerald-400'
                          }`}>
                            {(analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].twoYearYield || 0)).toFixed(2)}%
                          </span>
                        </div>
                      )}
                      {chartBData.length > 0 && chartBData[chartBData.length - 1]?.thirtyYearYield != null && analysis.currentErp.tenYearYield != null && (
                        <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                          <span className="text-slate-500 text-[18px] uppercase tracking-wide block">30Y-10Y</span>
                          <span className={`text-lg font-mono font-bold ${
                            ((chartBData[chartBData.length - 1].thirtyYearYield || 0) - analysis.currentErp.tenYearYield) < 0 ? 'text-red-400' : 'text-emerald-400'
                          }`}>
                            {((chartBData[chartBData.length - 1].thirtyYearYield || 0) - analysis.currentErp.tenYearYield).toFixed(2)}%
                          </span>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* TOP CHART: Treasury Yields (30Y, 10Y, 2Y, 6M, and 3M) */}
                <div className="h-[48%] min-h-[200px]">
                  <div className="flex items-center gap-2 mb-1">
                    <div className="w-3 h-1 rounded" style={{ backgroundColor: '#8b5cf6' }} />
                    <span className="text-purple-400 text-xs font-semibold">30Y</span>
                    <div className="w-3 h-1 rounded" style={{ backgroundColor: COLORS.yield }} />
                    <span className="text-amber-400 text-xs font-semibold">10Y</span>
                    <div className="w-3 h-1 rounded" style={{ backgroundColor: '#3b82f6' }} />
                    <span className="text-blue-400 text-xs font-semibold">2Y</span>
                    <div className="w-3 h-1 rounded" style={{ backgroundColor: '#06b6d4' }} />
                    <span className="text-cyan-400 text-xs font-semibold">3M</span>
                    <div className="w-3 h-1 rounded" style={{ backgroundColor: '#14b8a6' }} />
                    <span className="text-teal-400 text-xs font-semibold">6M</span>
                    <span className="text-slate-500 text-[10px]">Treasury Yields</span>
                  </div>
                  <ResponsiveContainer width="100%" height="90%">
                    <LineChart data={chartBData} margin={{ top: 5, right: 10, left: 50, bottom: 0 }} syncId="pressureGauge">
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                      <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 10 }} tickFormatter={(value) => value.substring(0, 4)} hide />
                      <YAxis
                        stroke={COLORS.yield}
                        tick={{ fill: COLORS.yield, fontSize: 10 }}
                        tickFormatter={(value) => `${value.toFixed(0)}%`}
                        domain={[0, 10]}
                        width={40}
                        tickCount={11}
                      />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', color: '#f1f5f9', padding: '8px' }}
                        content={({ active, payload, label }) => {
                          if (active && payload && payload.length) {
                            const data = payload[0]?.payload as ChartBDataPoint
                            return (
                              <div className="bg-slate-800 border border-slate-600 rounded-lg p-2 shadow-xl text-xs">
                                <p className="text-slate-300 font-semibold mb-1">📅 {label}</p>
                                <div className="space-y-0.5">
                                  {data?.thirtyYearYield != null && (
                                    <div className="flex justify-between gap-3">
                                      <span className="text-purple-400">30Y:</span>
                                      <span className="font-mono text-purple-300">{data.thirtyYearYield.toFixed(2)}%</span>
                                    </div>
                                  )}
                                  <div className="flex justify-between gap-3">
                                    <span className="text-amber-400">10Y:</span>
                                    <span className="font-mono text-amber-300">{data?.tenYearYield?.toFixed(2)}%</span>
                                  </div>
                                  {data?.twoYearYield != null && (
                                    <div className="flex justify-between gap-3">
                                      <span className="text-blue-400">2Y:</span>
                                      <span className="font-mono text-blue-300">{data.twoYearYield.toFixed(2)}%</span>
                                    </div>
                                  )}
                                  {data?.sixMonthYield != null && (
                                    <div className="flex justify-between gap-3">
                                      <span className="text-teal-400">6M:</span>
                                      <span className="font-mono text-teal-300">{data.sixMonthYield.toFixed(2)}%</span>
                                    </div>
                                  )}
                                  {data?.threeMonthYield != null && (
                                    <div className="flex justify-between gap-3">
                                      <span className="text-cyan-400">3M:</span>
                                      <span className="font-mono text-cyan-300">{data.threeMonthYield.toFixed(2)}%</span>
                                    </div>
                                  )}
                                  {data?.threeMonthYield != null && data?.tenYearYield != null && (
                                    <div className="flex justify-between gap-3 pt-1 border-t border-slate-600">
                                      <span className="text-slate-500">10Y-3M Spread:</span>
                                      <span className={`font-mono font-bold ${
                                        (data.tenYearYield - data.threeMonthYield) < 0 ? 'text-red-400' : 
                                        (data.tenYearYield - data.threeMonthYield) < 0.5 ? 'text-orange-400' : 'text-emerald-400'
                                      }`}>
                                        {(data.tenYearYield - data.threeMonthYield).toFixed(2)}%
                                      </span>
                                    </div>
                                  )}
                                  {data?.twoYearYield != null && (
                                    <div className="flex justify-between gap-3">
                                      <span className="text-slate-500">10Y-2Y Spread:</span>
                                      <span className={`font-mono ${
                                        (data.tenYearYield - data.twoYearYield) < 0 ? 'text-red-400' : 'text-emerald-400'
                                      }`}>
                                        {(data.tenYearYield - data.twoYearYield).toFixed(2)}%
                                      </span>
                                    </div>
                                  )}
                                  {data?.sixMonthYield != null && data?.tenYearYield != null && (
                                    <div className="flex justify-between gap-3">
                                      <span className="text-slate-500">10Y-6M Spread:</span>
                                      <span className={`font-mono ${
                                        (data.tenYearYield - data.sixMonthYield) < 0 ? 'text-red-400' : 'text-emerald-400'
                                      }`}>
                                        {(data.tenYearYield - data.sixMonthYield).toFixed(2)}%
                                      </span>
                                    </div>
                                  )}
                                  {data?.thirtyYearYield != null && data?.tenYearYield != null && (
                                    <div className="flex justify-between gap-3">
                                      <span className="text-slate-500">30Y-10Y Spread:</span>
                                      <span className={`font-mono ${
                                        (data.thirtyYearYield - data.tenYearYield) < 0 ? 'text-red-400' : 'text-emerald-400'
                                      }`}>
                                        {(data.thirtyYearYield - data.tenYearYield).toFixed(2)}%
                                      </span>
                                    </div>
                                  )}
                                </div>
                              </div>
                            )
                          }
                          return null
                        }}
                      />
                      {/* Yield regime shading */}
                      <ReferenceArea y1={0} y2={2} fill="#3b82f6" fillOpacity={0.1} />
                      <ReferenceArea y1={2} y2={3.5} fill="#06b6d4" fillOpacity={0.1} />
                      <ReferenceArea y1={3.5} y2={5.5} fill="#10b981" fillOpacity={0.1} />
                      <ReferenceArea y1={5.5} y2={7.5} fill="#f59e0b" fillOpacity={0.1} />
                      <ReferenceArea y1={7.5} y2={16} fill="#ef4444" fillOpacity={0.1} />
                      {/* Historical markers */}
                      <ReferenceLine x="2000-03-01" stroke="#ef4444" strokeWidth={1} strokeDasharray="2 2" />
                      <ReferenceLine x="2009-03-01" stroke="#10b981" strokeWidth={1} strokeDasharray="2 2" />
                      <ReferenceLine x="2020-03-01" stroke="#8b5cf6" strokeWidth={1} strokeDasharray="2 2" />
                      {/* 3M Yield Line (behind all others - shortest maturity) */}
                      <Line type="monotone" dataKey="threeMonthYield" stroke="#06b6d4" strokeWidth={2} dot={false} />
                      {/* 6M Yield Line */}
                      <Line type="monotone" dataKey="sixMonthYield" stroke="#14b8a6" strokeWidth={2} dot={false} />
                      {/* 2Y Yield Line (behind 10Y and 30Y) */}
                      <Line type="monotone" dataKey="twoYearYield" stroke="#3b82f6" strokeWidth={2} dot={false} />
                      {/* 10Y Yield Line */}
                      <Line type="monotone" dataKey="tenYearYield" stroke={COLORS.yield} strokeWidth={2.5} dot={false} />
                      {/* 30Y Yield Line */}
                      <Line type="monotone" dataKey="thirtyYearYield" stroke="#8b5cf6" strokeWidth={2.5} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>

                {/* BOTTOM CHART: CAPE (Shiller P/E10) with Valuation Zones */}
                <div className="h-[52%] min-h-[200px]">
                  <div className="flex items-center gap-2 mb-1">
                    <div className="w-3 h-1 rounded" style={{ backgroundColor: '#06b6d4' }} />
                    <span className="text-cyan-400 text-xs font-semibold">Shiller CAPE (P/E10)</span>
                  </div>
                  <ResponsiveContainer width="100%" height="90%">
                    <LineChart data={chartBData} margin={{ top: 5, right: 10, left: 50, bottom: 20 }} syncId="pressureGauge">
                      <defs>
                        <filter id="capeGlow" x="-50%" y="-50%" width="200%" height="200%">
                          <feGaussianBlur stdDeviation="2" result="coloredBlur"/>
                          <feMerge>
                            <feMergeNode in="coloredBlur"/>
                            <feMergeNode in="SourceGraphic"/>
                          </feMerge>
                        </filter>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                      <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(value) => value.substring(0, 4)} />
                      <YAxis
                        stroke="#06b6d4"
                        tick={{ fill: '#06b6d4', fontSize: 10 }}
                        tickFormatter={(value) => `${value.toFixed(0)}x`}
                        domain={[8, 50]}
                        width={40}
                        tickCount={9}
                      />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569', borderRadius: '8px', color: '#f1f5f9', padding: '10px' }}
                        content={({ active, payload, label }) => {
                          if (active && payload && payload.length) {
                            const data = payload[0]?.payload as ChartBDataPoint
                            const cape = data?.cape || 0
                            let zone = 'fair'
                            if (cape > 35) zone = 'extreme'
                            else if (cape > 25) zone = 'expensive'
                            else if (cape > 18) zone = 'fair'
                            else if (cape > 12) zone = 'attractive'
                            else zone = 'generational'
                            return (
                              <div className="bg-slate-800 border border-slate-600 rounded-lg p-2 shadow-xl text-xs">
                                <p className="text-slate-300 font-semibold mb-1">📅 {label}</p>
                                <div className="space-y-0.5">
                                  <div className="flex justify-between gap-3">
                                    <span className="text-cyan-400">CAPE:</span>
                                    <span className={`font-mono font-bold ${
                                      cape > 35 ? 'text-red-400' :
                                      cape > 25 ? 'text-orange-400' :
                                      cape > 18 ? 'text-emerald-400' : 'text-blue-400'
                                    }`}>{cape?.toFixed(1)}x</span>
                                  </div>
                                  <div className="flex justify-between gap-3">
                                    <span className="text-slate-500">Zone:</span>
                                    <span className={`font-semibold uppercase ${
                                      zone === 'extreme' ? 'text-red-400' :
                                      zone === 'expensive' ? 'text-orange-400' :
                                      zone === 'fair' ? 'text-emerald-400' :
                                      zone === 'attractive' ? 'text-blue-400' : 'text-cyan-400'
                                    }`}>{zone}</span>
                                  </div>
                                  <div className="flex justify-between gap-3 text-slate-500">
                                    <span>10Y Yield:</span>
                                    <span className="font-mono">{data?.tenYearYield?.toFixed(2)}%</span>
                                  </div>
                                  <div className="flex justify-between gap-3 text-slate-500">
                                    <span>ERP:</span>
                                    <span className="font-mono">{data?.erp?.toFixed(2)}%</span>
                                  </div>
                                </div>
                              </div>
                            )
                          }
                          return null
                        }}
                      />
                      
                      {/* CAPE Valuation Zones - Historically Accurate */}
                      <ReferenceArea y1={35} y2={50} fill="#dc2626" fillOpacity={0.35}
                        label={{ value: 'EXTREME', fill: '#fca5a5', fontSize: 10, position: 'insideRight', fontWeight: 'bold' }} />
                      <ReferenceArea y1={25} y2={35} fill="#ea580c" fillOpacity={0.3}
                        label={{ value: 'EXPENSIVE', fill: '#fdba74', fontSize: 10, position: 'insideRight', fontWeight: 'bold' }} />
                      <ReferenceArea y1={18} y2={25} fill="#10b981" fillOpacity={0.25}
                        label={{ value: 'FAIR', fill: '#6ee7b7', fontSize: 10, position: 'insideRight', fontWeight: 'bold' }} />
                      <ReferenceArea y1={12} y2={18} fill="#3b82f6" fillOpacity={0.25}
                        label={{ value: 'ATTRACTIVE', fill: '#93c5fd', fontSize: 10, position: 'insideRight', fontWeight: 'bold' }} />
                      <ReferenceArea y1={8} y2={12} fill="#06b6d4" fillOpacity={0.25}
                        label={{ value: 'GENERATIONAL', fill: '#67e8f9', fontSize: 10, position: 'insideRight', fontWeight: 'bold' }} />
                      
                      {/* Historical markers - synced with top chart */}
                      <ReferenceLine x="2000-03-01" stroke="#ef4444" strokeWidth={1.5} strokeDasharray="4 4"
                        label={{ value: 'DOT-COM', fill: '#fca5a5', fontSize: 8, position: 'top' }} />
                      <ReferenceLine x="2009-03-01" stroke="#10b981" strokeWidth={1.5} strokeDasharray="4 4"
                        label={{ value: 'GFC', fill: '#6ee7b7', fontSize: 8, position: 'top' }} />
                      <ReferenceLine x="2020-03-01" stroke="#8b5cf6" strokeWidth={1.5} strokeDasharray="4 4"
                        label={{ value: 'COVID', fill: '#c4b5fd', fontSize: 8, position: 'top' }} />
                      
                      {/* Reference lines for key levels */}
                      <ReferenceLine y={25} stroke="#f59e0b" strokeWidth={1} strokeDasharray="4 4" />
                      <ReferenceLine y={18} stroke="#10b981" strokeWidth={1} strokeDasharray="4 4" />
                      
                      {/* CAPE Line - Main signal */}
                      <Line type="monotone" dataKey="cape" stroke="#06b6d4" strokeWidth={3} dot={false} filter="url(#capeGlow)" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>

              </div>

              {/* Educational Side Panel - CAPE-based */}
              <div className="w-72 2xl:w-80 flex-shrink-0 space-y-2 overflow-y-auto custom-scrollbar">
                {/* CAPE Valuation Zones */}
                <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-amber-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-amber-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('cape-zones')) {
                          next.delete('cape-zones')
                        } else {
                          next.add('cape-zones')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('cape-zones') ? '▶' : '▼'}</span>
                    CAPE Valuation Zones
                  </h4>
                  {!collapsedPanels.has('cape-zones') && (
                  <div className="space-y-1 text-xs">
                    <div className="flex justify-between items-center p-1 bg-red-900/40 border border-red-700/40 rounded">
                      <span className="text-red-400 font-semibold">&gt; 35x</span>
                      <span className="text-slate-400">🚨 Extreme (2000, 2021)</span>
                    </div>
                    <div className="flex justify-between items-center p-1 bg-orange-900/30 border border-orange-700/30 rounded">
                      <span className="text-orange-400 font-semibold">25-35x</span>
                      <span className="text-slate-400">🟠 Expensive</span>
                    </div>
                    <div className="flex justify-between items-center p-1 bg-emerald-900/30 border border-emerald-700/30 rounded">
                      <span className="text-emerald-400 font-semibold">18-25x</span>
                      <span className="text-slate-400">🟢 Fair Value</span>
                    </div>
                    <div className="flex justify-between items-center p-1 bg-blue-900/30 border border-blue-700/30 rounded">
                      <span className="text-blue-400 font-semibold">12-18x</span>
                      <span className="text-slate-400">💎 Attractive</span>
                    </div>
                    <div className="flex justify-between items-center p-1 bg-cyan-900/30 border border-cyan-700/30 rounded">
                      <span className="text-cyan-400 font-semibold">&lt; 12x</span>
                      <span className="text-slate-400">🎯 Generational (rare)</span>
                    </div>
                  </div>
                  )}
                </div>

                {/* Yield Spreads Description */}
                {analysis?.currentErp && chartBData.length > 0 && (
                  <div className="bg-slate-800/60 rounded-lg border border-violet-700/30 p-2.5">
                    <h4 
                      className="text-base 2xl:text-lg font-semibold text-violet-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-violet-300 transition-colors"
                      onClick={() => {
                        setCollapsedPanels(prev => {
                          const next = new Set(prev)
                          if (next.has('yield-spreads')) {
                            next.delete('yield-spreads')
                          } else {
                            next.add('yield-spreads')
                          }
                          return next
                        })
                      }}
                    >
                      <span className="text-xs mr-1">{collapsedPanels.has('yield-spreads') ? '▶' : '▼'}</span>
                      Yield Spreads
                    </h4>
                    {!collapsedPanels.has('yield-spreads') && (
                    <>
                      <div className="text-xs text-slate-400 leading-snug space-y-2">
                        <p>
                          <span className="text-cyan-400 font-semibold">10Y-3M Spread:</span> The most reliable recession indicator (Estrella-Mishkin research). Positive spread indicates healthy yield curve; negative (inverted) signals recession risk, typically 12-24 months ahead. Has predicted every U.S. recession since the 1950s.
                        </p>
                        <p>
                          <span className="text-cyan-400 font-semibold">10Y-2Y Spread:</span> Most widely watched indicator. Preceded every recession since the 1970s. Steep curve (&gt;200 bps) signals strong growth; inverted curve signals economic contraction ahead.
                        </p>
                        <p>
                          <span className="text-cyan-400 font-semibold">30Y-10Y Spread:</span> Measures long-term term premium and growth expectations. Widening indicates strong long-term outlook; narrowing suggests growth concerns or flight to quality.
                        </p>
                      </div>
                      {chartBData[chartBData.length - 1]?.threeMonthYield != null && (
                      <div className="mt-2 pt-2 border-t border-slate-700/50 text-xs space-y-1">
                        <div className="flex justify-between">
                          <span className="text-slate-500">10Y-3M Spread:</span>
                          <span className={`font-mono font-bold ${
                            (analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].threeMonthYield || 0)) < 0 ? 'text-red-400' :
                            (analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].threeMonthYield || 0)) < 0.5 ? 'text-orange-400' : 'text-emerald-400'
                          }`}>
                            {(analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].threeMonthYield || 0)).toFixed(2)}%
                          </span>
                        </div>
                        {chartBData[chartBData.length - 1]?.twoYearYield != null && (
                          <div className="flex justify-between">
                            <span className="text-slate-500">10Y-2Y Spread:</span>
                            <span className={`font-mono ${
                              (analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].twoYearYield || 0)) < 0 ? 'text-red-400' : 'text-emerald-400'
                            }`}>
                              {(analysis.currentErp.tenYearYield - (chartBData[chartBData.length - 1].twoYearYield || 0)).toFixed(2)}%
                            </span>
                          </div>
                        )}
                        {chartBData[chartBData.length - 1]?.thirtyYearYield != null && (
                          <div className="flex justify-between">
                            <span className="text-slate-500">30Y-10Y Spread:</span>
                            <span className={`font-mono ${
                              ((chartBData[chartBData.length - 1].thirtyYearYield || 0) - analysis.currentErp.tenYearYield) < 0 ? 'text-red-400' : 'text-emerald-400'
                            }`}>
                              {((chartBData[chartBData.length - 1].thirtyYearYield || 0) - analysis.currentErp.tenYearYield).toFixed(2)}%
                            </span>
                          </div>
                        )}
                      </div>
                      )}
                    </>
                    )}
                  </div>
                )}

                {/* Historical Context - CAPE-based */}
                <div className="bg-slate-800/60 rounded-lg border border-rose-700/30 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-rose-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-rose-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('cape-history')) {
                          next.delete('cape-history')
                        } else {
                          next.add('cape-history')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('cape-history') ? '▶' : '▼'}</span>
                    CAPE History
                  </h4>
                  {!collapsedPanels.has('cape-history') && (
                  <>
                    <div className="space-y-1 text-xs">
                      <div className="flex gap-2">
                        <span className="text-red-400 font-mono font-bold w-12 flex-shrink-0">2000</span>
                        <span className="text-slate-400">CAPE hit <span className="text-red-300">44x</span> → 50% crash followed</span>
                      </div>
                      <div className="flex gap-2">
                        <span className="text-amber-400 font-mono font-bold w-12 flex-shrink-0">2007</span>
                        <span className="text-slate-400">CAPE ~<span className="text-amber-300">27x</span> → GFC crash to 13x</span>
                      </div>
                      <div className="flex gap-2">
                        <span className="text-blue-400 font-mono font-bold w-12 flex-shrink-0">2009</span>
                        <span className="text-slate-400">CAPE hit <span className="text-blue-300">13x</span> → Generational buy</span>
                      </div>
                      <div className="flex gap-2">
                        <span className="text-emerald-400 font-mono font-bold w-12 flex-shrink-0">2020</span>
                        <span className="text-slate-400">CAPE dropped to <span className="text-emerald-300">24x</span> → Good entry</span>
                      </div>
                      <div className="flex gap-2">
                        <span className="text-orange-400 font-mono font-bold w-12 flex-shrink-0">2022</span>
                        <span className="text-slate-400">CAPE fell to <span className="text-blue-300">17x</span> → Attractive</span>
                      </div>
                      <div className="flex gap-2">
                        <span className="text-violet-400 font-mono font-bold w-12 flex-shrink-0">Now</span>
                        <span className="text-slate-400">CAPE <span className={analysis?.currentErp && analysis.currentErp.forwardPE > 25 ? 'text-orange-300' : 'text-emerald-300'}>{analysis?.currentErp?.forwardPE.toFixed(1) || '?'}x</span></span>
                      </div>
                    </div>
                    <div className="mt-2 p-1.5 bg-cyan-900/20 rounded border border-cyan-700/30">
                      <p className="text-xs text-slate-400 leading-snug">
                        💡 <span className="text-cyan-300">Key insight:</span> CAPE correctly identified every major market extreme - no false signals from yield regimes.
                      </p>
                    </div>
                  </>
                  )}
                </div>

                {/* What is CAPE? */}
                <div className="bg-gradient-to-br from-cyan-900/30 to-slate-800/60 rounded-lg border border-cyan-700/50 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-cyan-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-cyan-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('what-is-cape')) {
                          next.delete('what-is-cape')
                        } else {
                          next.add('what-is-cape')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('what-is-cape') ? '▶' : '▼'}</span>
                    What is CAPE?
                  </h4>
                  {!collapsedPanels.has('what-is-cape') && (
                  <div className="space-y-1.5 text-xs text-slate-400 leading-snug">
                    <p><span className="text-slate-200">Shiller P/E10</span> = Price / (10-year avg. inflation-adjusted earnings)</p>
                    <p><span className="text-slate-200">Why better:</span> Smooths out business cycle noise</p>
                    <p><span className="text-slate-200">Track record:</span> CAPE &gt; 30 has always preceded major corrections</p>
                  </div>
                  )}
                </div>

                {/* Why Not ERP? */}
                <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-2.5">
                  <h4 
                    className="text-base 2xl:text-lg font-semibold text-slate-400 uppercase tracking-wider mb-1.5 flex items-center gap-1 cursor-pointer hover:text-slate-300 transition-colors"
                    onClick={() => {
                      setCollapsedPanels(prev => {
                        const next = new Set(prev)
                        if (next.has('why-not-erp')) {
                          next.delete('why-not-erp')
                        } else {
                          next.add('why-not-erp')
                        }
                        return next
                      })
                    }}
                  >
                    <span className="text-xs mr-1">{collapsedPanels.has('why-not-erp') ? '▶' : '▼'}</span>
                    Why Not ERP?
                  </h4>
                  {!collapsedPanels.has('why-not-erp') && (
                  <div className="space-y-1.5 text-xs text-slate-500 leading-snug">
                    <p><span className="text-slate-400">Problem 1:</span> In 1990s (6-8% yields), even normal P/E ratios showed "bubble" ERP</p>
                    <p><span className="text-slate-400">Problem 2:</span> In ZIRP era (0-2% yields), bad valuations showed "good" ERP</p>
                    <p><span className="text-slate-400">Solution:</span> CAPE is yield-independent and has 100+ years of validation</p>
                  </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Chart C (Liquidity Map) moved to separate page at /liquidity-map */}
          {/* Chart C removed - now at /liquidity-map */}

          {/* Chart D: Full Balance Sheet (Z.1 B.103) */}
          {activeChart === 'D' && (
            <div className="flex gap-4 h-full">
              {/* Main Chart Area */}
              <div className="flex-1 flex flex-col min-w-0">
                <div className="flex items-start justify-between mb-2">
                  <div>
                    <h3 className="text-xl 2xl:text-2xl font-semibold text-slate-200">
                      Household Balance Sheet (Z.1 B.103)
                    </h3>
                    <p className="text-slate-500 text-base 2xl:text-lg">
                      Fed Flow of Funds: Complete Asset Allocation & Leverage Metrics
                    </p>
                  </div>
                  {/* Current status - card style */}
                  {analysis?.currentBalanceSheet && (
                    <div className="flex gap-2">
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">Net Worth</span>
                        <span className="text-lg font-mono font-bold text-cyan-400">
                          ${analysis.currentBalanceSheet.netWorth.toFixed(1)}T
                        </span>
                      </div>
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">Leverage</span>
                        <span className={`text-lg font-mono font-bold ${
                          analysis.currentBalanceSheet.leverageStatus === 'healthy' ? 'text-emerald-400' :
                          analysis.currentBalanceSheet.leverageStatus === 'moderate' ? 'text-amber-400' : 'text-red-400'
                        }`}>
                          {analysis.currentBalanceSheet.leverageStatus?.toUpperCase() || 'N/A'}
                        </span>
                      </div>
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">Liquidity</span>
                        <span className={`text-lg font-mono font-bold ${
                          analysis.currentBalanceSheet.liquidityStatus === 'strong' ? 'text-emerald-400' :
                          analysis.currentBalanceSheet.liquidityStatus === 'adequate' ? 'text-blue-400' : 'text-amber-400'
                        }`}>
                          {analysis.currentBalanceSheet.liquidityStatus?.toUpperCase() || 'N/A'}
                        </span>
                      </div>
                      <div className="bg-slate-800/60 border border-slate-700/50 rounded-lg px-3 py-1.5 text-center">
                        <span className="text-slate-500 text-[18px] uppercase tracking-wide block">Debt Ratio</span>
                        <span className={`text-lg font-mono font-bold ${
                          ((analysis.currentBalanceSheet.totalLiabilities / analysis.currentBalanceSheet.totalAssets) || 0) < 0.12 ? 'text-emerald-400' :
                          ((analysis.currentBalanceSheet.totalLiabilities / analysis.currentBalanceSheet.totalAssets) || 0) < 0.15 ? 'text-amber-400' : 'text-red-400'
                        }`}>
                          {analysis.currentBalanceSheet.totalAssets > 0 
                            ? ((analysis.currentBalanceSheet.totalLiabilities / analysis.currentBalanceSheet.totalAssets) * 100).toFixed(1)
                            : '0.0'}%
                        </span>
                      </div>
                    </div>
                  )}
                </div>
                
                {/* Main Chart - Asset Allocation Stacked Area */}
                <div className="flex-1 min-h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart 
                      data={analysis?.chartDData || []} 
                      margin={{ top: 20, right: -5, left: 10, bottom: 20 }}
                    >
                      <defs>
                        <linearGradient id="colorEquities" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#22c55e" stopOpacity={0.7}/>
                          <stop offset="95%" stopColor="#22c55e" stopOpacity={0.2}/>
                        </linearGradient>
                        <linearGradient id="colorRealEstateD" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.7}/>
                          <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.2}/>
                        </linearGradient>
                        <linearGradient id="colorPensions" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#a855f7" stopOpacity={0.7}/>
                          <stop offset="95%" stopColor="#a855f7" stopOpacity={0.2}/>
                        </linearGradient>
                        <linearGradient id="colorDeposits" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.7}/>
                          <stop offset="95%" stopColor="#f59e0b" stopOpacity={0.2}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                      <XAxis
                        dataKey="date"
                        stroke="#64748b"
                        tick={{ fill: '#94a3b8', fontSize: 11 }}
                        tickFormatter={(value) => value.substring(0, 4)}
                      />
                      <YAxis
                        yAxisId="left"
                        stroke="#64748b"
                        tick={{ fill: '#94a3b8', fontSize: 11 }}
                        tickFormatter={(value) => `$${value}T`}
                        label={{ value: 'Trillions USD', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 11 }}
                      />
                      <YAxis
                        yAxisId="right"
                        orientation="right"
                        stroke="#ef4444"
                        tick={{ fill: '#ef4444', fontSize: 11 }}
                        tickFormatter={(value) => `${value}%`}
                        domain={[0, 50]}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#1e293b',
                          border: '1px solid #475569',
                          borderRadius: '12px',
                          color: '#f1f5f9',
                          padding: '12px 16px',
                          boxShadow: '0 10px 40px rgba(0,0,0,0.5)',
                        }}
                        labelFormatter={(label) => `📅 ${label}`}
                        formatter={(value: number, name: string) => {
                          const displayNames: Record<string, string> = {
                            equities: '📈 Equities',
                            realEstate: '🏠 Real Estate',
                            pensions: '💼 Pensions',
                            deposits: '💵 Deposits',
                            leverageRatio: '⚖️ Leverage',
                            mortgageLtv: '🏦 Mortgage LTV',
                          }
                          const isPercent = ['leverageRatio', 'mortgageLtv'].includes(name)
                          return [
                            isPercent ? `${value.toFixed(1)}%` : `$${value.toFixed(2)}T`,
                            displayNames[name] || name
                          ]
                        }}
                      />
                      
                      {/* Stacked Areas for Assets */}
                      <Area
                        yAxisId="left"
                        type="monotone"
                        dataKey="equities"
                        stackId="1"
                        stroke="#22c55e"
                        strokeWidth={2}
                        fill="url(#colorEquities)"
                        name="equities"
                      />
                      <Area
                        yAxisId="left"
                        type="monotone"
                        dataKey="realEstate"
                        stackId="1"
                        stroke="#3b82f6"
                        strokeWidth={2}
                        fill="url(#colorRealEstateD)"
                        name="realEstate"
                      />
                      <Area
                        yAxisId="left"
                        type="monotone"
                        dataKey="pensions"
                        stackId="1"
                        stroke="#a855f7"
                        strokeWidth={2}
                        fill="url(#colorPensions)"
                        name="pensions"
                      />
                      <Area
                        yAxisId="left"
                        type="monotone"
                        dataKey="deposits"
                        stackId="1"
                        stroke="#f59e0b"
                        strokeWidth={2}
                        fill="url(#colorDeposits)"
                        name="deposits"
                      />
                      
                      {/* Line for Leverage Ratio */}
                      <Line
                        yAxisId="right"
                        type="monotone"
                        dataKey="leverageRatio"
                        stroke="#ef4444"
                        strokeWidth={2}
                        dot={false}
                        name="leverageRatio"
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Right Panel - Current Balance Sheet KPIs */}
              <div className="w-72 2xl:w-80 flex-shrink-0 flex flex-col gap-2 overflow-y-auto custom-scrollbar">
                {analysis?.currentBalanceSheet && (
                  <>
                    {/* Assets & Net Worth */}
                    <div className="bg-slate-900/80 rounded-xl border border-slate-700/50 p-4">
                      <h4 className="text-base 2xl:text-lg font-semibold text-slate-300 mb-3 flex items-center gap-2">
                        Assets & Net Worth
                      </h4>
                      
                      {/* Net Worth Summary */}
                      <div className="bg-gradient-to-br from-emerald-900/40 to-green-950/40 rounded-lg border border-emerald-500/30 p-3 mb-4">
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-xs text-slate-400">Net Worth</span>
                          <span className="text-xl font-bold text-emerald-300 font-mono">${analysis.currentBalanceSheet.netWorth.toFixed(1)}T</span>
                        </div>
                        <div className="grid grid-cols-2 gap-2 text-xs">
                          <div>
                            <span className="text-slate-500">Assets</span>
                            <span className="text-slate-300 font-mono ml-1">${analysis.currentBalanceSheet.totalAssets.toFixed(1)}T</span>
                          </div>
                          <div>
                            <span className="text-slate-500">Liabilities</span>
                            <span className="text-red-400 font-mono ml-1">${analysis.currentBalanceSheet.totalLiabilities.toFixed(1)}T</span>
                          </div>
                        </div>
                      </div>

                      {/* Asset Allocation with Absolute Values */}
                      <div className="space-y-3">
                        <div>
                          <div className="flex items-center justify-between mb-1">
                            <div className="flex items-center gap-2">
                              <div className="w-3 h-3 bg-emerald-500 rounded-full"></div>
                              <span className="text-xs text-slate-400">Equities</span>
                            </div>
                            <div className="flex items-center gap-3">
                              <span className="text-xs font-mono text-emerald-400">${analysis.currentBalanceSheet.equities.toFixed(1)}T</span>
                              <span className="text-xs font-mono text-emerald-400">{analysis.currentBalanceSheet.equityAllocationPct.toFixed(1)}%</span>
                            </div>
                          </div>
                          <div className="w-full bg-slate-800 rounded-full h-1.5">
                            <div className="bg-emerald-500 h-1.5 rounded-full" style={{width: `${Math.min(analysis.currentBalanceSheet.equityAllocationPct, 100)}%`}}></div>
                          </div>
                        </div>

                        <div>
                          <div className="flex items-center justify-between mb-1">
                            <div className="flex items-center gap-2">
                              <div className="w-3 h-3 bg-blue-500 rounded-full"></div>
                              <span className="text-xs text-slate-400">Real Estate</span>
                            </div>
                            <div className="flex items-center gap-3">
                              <span className="text-xs font-mono text-blue-400">${analysis.currentBalanceSheet.realEstate.toFixed(1)}T</span>
                              <span className="text-xs font-mono text-blue-400">{analysis.currentBalanceSheet.realEstateAllocationPct.toFixed(1)}%</span>
                            </div>
                          </div>
                          <div className="w-full bg-slate-800 rounded-full h-1.5">
                            <div className="bg-blue-500 h-1.5 rounded-full" style={{width: `${Math.min(analysis.currentBalanceSheet.realEstateAllocationPct, 100)}%`}}></div>
                          </div>
                        </div>

                        <div>
                          <div className="flex items-center justify-between mb-1">
                            <div className="flex items-center gap-2">
                              <div className="w-3 h-3 bg-purple-500 rounded-full"></div>
                              <span className="text-xs text-slate-400">Pensions</span>
                            </div>
                            <div className="flex items-center gap-3">
                              <span className="text-xs font-mono text-purple-400">${analysis.currentBalanceSheet.pensions.toFixed(1)}T</span>
                              <span className="text-xs font-mono text-purple-400">{analysis.currentBalanceSheet.pensionAllocationPct.toFixed(1)}%</span>
                            </div>
                          </div>
                          <div className="w-full bg-slate-800 rounded-full h-1.5">
                            <div className="bg-purple-500 h-1.5 rounded-full" style={{width: `${Math.min(analysis.currentBalanceSheet.pensionAllocationPct, 100)}%`}}></div>
                          </div>
                        </div>

                        <div>
                          <div className="flex items-center justify-between mb-1">
                            <div className="flex items-center gap-2">
                              <div className="w-3 h-3 bg-amber-500 rounded-full"></div>
                              <span className="text-xs text-slate-400">Deposits</span>
                            </div>
                            <div className="flex items-center gap-3">
                              <span className="text-xs font-mono text-amber-400">${analysis.currentBalanceSheet.deposits.toFixed(1)}T</span>
                              <span className="text-xs font-mono text-amber-400">{analysis.currentBalanceSheet.depositAllocationPct.toFixed(1)}%</span>
                            </div>
                          </div>
                          <div className="w-full bg-slate-800 rounded-full h-1.5">
                            <div className="bg-amber-500 h-1.5 rounded-full" style={{width: `${Math.min(analysis.currentBalanceSheet.depositAllocationPct, 100)}%`}}></div>
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Risk & Debt Metrics */}
                    <div className="bg-slate-900/80 rounded-xl border border-slate-700/50 p-4">
                      <h4 className="text-base 2xl:text-lg font-semibold text-slate-300 mb-3 flex items-center gap-2">
                        Risk & Debt Metrics
                      </h4>
                      <div className="space-y-3">
                        <div>
                          <div className="flex justify-between items-center mb-1">
                            <span className="text-xs text-slate-400">Debt/Net Worth</span>
                            <span className={`text-xs font-mono font-bold ${
                              analysis.currentBalanceSheet.leverageRatio < 15 ? 'text-emerald-400' :
                              analysis.currentBalanceSheet.leverageRatio < 20 ? 'text-amber-400' : 'text-red-400'
                            }`}>{analysis.currentBalanceSheet.leverageRatio.toFixed(1)}%</span>
                          </div>
                          <div className="w-full bg-slate-800 rounded-full h-2">
                            <div className={`h-2 rounded-full ${
                              analysis.currentBalanceSheet.leverageRatio < 15 ? 'bg-emerald-500' :
                              analysis.currentBalanceSheet.leverageRatio < 20 ? 'bg-amber-500' : 'bg-red-500'
                            }`} style={{width: `${Math.min(analysis.currentBalanceSheet.leverageRatio * 2, 100)}%`}}></div>
                          </div>
                        </div>

                        <div>
                          <div className="flex justify-between items-center mb-1">
                            <span className="text-xs text-slate-400">Mortgage LTV</span>
                            <span className={`text-xs font-mono font-bold ${
                              analysis.currentBalanceSheet.mortgageLtv < 30 ? 'text-emerald-400' :
                              analysis.currentBalanceSheet.mortgageLtv < 40 ? 'text-amber-400' : 'text-red-400'
                            }`}>{analysis.currentBalanceSheet.mortgageLtv.toFixed(1)}%</span>
                          </div>
                          <div className="w-full bg-slate-800 rounded-full h-2">
                            <div className={`h-2 rounded-full ${
                              analysis.currentBalanceSheet.mortgageLtv < 30 ? 'bg-emerald-500' :
                              analysis.currentBalanceSheet.mortgageLtv < 40 ? 'bg-amber-500' : 'bg-red-500'
                            }`} style={{width: `${Math.min(analysis.currentBalanceSheet.mortgageLtv, 100)}%`}}></div>
                          </div>
                        </div>

                        <div>
                          <div className="flex justify-between items-center mb-1">
                            <span className="text-xs text-slate-400">Credit/Deposits</span>
                            <span className={`text-xs font-mono font-bold ${
                              analysis.currentBalanceSheet.creditToDeposits < 20 ? 'text-emerald-400' :
                              analysis.currentBalanceSheet.creditToDeposits < 30 ? 'text-amber-400' : 'text-red-400'
                            }`}>{analysis.currentBalanceSheet.creditToDeposits.toFixed(1)}%</span>
                          </div>
                          <div className="w-full bg-slate-800 rounded-full h-2">
                            <div className={`h-2 rounded-full ${
                              analysis.currentBalanceSheet.creditToDeposits < 20 ? 'bg-emerald-500' :
                              analysis.currentBalanceSheet.creditToDeposits < 30 ? 'bg-amber-500' : 'bg-red-500'
                            }`} style={{width: `${Math.min(analysis.currentBalanceSheet.creditToDeposits, 100)}%`}}></div>
                          </div>
                        </div>

                        {/* Debt Absolute Values */}
                        <div className="pt-3 border-t border-slate-700/50">
                          <div className="grid grid-cols-2 gap-2 text-xs">
                            <div className="bg-slate-800/50 rounded p-2">
                              <div className="text-slate-500">Mortgages</div>
                              <div className="text-red-400 font-mono font-bold">${analysis.currentBalanceSheet.mortgages.toFixed(1)}T</div>
                            </div>
                            <div className="bg-slate-800/50 rounded p-2">
                              <div className="text-slate-500">Consumer Debt</div>
                              <div className="text-red-400 font-mono font-bold">${analysis.currentBalanceSheet.consumerCredit.toFixed(1)}T</div>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Data Source */}
                    <div className="text-[10px] text-slate-600 text-center mt-1">
                      Source: Federal Reserve Z.1 B.103 • Quarterly
                    </div>
                  </>
                )}
                {!analysis?.currentBalanceSheet && (
                  <div className="bg-slate-900/80 rounded-xl border border-slate-700/50 p-6 text-center">
                    <p className="text-slate-400 text-sm">No balance sheet data available</p>
                    <p className="text-slate-600 text-xs mt-2">Data available via unified data ingestion</p>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Data Freshness - Inline compact */}
        {analysis?.dataFreshness && (
          <div className="text-center text-slate-600 text-[10px] font-mono flex-shrink-0 py-1">
            Data: {new Date(analysis.asOf).toLocaleString()} • W:{analysis.dataPoints.wealth || 0} E:{analysis.dataPoints.erp || 0} D:{analysis.dataPoints.divergence || 0} B:{analysis.dataPoints.balanceSheet || 0}
          </div>
        )}

        {/* Market Regimes Educational Modal */}
        {showRegimeEducation && (
          <div 
            className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4"
            onClick={() => setShowRegimeEducation(false)}
          >
            <div 
              className="bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 rounded-2xl border border-slate-600/50 shadow-2xl max-w-4xl max-h-[90vh] overflow-hidden"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Header */}
              <div className="bg-gradient-to-r from-amber-900/40 to-orange-900/40 border-b border-amber-500/30 px-6 py-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-xl font-bold text-amber-400 flex items-center gap-2">
                      Market Regime Classification
                    </h2>
                    <p className="text-sm text-slate-400 mt-1">
                      Understanding liquidity conditions through Fed policy, inflation, and market behavior
                    </p>
                  </div>
                  <button 
                    onClick={() => setShowRegimeEducation(false)}
                    className="text-slate-400 hover:text-white transition-colors p-2 hover:bg-slate-700/50 rounded-lg"
                  >
                    <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                    </svg>
                  </button>
                </div>
              </div>

              {/* Content */}
              <div className="p-6 overflow-y-auto max-h-[calc(90vh-100px)] custom-scrollbar">
                {/* Methodology Overview */}
                <div className="mb-6 p-4 bg-slate-800/50 rounded-xl border border-slate-700/50">
                  <h3 className="text-base 2xl:text-lg font-semibold text-cyan-400 mb-2 flex items-center gap-2">
                    Classification Methodology
                  </h3>
                  <p className="text-xs text-slate-300 leading-relaxed">
                    Regimes are classified using <span className="text-amber-400 font-semibold">level-based indicators</span>, not daily returns. 
                    This approach focuses on the Fed's <span className="text-emerald-400">current policy stance</span> (Fed Funds Rate), 
                    <span className="text-red-400"> inflation levels</span> (CPI YoY), 
                    <span className="text-blue-400"> yield curve shape</span> (spreads), 
                    and <span className="text-orange-400"> bond market volatility</span> (MOVE Index).
                  </p>
                  <div className="mt-3 grid grid-cols-4 gap-2 text-[10px]">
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
                  </div>
                </div>

                {/* Regime Grid */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* LIQUIDITY CRISIS */}
                  <div className="bg-gradient-to-br from-red-900/30 to-red-950/30 rounded-xl border border-red-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">🔥</span>
                      <h4 className="text-lg font-bold text-red-400">LIQUIDITY CRISIS</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-red-300 font-semibold">Trigger:</span> MOVE Index &gt; 140
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Extreme bond market volatility indicating systemic stress. Treasury market dysfunction, 
                      forced deleveraging, or flight-to-safety panic. Historically rare but critical. 
                      <span className="text-red-300"> Examples: Mar 2020 COVID crash (MOVE 164), Mar 2023 SVB crisis (MOVE 182.6).</span>
                    </p>
                    <div className="mt-2 text-[10px] text-red-400/80">⚠️ Priority 1 - Overrides all other regimes</div>
                  </div>

                  {/* STAGFLATION */}
                  <div className="bg-gradient-to-br from-red-900/20 to-orange-950/20 rounded-xl border border-red-400/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">💀</span>
                      <h4 className="text-lg font-bold text-red-400">STAGFLATION</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-red-300 font-semibold">Trigger:</span> MOVE ≥ 100 + Fed Funds &gt; 4% + Positive correlation
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      The worst-case scenario: high rates, elevated volatility, and bonds failing to hedge equities. 
                      Both stocks and bonds sell off together.
                      <span className="text-red-300"> Historical analog: 1970s stagflation, 2022 bond bear market.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-red-400/80">💀 Bonds don't protect portfolios</div>
                  </div>

                  {/* INFLATION STRESS */}
                  <div className="bg-gradient-to-br from-orange-900/30 to-amber-950/30 rounded-xl border border-orange-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">🔥</span>
                      <h4 className="text-lg font-bold text-orange-400">INFLATION STRESS</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-orange-300 font-semibold">Trigger:</span> Fed Funds &gt; 4% + CPI &gt; 3% + Positive correlation
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Inflation elevated above target with Fed at restrictive levels. Bonds are risky as 
                      they lose value with rising rates. Duration risk is high.
                      <span className="text-orange-300"> 2022 was dominated by this regime as CPI hit 9%.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-orange-400/80">📉 Duration is the enemy</div>
                  </div>

                  {/* HAWKISH */}
                  <div className="bg-gradient-to-br from-amber-900/30 to-yellow-950/30 rounded-xl border border-amber-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">🦅</span>
                      <h4 className="text-lg font-bold text-amber-400">HAWKISH</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-amber-300 font-semibold">Trigger:</span> Fed Funds &gt; 3.5% + CPI &gt; 3%
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Fed in active tightening mode fighting inflation. Rates are restrictive and inflation 
                      remains above target. Expect continued pressure on duration assets.
                      <span className="text-amber-300"> Characterized most of 2022-2023 as Fed hiked to 5.5%.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-amber-400/80">🦅 Fed fighting inflation - stay short duration</div>
                  </div>

                  {/* TIGHTENING PLATEAU */}
                  <div className="bg-gradient-to-br from-amber-900/20 to-slate-900/30 rounded-xl border border-amber-400/20 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">⏸️</span>
                      <h4 className="text-lg font-bold text-amber-300">TIGHTENING PLATEAU</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-amber-200 font-semibold">Trigger:</span> Fed Funds &gt; 4% + CPI 2-3.5% (moderating)
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Fed holding rates at restrictive levels while inflation moderates toward target. 
                      The "pause" phase before potential pivot. Market uncertainty about next move.
                      <span className="text-amber-200"> Late 2023 - early 2024 exemplified this regime.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-amber-300/80">⏳ Waiting game - watch for pivot signals</div>
                  </div>

                  {/* RATE NORMALIZATION */}
                  <div className="bg-gradient-to-br from-sky-900/30 to-blue-950/30 rounded-xl border border-sky-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">📉</span>
                      <h4 className="text-lg font-bold text-sky-400">RATE NORMALIZATION</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-sky-300 font-semibold">Trigger:</span> Fed Funds 2.5-4.5% + CPI &lt; 3.5% + Inverted curve
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      The "soft landing" scenario. Fed cutting rates from restrictive levels while inflation 
                      moderates. Bond-friendly as duration benefits from falling rates.
                      <span className="text-sky-300"> 2024 rate cuts exemplify this transition.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-sky-400/80">✨ Sweet spot for duration - bonds rally</div>
                  </div>

                  {/* DOVISH */}
                  <div className="bg-gradient-to-br from-emerald-900/30 to-green-950/30 rounded-xl border border-emerald-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">🕊️</span>
                      <h4 className="text-lg font-bold text-emerald-400">DOVISH</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-emerald-300 font-semibold">Trigger:</span> Fed Funds &lt; 2.5% + CPI &lt; 3%
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Accommodative monetary policy with controlled inflation. Growth-supportive environment. 
                      Low rates encourage risk-taking across asset classes.
                      <span className="text-emerald-300"> 2020-2021 ZIRP era was peak dovish.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-emerald-400/80">🚀 Risk-on environment - growth assets thrive</div>
                  </div>

                  {/* FLIGHT TO QUALITY */}
                  <div className="bg-gradient-to-br from-emerald-900/20 to-teal-950/20 rounded-xl border border-emerald-400/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">↗</span>
                      <h4 className="text-lg font-bold text-emerald-400">FLIGHT TO QUALITY</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-emerald-300 font-semibold">Trigger:</span> Correlation &lt; -0.2 + MOVE ≥ 80
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Classic risk-off behavior: stocks fall while bonds rally as investors seek safety. 
                      Treasuries fulfill their hedge function. Negative stock-bond correlation.
                      <span className="text-emerald-300"> The traditional "60/40 works" environment.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-emerald-400/80">🛡️ Bonds protect - traditional hedge working</div>
                  </div>

                  {/* GOLDILOCKS */}
                  <div className="bg-gradient-to-br from-cyan-900/30 to-sky-950/30 rounded-xl border border-cyan-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">✨</span>
                      <h4 className="text-lg font-bold text-cyan-400">GOLDILOCKS</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-cyan-300 font-semibold">Trigger:</span> MOVE &lt; 80 + CPI 1-2.5% + Fed Funds &lt; 3%
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      "Not too hot, not too cold" - the ideal macro environment. Low volatility, 
                      inflation at target, accommodative policy. Rare and valuable regime.
                      <span className="text-cyan-300"> Mid-2010s pre-COVID exemplified this state.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-cyan-400/80">🌟 Perfect conditions - all assets can work</div>
                  </div>

                  {/* RISK-ON */}
                  <div className="bg-gradient-to-br from-green-900/30 to-emerald-950/30 rounded-xl border border-green-500/30 p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-2xl">📈</span>
                      <h4 className="text-lg font-bold text-green-400">RISK-ON</h4>
                    </div>
                    <div className="text-xs text-slate-300 mb-3">
                      <span className="text-green-300 font-semibold">Trigger:</span> MOVE &lt; 90 + CPI &lt; 3%
                    </div>
                    <p className="text-xs text-slate-400 leading-relaxed">
                      Normal risk appetite conditions. Moderate volatility, no major stress signals. 
                      Markets functioning normally with typical risk-on behavior.
                      <span className="text-green-300"> Default state during calm periods.</span>
                    </p>
                    <div className="mt-2 text-[10px] text-green-400/80">📊 Normal markets - standard correlations</div>
                  </div>
                </div>

                {/* Priority Order */}
                <div className="mt-6 p-4 bg-slate-800/50 rounded-xl border border-slate-700/50">
                  <h3 className="text-base 2xl:text-lg font-semibold text-violet-400 mb-3 flex items-center gap-2">
                    Classification Priority Order
                  </h3>
                  <div className="flex flex-wrap gap-2 text-[10px]">
                    <span className="px-2 py-1 bg-red-900/40 text-red-400 rounded border border-red-500/30">1. LIQUIDITY CRISIS</span>
                    <span className="px-2 py-1 bg-red-900/30 text-red-400 rounded border border-red-400/30">2. STAGFLATION</span>
                    <span className="px-2 py-1 bg-orange-900/30 text-orange-400 rounded border border-orange-500/30">3. INFLATION STRESS</span>
                    <span className="px-2 py-1 bg-amber-900/30 text-amber-400 rounded border border-amber-500/30">4. HAWKISH</span>
                    <span className="px-2 py-1 bg-sky-900/30 text-sky-400 rounded border border-sky-500/30">5. RATE NORMALIZATION</span>
                    <span className="px-2 py-1 bg-emerald-900/30 text-emerald-400 rounded border border-emerald-500/30">6. DOVISH</span>
                    <span className="px-2 py-1 bg-emerald-900/20 text-emerald-400 rounded border border-emerald-400/30">7. FLIGHT TO QUALITY</span>
                    <span className="px-2 py-1 bg-amber-900/20 text-amber-300 rounded border border-amber-400/30">8. TIGHTENING PLATEAU</span>
                    <span className="px-2 py-1 bg-cyan-900/30 text-cyan-400 rounded border border-cyan-500/30">9. GOLDILOCKS</span>
                    <span className="px-2 py-1 bg-green-900/30 text-green-400 rounded border border-green-500/30">10. RISK-ON</span>
                    <span className="px-2 py-1 bg-slate-700/50 text-slate-400 rounded border border-slate-500/30">11. TRANSITIONAL</span>
                  </div>
                  <p className="mt-3 text-[10px] text-slate-500">
                    Higher priority regimes override lower ones. A LIQUIDITY CRISIS (MOVE &gt; 140) always takes precedence regardless of other conditions.
                  </p>
                </div>

                {/* Footer */}
                <div className="mt-4 text-center">
                  <button 
                    onClick={() => setShowRegimeEducation(false)}
                    className="px-6 py-2 bg-amber-600 hover:bg-amber-500 text-white rounded-lg font-semibold text-sm transition-colors"
                  >
                    Got it!
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

