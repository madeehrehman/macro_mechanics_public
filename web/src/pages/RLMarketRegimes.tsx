import { useState, useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import {
  Line,
  ScatterChart,
  Scatter,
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

// RL Agent 8 Regime Colors
const REGIME_COLORS: Record<string, string> = {
  'CRISIS': '#DC2626',         // Red
  'STAGFLATION': '#EA580C',    // Orange-red
  'INFLATION_SHOCK': '#F59E0B', // Amber
  'TIGHTENING': '#EAB308',     // Yellow
  'EASING': '#22C55E',         // Green
  'RISK_OFF': '#6366F1',       // Indigo
  'RISK_ON': '#06B6D4',        // Cyan
  'GOLDILOCKS': '#10B981',     // Emerald
}

// Map backend regime names to display info
const REGIME_DISPLAY: Record<string, { name: string; emoji: string; description: string }> = {
  'CRISIS': { name: 'CRISIS', emoji: '🔥', description: 'Severe market stress, risk-off, deleveraging' },
  'STAGFLATION': { name: 'STAGFLATION', emoji: '💀', description: 'High inflation + slowing growth, policy dilemma' },
  'INFLATION_SHOCK': { name: 'INFLATION SHOCK', emoji: '📈', description: 'Sudden inflation spike, rates catching up' },
  'TIGHTENING': { name: 'TIGHTENING', emoji: '🦅', description: 'Active Fed hiking, rising rates, cautious risk' },
  'EASING': { name: 'EASING', emoji: '🕊️', description: 'Fed cutting rates, supportive policy' },
  'RISK_OFF': { name: 'RISK OFF', emoji: '⚠️', description: 'Elevated uncertainty, flight to safety' },
  'RISK_ON': { name: 'RISK ON', emoji: '🚀', description: 'Rising confidence, equity rally, credit tightens' },
  'GOLDILOCKS': { name: 'GOLDILOCKS', emoji: '✨', description: 'Optimal conditions: moderate growth + low inflation' },
}

// All 8 regimes from Macro RL Agent (in risk order)
const ALL_REGIME_KEYS = [
  'CRISIS',
  'STAGFLATION',
  'INFLATION_SHOCK',
  'TIGHTENING',
  'RISK_OFF',
  'EASING',
  'RISK_ON',
  'GOLDILOCKS',
]

export default function RLMarketRegimes() {
  const [viewMode, setViewMode] = useState<'timeline' | 'scatter'>('timeline')
  const [zoomRange, setZoomRange] = useState<[number, number] | null>(null)
  const [selectedRegimes, setSelectedRegimes] = useState<Set<string>>(new Set())

  // Fetch current regime from RL Agent (CACHED - fast)
  const { data: rlAgentRegime, isLoading: isLoadingRegime, error: regimeError } = useQuery({
    queryKey: ['rl-regime-current'],
    queryFn: async () => {
      const response = await axios.get<CurrentRegimeResponse>('/api/rl-regime/current')
      return response.data
    },
    staleTime: 5 * 60 * 1000,
    refetchInterval: false,
  })

  // Fetch regime history from RL Agent
  const { data: regimeHistory, isLoading: isLoadingHistory, error: historyError } = useQuery({
    queryKey: ['rl-regime-history'],
    queryFn: async () => {
      const response = await axios.get<RegimeHistoryResponse>('/api/rl-regime/history')
      return response.data
    },
    staleTime: 10 * 60 * 1000,
    refetchInterval: false,
  })

  // Fetch chart data (MOVE/TLT/SPY/VIX)
  const { data: chartDataApi, isLoading: isLoadingChart, error: chartError } = useQuery({
    queryKey: ['rl-regime-chart-data'],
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
      }>('/api/rl-regime/chart-data')
      return response.data
    },
    staleTime: 10 * 60 * 1000,
    refetchInterval: false,
  })

  // Full dataset from chart-data endpoint
  const chartDataFull = useMemo(() => {
    if (!chartDataApi?.data?.length) return []
    const data = chartDataApi.data
    const totalPoints = data.length
    
    return data.map((point, index) => {
      const prevPoint = index > 0 ? data[index - 1] : null
      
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
        moveIndex: point.move,
        vix: point.vix,
        spyClose: point.spy,
        tltPrice: point.tlt,
        spy: point.spy,
        tlt: point.tlt,
        tltReturn,
        spyReturn,
        recency: totalPoints > 1 ? index / (totalPoints - 1) : 1,
        isRecent: index >= totalPoints - 5,
        isToday: index === totalPoints - 1,
      }
    })
  }, [chartDataApi?.data])

  // Calculate regime counts
  const regimeCounts = useMemo(() => {
    if (regimeHistory?.regime_counts && Object.keys(regimeHistory.regime_counts).length > 0) {
      return regimeHistory.regime_counts
    }
    const counts: Record<string, number> = {}
    chartDataFull.forEach(point => {
      if (point.regime) {
        counts[point.regime] = (counts[point.regime] || 0) + 1
      }
    })
    return counts
  }, [chartDataFull, regimeHistory?.regime_counts])

  const totalDataPoints = chartDataFull.length

  // Filtered data based on zoom and regime selection
  const chartData = useMemo(() => {
    if (!chartDataFull.length) return []
    
    let filtered = chartDataFull
    
    if (zoomRange) {
      const [startIdx, endIdx] = zoomRange
      filtered = filtered.slice(Math.max(0, startIdx), Math.min(chartDataFull.length, endIdx + 1))
    }
    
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

  const clearRegimeFilter = () => setSelectedRegimes(new Set())

  // Loading state
  if (isLoadingRegime || isLoadingHistory || isLoadingChart) {
    return (
      <div className="h-full bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <div className="w-8 h-8 border-2 border-violet-500 border-t-transparent rounded-full animate-spin mx-auto mb-2" />
          <p className="text-slate-400 text-sm">Loading RL Market Regimes...</p>
          <p className="text-slate-500 text-xs mt-1">🤖 Experimental ML System</p>
        </div>
      </div>
    )
  }

  if (regimeError || historyError || chartError) {
    return (
      <div className="h-full bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-400 font-mono mb-4">Failed to load RL regime data</p>
          <p className="text-slate-500 text-sm">Please check API server is running</p>
        </div>
      </div>
    )
  }

  const currentRegime = rlAgentRegime?.regime || chartDataFull[chartDataFull.length - 1]?.regime || 'RISK_ON'
  const currentRegimeConfidence = rlAgentRegime?.confidence || 50
  const latestData = chartDataFull[chartDataFull.length - 1]

  return (
    <div className="h-full bg-slate-950 text-slate-100 flex flex-col overflow-hidden">
      <div className="flex-1 flex overflow-hidden">
        <main className="flex-1 p-4 overflow-hidden">
          <div className="h-full max-w-[2400px] mx-auto flex flex-col">
            {/* Header */}
            <div className="flex gap-4 flex-shrink-0 mb-3">
              <div className="flex-1 flex items-center justify-between">
                <div>
                  <h1 className="text-xl 2xl:text-2xl font-bold text-violet-400">
                    🤖 RL Market Regimes
                    <span className="ml-2 text-xs font-normal text-amber-400 bg-amber-400/20 px-2 py-0.5 rounded">EXPERIMENTAL</span>
                  </h1>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Decision Transformer · 8 Regimes · ML-based classification
                  </p>
                </div>
          
                {/* Current Regime & Metrics Cards */}
                {rlAgentRegime && (
                  <div className="flex items-center gap-2">
                    {/* Current Regime Card */}
                    <div 
                      className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50 min-w-[200px]"
                      style={{
                        borderColor: `${REGIME_COLORS[currentRegime] || '#6b7280'}50`,
                        boxShadow: `0 0 10px ${REGIME_COLORS[currentRegime] || '#6b7280'}20`,
                      }}
                    >
                      <div className="flex items-center gap-2 justify-between">
                        <div className="text-[10px] uppercase tracking-wide text-slate-400">
                          🤖 RL Agent Prediction
                        </div>
                        <div 
                          className="text-[10px] font-medium px-1.5 py-0.5 rounded"
                          style={{ 
                            backgroundColor: `${REGIME_COLORS[currentRegime] || '#6b7280'}20`,
                            color: REGIME_COLORS[currentRegime] || '#6b7280'
                          }}
                        >
                          {currentRegimeConfidence.toFixed(0)}% conf
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="text-[18px]">{REGIME_DISPLAY[currentRegime]?.emoji || '•'}</span>
                        <span 
                          className="text-[18px] font-bold"
                          style={{ color: REGIME_COLORS[currentRegime] || '#6b7280' }}
                        >
                          {REGIME_DISPLAY[currentRegime]?.name || currentRegime}
                        </span>
                      </div>
                    </div>

                    {/* VIX Card */}
                    {latestData?.vix != null && (
                      <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50">
                        <div className="text-[10px] uppercase tracking-wide text-slate-400">VIX</div>
                        <div className={`text-[18px] font-mono font-bold text-right ${
                          latestData.vix >= 40 ? 'text-red-400' :
                          latestData.vix >= 30 ? 'text-orange-400' :
                          latestData.vix >= 20 ? 'text-amber-400' : 'text-emerald-400'
                        }`}>
                          {latestData.vix.toFixed(2)}
                        </div>
                      </div>
                    )}

                    {/* MOVE Card */}
                    {latestData?.moveIndex != null && (
                      <div className="px-3 py-2 rounded-lg border bg-slate-800/60 border-slate-700/50">
                        <div className="text-[10px] uppercase tracking-wide text-slate-400">MOVE</div>
                        <div className={`text-[18px] font-mono font-bold text-right ${
                          latestData.moveIndex >= 140 ? 'text-red-400' :
                          latestData.moveIndex >= 100 ? 'text-orange-400' :
                          latestData.moveIndex >= 70 ? 'text-amber-400' : 'text-emerald-400'
                        }`}>
                          {latestData.moveIndex.toFixed(1)}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* View Mode Toggle */}
              <div className="w-80 flex-shrink-0 flex items-center justify-start gap-2">
                <div className="flex rounded-lg overflow-hidden border border-slate-700">
                  <button
                    onClick={() => setViewMode('timeline')}
                    className={`px-3 py-1.5 text-xs font-medium transition-colors ${
                      viewMode === 'timeline'
                        ? 'bg-violet-600 text-white'
                        : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                    }`}
                  >
                    📈 Timeline
                  </button>
                  <button
                    onClick={() => setViewMode('scatter')}
                    className={`px-3 py-1.5 text-xs font-medium transition-colors ${
                      viewMode === 'scatter'
                        ? 'bg-violet-600 text-white'
                        : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                    }`}
                  >
                    🔵 Scatter
                  </button>
                </div>
                {zoomRange && (
                  <button
                    onClick={() => setZoomRange(null)}
                    className="px-3 py-1.5 text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700"
                  >
                    🔍 Reset Zoom
                  </button>
                )}
              </div>
            </div>

            {/* Main Content */}
            <div className="flex-1 flex gap-4 min-h-0 overflow-hidden">
              {/* Chart Area */}
              <div className="flex-1 bg-slate-900/50 rounded-xl border border-slate-800 p-4 flex flex-col overflow-hidden">
                {viewMode === 'timeline' ? (
                  <div className="flex-1 flex flex-col gap-1 overflow-hidden">
                    {/* MOVE Index Chart */}
                    <div className="h-[32%] min-h-[120px]">
                      <div className="flex items-center gap-2 mb-0.5">
                        <span className="text-sm font-semibold text-amber-400">MOVE Index (Bond Volatility)</span>
                        <span className="text-sm font-semibold text-purple-400">— VIX</span>
                      </div>
                      <ResponsiveContainer width="100%" height="90%">
                        <ComposedChart data={chartDataFull} syncId="rlTimeline">
                          <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                          <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 10 }} hide />
                          <YAxis yAxisId="left" stroke="#f59e0b" tick={{ fill: '#f59e0b', fontSize: 10 }} domain={[50, 200]} width={35} />
                          <YAxis yAxisId="right" orientation="right" stroke="#8b5cf6" tick={{ fill: '#8b5cf6', fontSize: 10 }} domain={['auto', 'auto']} width={35} />
                          <Tooltip 
                            contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569' }}
                            labelStyle={{ color: '#94a3b8' }}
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
                        <span className="text-sm font-semibold text-emerald-400">SPY (S&P 500)</span>
                        <span className="text-sm font-semibold text-blue-400">— TLT (Long Bonds)</span>
                      </div>
                      <ResponsiveContainer width="100%" height="90%">
                        <ComposedChart data={chartDataFull} syncId="rlTimeline">
                          <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                          <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 10 }} hide />
                          <YAxis yAxisId="left" stroke="#22c55e" tick={{ fill: '#22c55e', fontSize: 10 }} domain={['auto', 'auto']} width={45} tickFormatter={(v) => `$${v}`} />
                          <YAxis yAxisId="right" orientation="right" stroke="#3b82f6" tick={{ fill: '#3b82f6', fontSize: 10 }} domain={['auto', 'auto']} width={45} tickFormatter={(v) => `$${v}`} />
                          <Line yAxisId="left" type="monotone" dataKey="spyClose" stroke="#22c55e" strokeWidth={2} dot={false} />
                          {chartDataFull.some(d => d.tltPrice != null) && (
                            <Line yAxisId="right" type="monotone" dataKey="tltPrice" stroke="#3b82f6" strokeWidth={2} dot={false} />
                          )}
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>

                    {/* Returns Chart */}
                    <div className="h-[36%] min-h-[140px]">
                      <div className="flex items-center gap-2 mb-0.5">
                        <span className="text-sm font-semibold text-blue-400">TLT Returns (%)</span>
                        <span className="text-sm font-semibold text-emerald-400">— SPY Returns (%)</span>
                      </div>
                      <ResponsiveContainer width="100%" height="85%">
                        <ComposedChart data={chartDataFull} syncId="rlTimeline">
                          <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                          <XAxis dataKey="date" stroke="#64748b" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => v.substring(5)} />
                          <YAxis stroke="#3b82f6" tick={{ fill: '#3b82f6', fontSize: 10 }} domain={[-6, 6]} tickFormatter={(v) => `${v}%`} width={35} />
                          <ReferenceLine y={0} stroke="#475569" strokeWidth={1} />
                          <Line type="monotone" dataKey="tltReturn" stroke="#3b82f6" strokeWidth={1.5} dot={false} />
                          <Line type="monotone" dataKey="spyReturn" stroke="#22c55e" strokeWidth={1.5} dot={false} opacity={0.7} />
                          <Brush 
                            dataKey="date" 
                            height={20} 
                            stroke="#475569" 
                            fill="#1e293b"
                            startIndex={zoomRange ? Math.max(0, zoomRange[0]) : 0}
                            endIndex={zoomRange ? Math.min(chartDataFull.length - 1, zoomRange[1]) : (chartDataFull.length > 0 ? chartDataFull.length - 1 : 0)}
                            onChange={(e: any) => {
                              if (!chartDataFull || chartDataFull.length === 0) return
                              if (e && typeof e === 'object') {
                                const startIdx = e.startIndex !== undefined ? Math.max(0, Math.floor(e.startIndex)) : undefined
                                const endIdx = e.endIndex !== undefined ? Math.min(chartDataFull.length - 1, Math.floor(e.endIndex)) : undefined
                                if (startIdx !== undefined && endIdx !== undefined && startIdx <= endIdx && startIdx >= 0 && endIdx < chartDataFull.length) {
                                  setZoomRange([startIdx, endIdx])
                                } else {
                                  setZoomRange(null)
                                }
                              } else {
                                setZoomRange(null)
                              }
                            }} 
                          />
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                ) : (
                  /* Scatter View */
                  <div className="flex-1 flex flex-col">
                    <div className="flex items-center justify-between gap-2 mb-2 flex-shrink-0">
                      <div className="flex items-center gap-2">
                        <span className="text-slate-300 text-sm font-semibold">SPY vs TLT Daily Returns</span>
                        <span className="text-slate-500 text-xs">Color = RL Regime</span>
                      </div>
                      {selectedRegimes.size > 0 && (
                        <button
                          onClick={clearRegimeFilter}
                          className="text-[10px] text-violet-400 hover:text-violet-300 px-2 py-0.5 rounded border border-violet-500/30"
                        >
                          Clear Filter ({selectedRegimes.size})
                        </button>
                      )}
                    </div>
                    
                    {/* Regime Filter */}
                    <div className="flex flex-wrap gap-1 mb-2 flex-shrink-0">
                      {ALL_REGIME_KEYS.map(regimeKey => {
                        const display = REGIME_DISPLAY[regimeKey] || { name: regimeKey, emoji: '•' }
                        const count = regimeCounts[regimeKey] || 0
                        const isSelected = selectedRegimes.size === 0 || selectedRegimes.has(regimeKey)
                        const hasData = count > 0
                        
                        return (
                          <button
                            key={regimeKey}
                            onClick={() => hasData && toggleRegime(regimeKey)}
                            disabled={!hasData}
                            className={`px-2 py-0.5 rounded text-[11px] font-medium transition-all flex items-center gap-1 ${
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
                            <span>{display.emoji}</span>
                            <span>{display.name}</span>
                            <span className="text-slate-500">({count})</span>
                          </button>
                        )
                      })}
                    </div>
                    
                    {/* Scatter Chart */}
                    <ResponsiveContainer width="100%" height="100%" className="flex-1 min-h-0">
                      <ScatterChart margin={{ top: 20, right: 20, bottom: 20, left: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                        <XAxis 
                          type="number" 
                          dataKey="spyReturn" 
                          domain={[-6, 12]} 
                          stroke="#22c55e"
                          tick={{ fill: '#22c55e', fontSize: 10 }}
                          tickFormatter={(v) => `${Math.round(v)}%`}
                          label={{ value: 'SPY Return (%)', position: 'bottom', fill: '#22c55e', fontSize: 11 }}
                        />
                        <YAxis 
                          type="number" 
                          dataKey="tltReturn" 
                          domain={[-5, 5]} 
                          stroke="#3b82f6"
                          tick={{ fill: '#3b82f6', fontSize: 10 }}
                          tickFormatter={(v) => `${Math.round(v)}%`}
                          label={{ value: 'TLT Return (%)', angle: -90, position: 'insideLeft', fill: '#3b82f6', fontSize: 11 }}
                        />
                        <Tooltip
                          contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569' }}
                          labelStyle={{ color: '#94a3b8' }}
                          formatter={(value: number, name: string) => [
                            `${value.toFixed(2)}%`,
                            name === 'spyReturn' ? 'SPY' : 'TLT'
                          ]}
                        />
                        <ReferenceLine x={0} stroke="#475569" strokeWidth={1} />
                        <ReferenceLine y={0} stroke="#475569" strokeWidth={1} />
                        <ReferenceArea x1={0} x2={6} y1={0} y2={5} fill="#06b6d4" fillOpacity={0.1} />
                        <ReferenceArea x1={-6} x2={0} y1={0} y2={5} fill="#22c55e" fillOpacity={0.1} />
                        <ReferenceArea x1={-6} x2={0} y1={-5} y2={0} fill="#ef4444" fillOpacity={0.1} />
                        <ReferenceArea x1={0} x2={6} y1={-5} y2={0} fill="#f59e0b" fillOpacity={0.1} />
                        <Scatter name="Returns" data={chartData} fill="#8884d8">
                          {chartData.map((entry, index) => {
                            const regime = entry.regime || 'RISK_ON'
                            return (
                              <Cell 
                                key={`cell-${index}`} 
                                fill={REGIME_COLORS[regime] || '#6b7280'}
                                opacity={0.3 + entry.recency * 0.7}
                                r={entry.isToday ? 8 : entry.isRecent ? 5 : 3}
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
                {/* RL Model Info */}
                <div className="bg-violet-900/20 rounded-lg border border-violet-500/30 p-3">
                  <h4 className="text-[11px] font-semibold text-violet-400 uppercase tracking-wider mb-2 flex items-center gap-2">
                    <span>🤖</span>
                    <span>Decision Transformer</span>
                  </h4>
                  <div className="space-y-1 text-[11px]">
                    <div className="flex justify-between">
                      <span className="text-slate-400">Architecture:</span>
                      <span className="text-violet-300">Offline RL</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Status:</span>
                      <span className="text-amber-400">Experimental</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Training Data:</span>
                      <span className="text-slate-300">2016-2024</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Regimes:</span>
                      <span className="text-slate-300">8 classes</span>
                    </div>
                  </div>
                  <p className="mt-2 text-[10px] text-slate-500 leading-relaxed">
                    This is an experimental ML-based regime classifier. For production use, 
                    see the rule-based "Market Regimes" view.
                  </p>
                </div>

                {/* RL Regime Distribution */}
                <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-3">
                  <h4 className="text-[11px] font-semibold text-cyan-400 uppercase tracking-wider mb-2 flex items-center justify-between">
                    <span>RL Regime Distribution</span>
                    <span className="text-slate-500">{totalDataPoints} days</span>
                  </h4>
                  <div className="space-y-1">
                    {ALL_REGIME_KEYS.map(regimeKey => {
                      const count = regimeCounts[regimeKey] || 0
                      const display = REGIME_DISPLAY[regimeKey] || { name: regimeKey, emoji: '•' }
                      
                      return (
                        <div
                          key={regimeKey}
                          className="w-full flex items-center gap-1.5 py-0.5"
                        >
                          <span className="text-sm w-4">{display.emoji}</span>
                          <span 
                            className="text-[11px] flex-1 text-left truncate"
                            style={{ color: REGIME_COLORS[regimeKey] || '#6b7280' }}
                          >
                            {display.name}
                          </span>
                          <span className="text-[11px] text-slate-500 font-mono w-8 text-right">{count}</span>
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

                {/* Regime Descriptions */}
                <div className="bg-slate-800/60 rounded-lg border border-slate-700/50 p-3">
                  <h4 className="text-[11px] font-semibold text-amber-400 uppercase tracking-wider mb-2">
                    8 RL Regime Classes
                  </h4>
                  <div className="space-y-2 text-[10px]">
                    {ALL_REGIME_KEYS.map(regimeKey => {
                      const display = REGIME_DISPLAY[regimeKey] || { name: regimeKey, emoji: '•', description: '' }
                      return (
                        <div key={regimeKey} className="flex gap-2">
                          <span className="text-base">{display.emoji}</span>
                          <div className="flex-1">
                            <span className="font-semibold" style={{ color: REGIME_COLORS[regimeKey] }}>{display.name}</span>
                            <p className="text-slate-500">{display.description}</p>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>

                {/* Data Info */}
                <div className="text-[10px] text-slate-600 text-center flex-shrink-0 mt-2">
                  Data: {chartDataApi?.date_range ? `${chartDataApi.date_range.start} to ${chartDataApi.date_range.end}` : 'Loading...'} • {chartDataFull.length} points
                </div>
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  )
}

