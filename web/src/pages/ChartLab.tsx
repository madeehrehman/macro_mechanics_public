import { useState, useCallback, useRef, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import axios from 'axios'
import { useAuth } from '../contexts/AuthContext'
import {
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'

// --- Types ---
export interface ChartSpec {
  seriesIds: string[]
  seriesNames?: Record<string, string>
  chartType: 'line' | 'area'
  title?: string
  dateRange?: { start?: string; end?: string }
}

export interface ChartDataPoint {
  date: string
  [key: string]: string | number
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
}

interface ChatResponse {
  reply: string
  chartSpec?: ChartSpec
  chartSpecs?: ChartSpec[]
  chartData?: ChartDataPoint[]
  suggestedFollowUps?: string[]
}

interface SessionSummary {
  id: number
  name?: string | null
  created_at: string
  updated_at: string
}

interface SessionResponse {
  session_id: number
  name?: string | null
  created_at: string
  updated_at: string
}

const DEFAULT_SPEC: ChartSpec = {
  seriesIds: [],
  chartType: 'line',
  title: 'Chart',
}

let _msgIdCounter = 0
function nextMsgId(prefix: string): string {
  _msgIdCounter += 1
  return `${prefix}-${Date.now()}-${_msgIdCounter}`
}

const DUAL_AXIS_RATIO = 50

function assignYAxis(
  keys: string[],
  data: ChartDataPoint[]
): { left: string[]; right: string[] } {
  const ranges = keys.map((key) => {
    let min = Infinity
    let max = -Infinity
    for (const row of data) {
      const v = row[key]
      if (typeof v === 'number' && Number.isFinite(v)) {
        min = Math.min(min, v)
        max = Math.max(max, v)
      }
    }
    const range = max - min || 1
    return { key, range }
  })
  const maxRange = Math.max(...ranges.map((r) => r.range))
  const left: string[] = []
  const right: string[] = []
  for (const r of ranges) {
    if (maxRange / r.range >= DUAL_AXIS_RATIO) right.push(r.key)
    else left.push(r.key)
  }
  return { left, right }
}

// --- Dynamic chart: renders from spec + data ---
function DynamicChart({
  spec,
  data,
  height,
}: {
  spec: ChartSpec
  data: ChartDataPoint[]
  height: string | number
}) {
  // Include a series if it appears in any row (e.g. GDP is quarterly, M2 monthly — first row may miss GDP)
  const keys = spec.seriesIds.filter((id) =>
    data.some((row) => id in row && row[id] != null && typeof row[id] === 'number')
  )
  const colors = ['#22c55e', '#3b82f6', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899']

  if (!spec.seriesIds.length || !data.length || !keys.length) {
    return (
      <div
        className="flex items-center justify-center bg-slate-800/60 border border-slate-600 rounded-lg text-slate-500"
        style={{ height: typeof height === 'number' ? `${height}px` : height }}
      >
        Ask to plot a series (e.g. “plot M2” or “show household net worth”) to see a chart here.
      </div>
    )
  }

  const ChartWrapper = spec.chartType === 'area' ? AreaChart : LineChart
  const SeriesComponent = (spec.chartType === 'area' ? Area : Line) as typeof Line
  const { left: leftKeys, right: rightKeys } = assignYAxis(keys, data)
  const useDualAxis = rightKeys.length > 0 && leftKeys.length > 0

  return (
    <div className="w-full h-full min-h-0 flex flex-col rounded-lg border border-slate-600 bg-slate-800/60 overflow-hidden">
      {spec.title && (
        <div className="flex-shrink-0 px-4 py-2 border-b border-slate-700 text-slate-200 font-medium">
          {spec.title}
        </div>
      )}
      <div className="flex-1 min-h-0" style={{ height: typeof height === 'number' ? `${height}px` : height }}>
        <ResponsiveContainer width="100%" height="100%">
          <ChartWrapper data={data} margin={{ top: 10, right: 20, left: 10, bottom: 10 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
            <XAxis dataKey="date" stroke="#94a3b8" tick={{ fontSize: 11 }} />
            <YAxis yAxisId="left" stroke="#94a3b8" tick={{ fontSize: 11 }} />
            {useDualAxis && (
              <YAxis yAxisId="right" orientation="right" stroke="#94a3b8" tick={{ fontSize: 11 }} />
            )}
            <Tooltip
              contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #475569' }}
              labelStyle={{ color: '#e2e8f0' }}
            />
            <Legend />
            {leftKeys.map((key, i) => (
              <SeriesComponent
                key={key}
                type="monotone"
                dataKey={key}
                name={spec.seriesNames?.[key] ?? key}
                stroke={colors[i % colors.length]}
                fill={spec.chartType === 'area' ? colors[i % colors.length] : undefined}
                fillOpacity={spec.chartType === 'area' ? 0.3 : undefined}
                strokeWidth={2}
                dot={false}
                yAxisId="left"
                connectNulls
              />
            ))}
            {useDualAxis &&
              rightKeys.map((key, i) => (
                <SeriesComponent
                  key={key}
                  type="monotone"
                  dataKey={key}
                  name={spec.seriesNames?.[key] ?? key}
                  stroke={colors[(leftKeys.length + i) % colors.length]}
                  fill={spec.chartType === 'area' ? colors[(leftKeys.length + i) % colors.length] : undefined}
                  fillOpacity={spec.chartType === 'area' ? 0.3 : undefined}
                  strokeWidth={2}
                  dot={false}
                  yAxisId="right"
                  connectNulls
                />
              ))}
          </ChartWrapper>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

// --- Chat panel: messages + input ---
function ChatPanel({
  messages,
  onSend,
  loading,
  sessionLoading = false,
  suggestedFollowUps = [],
}: {
  messages: ChatMessage[]
  onSend: (text: string) => void
  loading: boolean
  sessionLoading?: boolean
  suggestedFollowUps?: string[]
}) {
  const [input, setInput] = useState('')
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const t = input.trim()
    if (!t || loading) return
    onSend(t)
    setInput('')
  }

  return (
    <div className="flex flex-col h-full min-h-0 bg-slate-950/70 border border-slate-700 rounded-lg overflow-hidden">
      <div className="flex-shrink-0 px-4 py-2 border-b border-slate-700 text-slate-200 font-medium">
        Macro Assistant
      </div>
      <div ref={listRef} className="flex-1 overflow-y-auto p-3 space-y-3">
        {sessionLoading && (
          <div className="text-slate-500 text-sm">Loading conversation…</div>
        )}
        {!sessionLoading && messages.length === 0 && (
          <div className="text-slate-500 text-sm">
            Ask about data series or say “plot M2”, “show household net worth”, etc. I can suggest charts and plot them above. Log in to keep chat history across sessions.
          </div>
        )}
        {!sessionLoading && messages.map((m) => (
          <div
            key={m.id}
            className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div
              className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${
                m.role === 'user'
                  ? 'bg-cyan-600/30 border border-cyan-500/50 text-slate-100'
                  : 'bg-slate-800 border border-slate-600 text-slate-200'
              }`}
            >
              {m.role === 'assistant' ? (
                <div className="markdown-body [&_p]:mb-2 [&_p:last-child]:mb-0 [&_strong]:font-semibold [&_strong]:text-slate-100 [&_ol]:list-decimal [&_ol]:list-inside [&_ol]:mb-2 [&_ol]:space-y-0.5 [&_ul]:list-disc [&_ul]:list-inside [&_ul]:mb-2 [&_ul]:space-y-0.5 [&_li]:ml-1">
                  <ReactMarkdown>{m.content}</ReactMarkdown>
                </div>
              ) : (
                m.content
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="rounded-lg px-3 py-2 text-sm bg-slate-800 border border-slate-600 text-slate-400">
              Thinking…
            </div>
          </div>
        )}
        {!loading && suggestedFollowUps.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-1">
            {suggestedFollowUps.map((q, i) => (
              <button
                key={i}
                type="button"
                onClick={() => onSend(q)}
                className="text-xs px-2.5 py-1.5 rounded-md bg-slate-700/80 hover:bg-slate-600 border border-slate-600 text-slate-300 hover:text-slate-100 transition-colors"
              >
                {q}
              </button>
            ))}
          </div>
        )}
      </div>
      <form onSubmit={handleSubmit} className="flex-shrink-0 p-2 border-t border-slate-700 flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask or request a chart..."
          className="flex-1 rounded-lg bg-slate-800 border border-slate-600 px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          disabled={loading}
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium text-white transition-colors"
        >
          Send
        </button>
      </form>
    </div>
  )
}

// --- Main page: 70% chart top, 30% chat bottom ---
export default function ChartLab() {
  const { user } = useAuth()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [sessions, setSessions] = useState<SessionSummary[]>([])
  const [activeTab, setActiveTab] = useState<'current' | 'history'>('current')
  const [selectedSessionId, setSelectedSessionId] = useState<number | null>(null)
  const chartLabMessagesRef = useRef<ChatMessage[]>([])
  chartLabMessagesRef.current = messages

  const [chartSpec, setChartSpec] = useState<ChartSpec>(DEFAULT_SPEC)
  const [chartData, setChartData] = useState<ChartDataPoint[]>([])
  const [chartSpecs, setChartSpecs] = useState<ChartSpec[] | null>(null)
  const [chartsData, setChartsData] = useState<ChartDataPoint[][]>([])
  const [loading, setLoading] = useState(false)
  const [chartDataLoading, setChartDataLoading] = useState(false)
  const [chartError, setChartError] = useState<string | null>(null)
  const [sessionError, setSessionError] = useState<string | null>(null)
  const [suggestedFollowUps, setSuggestedFollowUps] = useState<string[]>([])
  const [sessionLoading, setSessionLoading] = useState(false)

  // When authenticated, load persistent session and messages (larger context from DB)
  useEffect(() => {
    if (!user) {
      setSessionId(null)
      setSelectedSessionId(null)
      setSessions([])
      setSessionLoading(false)
      return
    }
    setSessionLoading(true)
    let cancelled = false
    const load = async () => {
      try {
        const sessionRes = await axios.get<SessionResponse>('/api/chart-agent/session')
        if (cancelled) return
        const current = sessionRes.data
        const sid = current.session_id
        setSessionId(sid)
        setSelectedSessionId(sid)
        const msgRes = await axios.get<{ messages: { id: number; role: string; content: string }[] }>(
          `/api/chart-agent/session/${sid}/messages`
        )
        if (cancelled) return
        setMessages(
          msgRes.data.messages.map((m) => ({
            id: `db-${m.id}`,
            role: m.role as 'user' | 'assistant',
            content: m.content,
          }))
        )
        // Load all sessions for History tab
        try {
          const sessionsRes = await axios.get<{ sessions: SessionSummary[] }>('/api/chart-agent/sessions')
          if (!cancelled) {
            setSessions(sessionsRes.data.sessions)
          }
        } catch {
          // Non-fatal: history list can fail silently
        }
      } catch {
        if (!cancelled) {
          setSessionId(null)
          setSelectedSessionId(null)
          setSessionError('Could not load conversation.')
        }
      } finally {
        if (!cancelled) setSessionLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [user?.id])

  const handleSelectSession = useCallback(
    async (id: number) => {
      if (!user) return
      setSessionLoading(true)
      setSessionError(null)
      try {
        const msgRes = await axios.get<{ messages: { id: number; role: string; content: string }[] }>(
          `/api/chart-agent/session/${id}/messages`
        )
        setSessionId(id)
        setSelectedSessionId(id)
        setMessages(
          msgRes.data.messages.map((m) => ({
            id: `db-${m.id}`,
            role: m.role as 'user' | 'assistant',
            content: m.content,
          }))
        )
        setActiveTab('current')
      } catch {
        setSessionError('Could not load that conversation.')
      } finally {
        setSessionLoading(false)
      }
    },
    [user]
  )

  const handleNewChat = useCallback(async () => {
    // Unauthenticated: local-only reset
    if (!user) {
      setSessionId(null)
      setSelectedSessionId(null)
      setMessages([])
      setChartSpecs(null)
      setChartSpec(DEFAULT_SPEC)
      setChartData([])
      setChartsData([])
      setSuggestedFollowUps([])
      setChartError(null)
      setSessionError(null)
      setActiveTab('current')
      return
    }

    setSessionLoading(true)
    setSessionError(null)
    try {
      const res = await axios.post<SessionResponse>('/api/chart-agent/session', {})
      const created = res.data
      setSessionId(created.session_id)
      setSelectedSessionId(created.session_id)
      setMessages([])
      setChartSpecs(null)
      setChartSpec(DEFAULT_SPEC)
      setChartData([])
      setChartsData([])
      setSuggestedFollowUps([])
      setChartError(null)
      setActiveTab('current')
      setSessions((prev) => {
        const rest = prev.filter((s) => s.id !== created.session_id)
        return [
          {
            id: created.session_id,
            name: created.name ?? null,
            created_at: created.created_at,
            updated_at: created.updated_at,
          },
          ...rest,
        ]
      })
    } catch {
      setSessionError('Could not start a new conversation.')
    } finally {
      setSessionLoading(false)
    }
  }, [user])

  const sendMessage = useCallback(async (text: string) => {
    setSuggestedFollowUps([])
    setChartError(null)
    setSessionError(null)
    const userMsg: ChatMessage = {
      id: nextMsgId('user'),
      role: 'user',
      content: text,
    }
    setMessages((prev) => [...prev, userMsg])
    setLoading(true)
    let chatSucceeded = false
    try {
      const body: { message: string; history?: { role: string; content: string }[]; session_id?: number } = {
        message: text,
      }
      if (sessionId != null) {
        body.session_id = sessionId
      } else {
        const history = chartLabMessagesRef.current
          .slice(-20)
          .map((m) => ({ role: m.role, content: m.content }))
        body.history = history
      }
      const { data } = await axios.post<ChatResponse>('/api/chart-agent/chat', body)
      chatSucceeded = true
      setMessages((prev) => [
        ...prev,
        { id: nextMsgId('assistant'), role: 'assistant', content: data.reply },
      ])
      setSuggestedFollowUps(data.suggestedFollowUps ?? [])
      if (data.chartSpecs?.length) {
        setChartSpecs(data.chartSpecs)
        setChartSpec(data.chartSpecs[0])
        setChartsData(data.chartSpecs.map(() => []))
        setChartDataLoading(true)
        setChartError(null)
        try {
          const fetched = await Promise.all(
            data.chartSpecs.map((spec) =>
              axios.post<{ data: ChartDataPoint[]; failed_series_ids?: string[] }>('/api/dynamic-chart/data', { spec })
            )
          )
          setChartsData(fetched.map((r) => r.data?.data?.length ? r.data.data : []))
        } catch (chartErr) {
          setChartError(
            axios.isAxiosError(chartErr) && chartErr.response?.status === 401
              ? 'Please log in to load chart data.'
              : 'Chart data could not be loaded. You can try asking again.'
          )
        } finally {
          setChartDataLoading(false)
        }
      } else if (data.chartSpec) {
        setChartSpecs(null)
        setChartSpec(data.chartSpec)
        if (data.chartData && data.chartData.length > 0) {
          setChartData(data.chartData)
          setChartDataLoading(false)
        } else {
          setChartDataLoading(true)
          setChartError(null)
          try {
            const res = await axios.post<{ data: ChartDataPoint[]; failed_series_ids?: string[] }>('/api/dynamic-chart/data', {
              spec: data.chartSpec,
            })
            if (res.data?.data?.length) setChartData(res.data.data)
            else setChartData([])
          } catch (chartErr) {
            setChartError(
              axios.isAxiosError(chartErr) && chartErr.response?.status === 401
                ? 'Please log in to load chart data.'
                : 'Chart data could not be loaded. You can try asking again.'
            )
            setChartData([])
          } finally {
            setChartDataLoading(false)
          }
        }
      }
    } catch (err) {
      setSuggestedFollowUps([])
      const message = (() => {
        if (!axios.isAxiosError(err) || !err.response) {
          return 'Sorry, something went wrong. Please try again.'
        }
        const status = err.response.status
        if (status === 401) return 'Please log in to use the assistant.'
        if (status === 404) return 'Session not found. Starting a new conversation.'
        if (status === 429) return 'Too many requests. Please wait a minute and try again.'
        if (status === 502 || status === 503) return 'Service temporarily unavailable. Try again later.'
        return 'Sorry, something went wrong. Please try again.'
      })()
      setMessages((prev) => [
        ...prev,
        { id: nextMsgId('error'), role: 'assistant', content: message },
      ])
    } finally {
      setLoading(false)
    }
  }, [sessionId])

  return (
    <div className="h-full flex flex-row gap-3 p-4 overflow-hidden">
      {/* Chart area: 65% width */}
      <div className="flex-[0_0_65%] min-w-0 min-h-0 flex flex-col gap-2 overflow-auto relative">
        {chartDataLoading && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-900/80 z-10 rounded-lg">
            <span className="text-slate-300 text-sm">Loading chart…</span>
          </div>
        )}
        {chartError && !chartDataLoading && (
          <div className="flex-shrink-0 px-3 py-2 rounded-lg bg-amber-900/40 border border-amber-600/50 text-amber-200 text-sm">
            {chartError}
          </div>
        )}
        {chartSpecs && chartSpecs.length > 0 ? (
          chartSpecs.map((spec, i) => (
            <div key={i} className="min-h-[200px] flex-1 flex flex-col">
              <DynamicChart
                spec={spec}
                data={chartsData[i] ?? []}
                height={chartSpecs.length > 1 ? 220 : '100%'}
              />
            </div>
          ))
        ) : (
          <DynamicChart spec={chartSpec} data={chartData} height="100%" />
        )}
      </div>
      {/* Chat panel: 35% width */}
      <div className="flex-[0_0_35%] min-w-0 min-h-0 flex flex-col">
        {sessionError && (
          <div className="flex-shrink-0 px-3 py-2 rounded-lg bg-amber-900/40 border border-amber-600/50 text-amber-200 text-sm mb-2">
            {sessionError}
          </div>
        )}
        <div className="flex-shrink-0 px-3 pb-2 flex items-center justify-between gap-2">
          <div className="inline-flex rounded-md bg-slate-900/80 border border-slate-700 overflow-hidden text-xs">
            <button
              type="button"
              onClick={() => setActiveTab('current')}
              className={`px-3 py-1.5 ${
                activeTab === 'current'
                  ? 'bg-slate-700 text-slate-100'
                  : 'bg-transparent text-slate-400 hover:text-slate-100'
              }`}
            >
              Current
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('history')}
              className={`px-3 py-1.5 border-l border-slate-700 ${
                activeTab === 'history'
                  ? 'bg-slate-700 text-slate-100'
                  : 'bg-transparent text-slate-400 hover:text-slate-100'
              }`}
            >
              History
            </button>
          </div>
          <button
            type="button"
            onClick={handleNewChat}
            className="px-3 py-1.5 rounded-md bg-cyan-600 hover:bg-cyan-700 text-xs font-medium text-white disabled:opacity-50 disabled:cursor-not-allowed"
            disabled={sessionLoading}
          >
            New Chat
          </button>
        </div>
        <div className="flex-1 min-h-0 flex flex-col">
          {activeTab === 'history' ? (
            <div className="flex-1 min-h-0 overflow-y-auto px-3 pb-3 space-y-1.5">
              {user ? (
                sessions.length > 0 ? (
                  sessions.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => handleSelectSession(s.id)}
                      className={`w-full text-left px-3 py-2 rounded-md border text-xs ${
                        selectedSessionId === s.id
                          ? 'bg-slate-700/80 border-slate-500 text-slate-100'
                          : 'bg-slate-900/60 border-slate-700 text-slate-300 hover:bg-slate-800'
                      }`}
                    >
                      <div className="font-medium truncate">
                        {s.name && s.name.trim().length > 0 ? s.name : `Session #${s.id}`}
                      </div>
                      <div className="text-[10px] text-slate-400 mt-0.5">
                        {new Date(s.updated_at).toLocaleDateString()}
                      </div>
                    </button>
                  ))
                ) : (
                  <div className="text-slate-500 text-xs px-1">
                    No saved conversations yet. Start a new chat to create one.
                  </div>
                )
              ) : (
                <div className="text-slate-500 text-xs px-1">
                  Log in to keep chat history and view past conversations here.
                </div>
              )}
            </div>
          ) : (
            <ChatPanel
              messages={messages}
              onSend={sendMessage}
              loading={loading}
              sessionLoading={sessionLoading}
              suggestedFollowUps={suggestedFollowUps}
            />
          )}
        </div>
      </div>
    </div>
  )
}
