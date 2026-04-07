import { Link, Navigate } from 'react-router-dom'
import { useState } from 'react'
import { useAuth } from '../contexts/AuthContext'

// Dashboard fact interface
interface DashboardFact {
  id: string
  title: string
  description: string
  emoji: string
}

// Dashboard data with facts
interface DashboardData {
  id: string
  name: string
  description: string
  image: string
  color: string
  premium?: boolean
  facts: DashboardFact[]
}

const DASHBOARDS: DashboardData[] = [
  {
    id: 'economic-plumbing',
    name: 'Economic Plumbing',
    description: 'PALS Framework: Productivity, Asset Integrity, Liquidity, Solvency',
    image: '/features/economic-plumbing/dashboard.png',
    color: 'cyan',
    facts: [
      { id: 'solvency', title: 'Household Equity Ratio', description: 'Net Worth / Debt. ≥9x = Fortress, <5x = Danger Zone', emoji: '🛡️' },
      { id: 'liquidity', title: 'Net Liquidity', description: 'Fed Balance Sheet - TGA - Reverse Repo. The pipes that carry money', emoji: '💧' },
      { id: 'asset-integrity', title: "Tobin's Q", description: 'Market Value / Net Worth. Measures asset valuation vs fundamentals', emoji: '📊' },
      { id: 'productivity', title: 'Output Gap', description: 'Real GDP vs Potential. Positive = running hot, negative = slack', emoji: '⚙️' },
      { id: 'shock-resistance', title: 'Shock Resistance Score', description: 'Composite score of all PALS components. Measures resilience', emoji: '💪' },
      { id: 'household-net-worth', title: 'Household Net Worth', description: 'Total household assets minus liabilities (trillions USD)', emoji: '💰' },
      { id: 'corporate-cash', title: 'Corporate Cash Holdings', description: 'Nonfinancial corporate cash reserves. Corporate shock absorbers', emoji: '🏦' },
      { id: 'm2-velocity', title: 'M2 Velocity', description: 'GDP / M2. Measures how fast money circulates through economy', emoji: '🌀' },
      { id: 'treasury-depth', title: 'Treasury Market Depth', description: 'Bid-ask spreads and market depth. Liquidity health indicator', emoji: '📈' },
      { id: 'labor-participation', title: 'Prime-Age LFPR', description: '25-54 labor force participation. Key productivity "torque" indicator', emoji: '👥' },
    ],
  },
  {
    id: 'wealth-dynamics',
    name: 'Wealth Dynamics',
    description: 'Household balance sheets, equity risk premium, valuation metrics',
    image: '/features/wealth-dynamics/dashboard.png',
    color: 'amber',
    facts: [
      { id: 'balance-sheet', title: 'Household Balance Sheet', description: 'Complete Z.1 B.103 snapshot: assets, liabilities, net worth', emoji: '📋' },
      { id: 'equity-allocation', title: 'Equity Allocation %', description: 'Corporate equities as % of total household assets', emoji: '📊' },
      { id: 'real-estate-allocation', title: 'Real Estate Allocation %', description: 'Owner-occupied real estate as % of total assets', emoji: '🏠' },
      { id: 'equity-risk-premium', title: 'Equity Risk Premium', description: 'Expected return premium over risk-free rate. Valuation signal', emoji: '⚡' },
      { id: 'move-tlt-divergence', title: 'MOVE-TLT Divergence', description: 'Bond volatility vs bond prices. Measures hedging effectiveness', emoji: '📉' },
      { id: 'leverage-ratio', title: 'Leverage Ratio', description: 'Total liabilities / Net worth. Higher = more levered households', emoji: '⚖️' },
      { id: 'mortgage-ltv', title: 'Mortgage LTV', description: 'Mortgages / Real estate. Sector-wide loan-to-value proxy', emoji: '🏦' },
      { id: 'wealth-ratio', title: 'Wealth Ratio', description: 'Equity / Real Estate. >1.0 indicates equity overweight', emoji: '📈' },
      { id: 'liquid-ratio', title: 'Liquid Assets Ratio', description: 'Deposits / Total assets. Household liquidity buffer', emoji: '💵' },
      { id: 'credit-deposits', title: 'Credit to Deposits', description: 'Consumer credit / Deposits. Household debt service capacity', emoji: '💳' },
    ],
  },
  {
    id: 'yield-curve',
    name: 'Yield Curve',
    description: 'Recession signals, spreads, curve shape analysis',
    image: '/features/yield-curve/dashboard.png',
    color: 'rose',
    premium: true,
    facts: [
      { id: '10y-3m-spread', title: '10Y-3M Spread', description: 'Estrella-Mishkin indicator. Most reliable recession predictor since 1970', emoji: '🚨' },
      { id: '10y-2y-spread', title: '10Y-2Y Spread', description: 'Most widely watched indicator. Preceded every recession since 1970s', emoji: '📊' },
      { id: 'curve-shape', title: 'Curve Shape', description: 'Normal/Flat/Inverted. Shape signals economic expectations', emoji: '📈' },
      { id: 'recession-probability', title: 'Recession Probability', description: 'Statistical probability of recession within 12-18 months', emoji: '⚠️' },
      { id: 'yield-surface', title: 'Yield Curve Surface', description: '3D visualization of yields across maturities and time', emoji: '🌊' },
      { id: 'term-premium', title: 'Term Premium', description: 'Extra yield for longer maturities. Compensation for duration risk', emoji: '💎' },
      { id: 'curve-steepness', title: 'Curve Steepness', description: 'Slope of yield curve. Steep = growth expectations, flat = caution', emoji: '⛰️' },
      { id: 'historical-overlays', title: 'Historical Overlays', description: 'Compare current curve to 1 month and 1 year ago', emoji: '🕐' },
      { id: 'inversion-depth', title: 'Inversion Depth', description: 'How negative spreads are. Deeper = stronger recession signal', emoji: '⬇️' },
      { id: 'curve-dynamics', title: 'Curve Dynamics', description: 'Real-time changes in curve shape and spread movements', emoji: '🔄' },
    ],
  },
  {
    id: 'liquidity-dynamics',
    name: 'Liquidity Dynamics',
    description: 'M2 velocity, net liquidity, money multiplier',
    image: '/features/liquidity-dynamics/dashboard.png',
    color: 'green',
    premium: true,
    facts: [
      { id: 'm2-stock', title: 'M2 Money Stock', description: 'Total M2 money supply in trillions USD. Broad money measure', emoji: '💵' },
      { id: 'm2-yoy', title: 'M2 YoY % Change', description: 'Year-over-year M2 growth. 2-5% = healthy, >5% = expansionary', emoji: '📈' },
      { id: 'm2-velocity', title: 'M2 Velocity', description: 'GDP / M2. How fast money circulates. Lower = money hoarding', emoji: '🌀' },
      { id: 'net-liquidity', title: 'Net Liquidity', description: 'Fed BS - TGA - RRP. What hedge funds actually watch', emoji: '💧' },
      { id: 'money-multiplier', title: 'Money Multiplier', description: 'M2 / Monetary Base. Banking system leverage', emoji: '🔢' },
      { id: 'liquidity-impulse', title: 'Liquidity Impulse', description: 'M2 YoY % - CPI YoY %. Real liquidity growth', emoji: '⚡' },
      { id: 'fed-balance-sheet', title: 'Fed Balance Sheet', description: 'Total Federal Reserve assets. QE/QT indicator', emoji: '🏛️' },
      { id: 'tga-balance', title: 'Treasury General Account', description: 'Government cash balance. Drains liquidity when high', emoji: '💰' },
      { id: 'reverse-repo', title: 'Reverse Repo Usage', description: 'Overnight reverse repo facility. Excess liquidity parking', emoji: '🔄' },
      { id: 'm2-growth-status', title: 'M2 Growth Status', description: 'Expansionary/Restrictive/Neutral. Monetary policy stance', emoji: '📊' },
    ],
  },
  {
    id: 'market-dynamics',
    name: 'Market Dynamics',
    description: '13 rule-based regimes, historical timeline',
    image: '/features/market-dynamics/dashboard.png',
    color: 'purple',
    premium: true,
    facts: [
      { id: 'regime-classification', title: '13 Rule-Based Regimes', description: 'Comprehensive market state classification system', emoji: '🎯' },
      { id: 'regime-timeline', title: 'Regime Timeline', description: 'Historical visualization of regime transitions over time', emoji: '📅' },
      { id: 'regime-probabilities', title: 'Regime Probabilities', description: 'ML-based probabilities for each regime state', emoji: '🔮' },
      { id: 'regime-transitions', title: 'Regime Transitions', description: 'Historical analysis of regime change patterns', emoji: '🔄' },
      { id: 'current-regime', title: 'Current Market State', description: 'Real-time classification of current market regime', emoji: '📍' },
      { id: 'regime-colors', title: 'Regime Color Coding', description: 'Visual system: Red = crisis, Green = risk-on, etc.', emoji: '🎨' },
      { id: 'regime-descriptions', title: 'Regime Descriptions', description: 'Detailed explanations of each market regime', emoji: '📖' },
      { id: 'regime-duration', title: 'Regime Duration', description: 'Average and historical duration of each regime type', emoji: '⏱️' },
      { id: 'regime-frequency', title: 'Regime Frequency', description: 'How often each regime occurs historically', emoji: '📊' },
      { id: 'transition-signals', title: 'Transition Signals', description: 'Early indicators of impending regime changes', emoji: '🚦' },
    ],
  },
]


// Stacked Dashboard Cards Component
function StackedDashboardCards() {
  const [currentIndex, setCurrentIndex] = useState(0)
  const [isHovered, setIsHovered] = useState(false)

  const handleCardClick = () => {
    setCurrentIndex((prev) => (prev + 1) % DASHBOARDS.length)
  }

  const currentDashboard = DASHBOARDS[currentIndex]

  // Get visible cards (current + next 2 for stacking effect)
  const getVisibleCards = () => {
    const visible = []
    for (let i = 0; i < Math.min(3, DASHBOARDS.length); i++) {
      const index = (currentIndex + i) % DASHBOARDS.length
      visible.push({ ...DASHBOARDS[index], stackIndex: i })
    }
    return visible
  }

  const visibleCards = getVisibleCards()

  return (
    <div 
      className="relative w-full max-w-full flex flex-col items-center justify-center min-w-0 gap-6 py-8"
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      {/* Main Dashboard Card Container - Responsive sizing */}
      <div className="relative w-full max-w-[90vw] md:max-w-[85vw] lg:max-w-[70vw] xl:max-w-[42.56vw] min-w-0 overflow-visible z-10" style={{ aspectRatio: '16/10', maxHeight: 'min(40.32vh, 400px)' }}>
        {visibleCards.map((dashboard) => {
          const stackIndex = dashboard.stackIndex
          const isTop = stackIndex === 0
          const zIndex = 10 - stackIndex
          // Simpler stacking on mobile - less transform
          const scale = 1 - (stackIndex * 0.05)
          const translateY = stackIndex * 15
          const translateX = Math.min(stackIndex * 10, 20)
          const rotate = stackIndex * 2
          const opacity = isTop ? 1 : 0.7 - stackIndex * 0.2

          const colorClasses = {
            cyan: 'border-cyan-500/30 shadow-cyan-500/20',
            amber: 'border-amber-500/30 shadow-amber-500/20',
            rose: 'border-rose-500/30 shadow-rose-500/20',
            green: 'border-green-500/30 shadow-green-500/20',
            purple: 'border-purple-500/30 shadow-purple-500/20',
          }

          const borderColor = colorClasses[dashboard.color as keyof typeof colorClasses] || 'border-slate-700'

          return (
            <div
              key={`${dashboard.id}-${currentIndex}-${stackIndex}`}
              onClick={isTop ? handleCardClick : undefined}
              className={`absolute inset-0 rounded-xl md:rounded-2xl overflow-hidden border-2 bg-slate-900/90 backdrop-blur-sm cursor-pointer transition-all duration-500 ease-out ${
                isTop 
                  ? 'hover:scale-[1.01] hover:shadow-2xl active:scale-[0.98]' 
                  : 'pointer-events-none hidden md:block'
              } ${borderColor}`}
              style={{
                zIndex,
                transform: `scale(${scale}) translate(${translateX}px, ${translateY}px) rotate(${rotate}deg)`,
                opacity,
                boxShadow: isTop && isHovered 
                  ? `0 25px 50px -12px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(148, 163, 184, 0.1)`
                  : `0 10px 25px -5px rgba(0, 0, 0, 0.3)`,
                maxWidth: '100%',
                maxHeight: '100%',
              }}
            >
              {/* Dashboard Image */}
              <div className="relative w-full h-full">
                <img
                  src={dashboard.image}
                  alt={`${dashboard.name} Dashboard - ${dashboard.description}`}
                  className="w-full h-full object-contain"
                  loading="lazy"
                  decoding="async"
                  onError={(e) => {
                    e.currentTarget.style.display = 'none'
                    const fallback = e.currentTarget.parentElement
                    if (fallback) {
                      fallback.innerHTML = `
                        <div class="flex items-center justify-center h-full text-slate-600 bg-slate-900">
                          <div class="text-center">
                            <div class="text-4xl mb-4">📊</div>
                            <div class="text-xl font-semibold text-slate-300">${dashboard.name}</div>
                            <div class="text-sm text-slate-500 mt-2">${dashboard.description}</div>
                          </div>
                        </div>
                      `
                    }
                  }}
                />
                
                {/* Gradient Overlay */}
                <div className="absolute inset-0 bg-gradient-to-t from-slate-950/90 via-slate-950/40 to-transparent" />
                
                {/* Info Overlay - Only show on top card */}
                {isTop && (
                  <div className="absolute bottom-0 left-0 right-0 p-3 md:p-6 z-20">
                    <div className="flex items-center gap-2 md:gap-3 mb-1 md:mb-2 flex-wrap">
                      <h3 className="text-lg md:text-2xl lg:text-3xl font-bold text-slate-100">
                        {dashboard.name}
                      </h3>
                      {dashboard.premium && (
                        <span className="px-2 md:px-3 py-0.5 md:py-1 bg-cyan-600/20 text-cyan-400 text-xs font-semibold rounded-full border border-cyan-500/50">
                          PREMIUM
                        </span>
                      )}
                    </div>
                    <p className="text-slate-300 text-sm md:text-base lg:text-lg">{dashboard.description}</p>
                    
                    {/* Click Hint - Hidden on mobile */}
                    <div className="hidden md:flex items-center gap-2 mt-2 md:mt-4 text-slate-400 text-xs md:text-sm">
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122" />
                      </svg>
                      <span>Click to view next dashboard</span>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Fact Cards Grid - Clean layout below dashboard */}
      <div className="w-full max-w-7xl px-3 md:px-4 mt-8 md:mt-12">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 md:gap-4">
          {currentDashboard.facts.slice(0, 8).map((fact) => {
            const colorClasses: Record<string, { border: string; bg: string; accent: string }> = {
              cyan: {
                border: 'border-cyan-500/20',
                bg: 'bg-slate-900/80 hover:bg-slate-800/80',
                accent: 'text-cyan-400'
              },
              amber: {
                border: 'border-amber-500/20',
                bg: 'bg-slate-900/80 hover:bg-slate-800/80',
                accent: 'text-amber-400'
              },
              rose: {
                border: 'border-rose-500/20',
                bg: 'bg-slate-900/80 hover:bg-slate-800/80',
                accent: 'text-rose-400'
              },
              green: {
                border: 'border-green-500/20',
                bg: 'bg-slate-900/80 hover:bg-slate-800/80',
                accent: 'text-green-400'
              },
              purple: {
                border: 'border-purple-500/20',
                bg: 'bg-slate-900/80 hover:bg-slate-800/80',
                accent: 'text-purple-400'
              },
            }

            const colors = colorClasses[currentDashboard.color] || colorClasses.cyan

            return (
              <div
                key={`${currentDashboard.id}-${fact.id}-${currentIndex}`}
                className={`${colors.bg} ${colors.border} border rounded-lg md:rounded-xl p-4 md:p-5 backdrop-blur-sm transition-all duration-300 hover:shadow-lg hover:shadow-cyan-500/10 hover:-translate-y-1 active:scale-[0.98]`}
              >
                <div className="flex-1 min-w-0">
                  <h4 className={`${colors.accent} font-semibold text-sm md:text-sm mb-1 md:mb-1.5 leading-tight`}>
                    {fact.title}
                  </h4>
                  <p className="text-xs md:text-xs text-slate-400 leading-relaxed">
                    {fact.description}
                  </p>
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

export default function Landing() {
  const { isAuthenticated } = useAuth()

  // If authenticated, redirect to dashboard
  if (isAuthenticated) {
    return <Navigate to="/economic-plumbing" replace />
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 w-full max-w-full">
      {/* Header */}
      <header className="sticky top-0 z-50 bg-slate-950/80 backdrop-blur-sm border-b border-slate-800">
        <div className="w-full max-w-full mx-auto px-3 md:px-4 py-3">
          <div className="flex items-center justify-between">
            <div className="text-lg md:text-xl font-bold text-slate-200 font-mono tracking-tight">
              dabuntu
            </div>
            <div className="flex items-center gap-2 md:gap-3">
              <Link
                to="/login"
                className="px-3 md:px-4 py-1.5 md:py-2 text-xs md:text-sm text-slate-300 hover:text-white transition-colors"
              >
                Login
              </Link>
              <Link
                to="/signup"
                className="px-3 md:px-4 py-1.5 md:py-2 text-xs md:text-sm bg-cyan-600 hover:bg-cyan-700 text-white rounded-lg transition-colors"
              >
                Get Started
              </Link>
            </div>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative min-h-[70vh] flex items-center justify-center px-2 md:px-4 lg:px-6 py-20 overflow-hidden">
        {/* Background Gradient */}
        <div className="absolute inset-0 bg-gradient-to-br from-slate-900 via-slate-950 to-slate-900" />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgba(6,182,212,0.15),transparent_50%)]" />
        
        <div className="relative z-10 max-w-5xl mx-auto text-center w-full">
          <h1 className="text-4xl md:text-5xl lg:text-6xl font-bold mb-4 md:mb-6 leading-tight">
            <span className="bg-gradient-to-r from-cyan-400 via-blue-400 to-cyan-300 bg-clip-text text-transparent">
              Decode Capital Markets with Institutional-Grade Analytics
            </span>
          </h1>
          
          <p className="text-lg md:text-xl lg:text-2xl text-slate-300 mb-8 max-w-3xl mx-auto leading-relaxed">
            Institutional-grade macro intelligence platform combining PALS, 
            yield complex, wealth, policy-driven liquidity and liquidity-driven market dynamics. 
            Built for the curious and informed who need structural insights, not just charts.
          </p>
          
          <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
            <Link
              to="/signup"
              className="px-6 md:px-8 py-3 md:py-4 bg-cyan-600 hover:bg-cyan-700 text-white text-base md:text-lg font-semibold rounded-lg transition-all hover:scale-105 shadow-lg shadow-cyan-500/25"
            >
              Get Started
            </Link>
            <Link
              to="/login"
              className="px-6 md:px-8 py-3 md:py-4 bg-slate-800 hover:bg-slate-700 text-slate-200 text-base md:text-lg font-semibold rounded-lg transition-colors border border-slate-700"
            >
              Login
            </Link>
          </div>
        </div>
      </section>

      {/* Dashboard Preview Section */}
      <section className="py-12 md:py-20 px-2 md:px-4 lg:px-6 bg-gradient-to-b from-slate-950 to-slate-900">
        <div className="max-w-7xl mx-auto">
          <div className="text-center mb-8 md:mb-12">
            <h2 className="text-2xl md:text-3xl lg:text-4xl font-bold mb-2 text-slate-100">
              Explore Our Dashboards
            </h2>
            <p className="text-lg md:text-xl text-slate-400 max-w-2xl mx-auto">
              Interactive previews of our powerful analytical tools
            </p>
          </div>
          <StackedDashboardCards />
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-slate-950 border-t border-slate-800 py-6 md:py-8 px-3 md:px-4 lg:px-6">
        <div className="w-full max-w-full mx-auto text-center">
          <p className="text-slate-500 text-sm">
            © {new Date().getFullYear()} dabuntu. All rights reserved.
          </p>
          <p className="text-slate-600 text-xs mt-1">
            A product of Asanee AI
          </p>
        </div>
      </footer>
    </div>
  )
}

