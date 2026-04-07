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
      { id: '10y-2y-spread', title: '10Y-2y Spread', description: 'Most widely watched indicator. Preceded every recession since 1970s', emoji: '📊' },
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
      {/* Main Dashboard Card Container */}
      <div className="relative w-full max-w-[42.56vw] max-h-[40.32vh] min-w-0 overflow-visible z-10" style={{ aspectRatio: '16/10' }}>
        {visibleCards.map((dashboard) => {
          const stackIndex = dashboard.stackIndex
          const isTop = stackIndex === 0
          const zIndex = 10 - stackIndex
          const scale = 1 - stackIndex * 0.05
          const translateY = stackIndex * 20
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
              className={`absolute inset-0 rounded-2xl overflow-hidden border-2 bg-slate-900/90 backdrop-blur-sm cursor-pointer transition-all duration-500 ease-out ${
                isTop 
                  ? 'hover:scale-[1.01] hover:shadow-2xl' 
                  : 'pointer-events-none'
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
                  alt={`${dashboard.name} Dashboard`}
                  className="w-full h-full object-contain"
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
                  <div className="absolute bottom-0 left-0 right-0 p-6 z-20">
                    <div className="flex items-center gap-3 mb-2">
                      <h3 className="text-2xl md:text-3xl font-bold text-slate-100">
                        {dashboard.name}
                      </h3>
                      {dashboard.premium && (
                        <span className="px-3 py-1 bg-cyan-600/20 text-cyan-400 text-xs font-semibold rounded-full border border-cyan-500/50">
                          PREMIUM
                        </span>
                      )}
                    </div>
                    <p className="text-slate-300 text-base md:text-lg">{dashboard.description}</p>
                    
                    {/* Click Hint */}
                    <div className="mt-4 flex items-center gap-2 text-slate-400 text-sm">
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
      <div className="w-full max-w-6xl px-4 mt-8">
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
          {currentDashboard.facts.map((fact) => {
            const colorClasses: Record<string, string> = {
              cyan: 'border-cyan-500/30 bg-cyan-950/50 hover:bg-cyan-950/70 hover:border-cyan-500/50',
              amber: 'border-amber-500/30 bg-amber-950/50 hover:bg-amber-950/70 hover:border-amber-500/50',
              rose: 'border-rose-500/30 bg-rose-950/50 hover:bg-rose-950/70 hover:border-rose-500/50',
              green: 'border-green-500/30 bg-green-950/50 hover:bg-green-950/70 hover:border-green-500/50',
              purple: 'border-purple-500/30 bg-purple-950/50 hover:bg-purple-950/70 hover:border-purple-500/50',
            }

            return (
              <div
                key={`${currentDashboard.id}-${fact.id}-${currentIndex}`}
                className={`${colorClasses[currentDashboard.color] || colorClasses.cyan} border rounded-lg p-3 backdrop-blur-sm transition-all duration-300`}
              >
                <p className="text-xs text-slate-200 leading-relaxed">{fact.description}</p>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

export default function LandingEnhanced() {
  const { isAuthenticated } = useAuth()

  // If authenticated, redirect to dashboard
  if (isAuthenticated) {
    return <Navigate to="/economic-plumbing" replace />
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="sticky top-0 z-50 bg-slate-950/80 backdrop-blur-sm border-b border-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div className="text-xl font-bold text-slate-200 font-mono tracking-tight">
              Macro Mechanics
            </div>
            <div className="flex items-center gap-3">
              <Link
                to="/login"
                className="px-4 py-2 text-sm text-slate-300 hover:text-white transition-colors"
              >
                Login
              </Link>
              <Link
                to="/signup"
                className="px-4 py-2 text-sm bg-cyan-600 hover:bg-cyan-700 text-white rounded-lg transition-colors font-medium"
              >
                Get Started
              </Link>
            </div>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative min-h-[85vh] flex items-center justify-center px-4 py-20 overflow-hidden">
        {/* Background Effects */}
        <div className="absolute inset-0 bg-gradient-to-br from-slate-900 via-slate-950 to-slate-900" />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgba(6,182,212,0.15),transparent_50%)]" />
        
        <div className="relative z-10 max-w-5xl mx-auto text-center">
          <h1 className="text-5xl md:text-6xl lg:text-7xl font-bold mb-6 leading-tight">
            <span className="bg-gradient-to-r from-cyan-400 via-blue-400 to-cyan-300 bg-clip-text text-transparent">
              Decode Market Regimes
            </span>
            <br />
            <span className="text-slate-100">with Institutional Intelligence</span>
          </h1>
          
          <p className="text-xl md:text-2xl text-slate-300 mb-10 max-w-3xl mx-auto leading-relaxed">
            Monitor liquidity flows, yield curves, wealth dynamics, and 13 market regimes 
            in one unified platform. Built for traders, analysts, and investors who need 
            more than just charts.
          </p>
          
          <div className="flex flex-col sm:flex-row gap-4 justify-center items-center mb-6">
            <Link
              to="/signup"
              className="px-8 py-4 bg-cyan-600 hover:bg-cyan-700 text-white text-lg font-semibold rounded-lg transition-all hover:scale-105 shadow-lg shadow-cyan-500/25"
            >
              Start Free Trial
            </Link>
            <a
              href="#pricing"
              className="px-8 py-4 bg-slate-800 hover:bg-slate-700 text-slate-200 text-lg font-semibold rounded-lg transition-colors border border-slate-700"
            >
              View Pricing
            </a>
          </div>
          
          <p className="text-sm text-slate-500">
            14-day free trial • No credit card required • Cancel anytime
          </p>
        </div>
      </section>

      {/* Value Proposition Section */}
      <section className="py-20 px-4 bg-slate-950">
        <div className="max-w-6xl mx-auto">
          <h2 className="text-3xl md:text-4xl font-bold text-center mb-4 text-slate-100">
            Why Macro Mechanics?
          </h2>
          <p className="text-center text-slate-400 mb-12 max-w-2xl mx-auto">
            Stop switching between data sources. Get all the macro signals that matter in one place.
          </p>
          
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            {[
              {
                icon: "⚡",
                title: "Real-Time Intelligence",
                description: "Fed data, liquidity flows, and regime changes updated as they happen—not days later."
              },
              {
                icon: "🎯",
                title: "Actionable Signals",
                description: "Clear regime classifications and probability scores that inform real trading decisions."
              },
              {
                icon: "📊",
                title: "Unified Platform",
                description: "Stop switching between FRED, CBOE, and spreadsheets. Everything in one place with consistent data."
              },
              {
                icon: "🧠",
                title: "Institutional Frameworks",
                description: "PALS, regime classification, yield curves—the same frameworks used by hedge funds and research desks."
              }
            ].map((benefit, idx) => (
              <div key={idx} className="bg-slate-900 rounded-xl p-6 border border-slate-800 hover:border-cyan-500/50 transition-all duration-300">
                <div className="text-4xl mb-4">{benefit.icon}</div>
                <h3 className="text-xl font-semibold mb-2 text-slate-100">{benefit.title}</h3>
                <p className="text-slate-400 text-sm leading-relaxed">{benefit.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Dashboard Preview Section */}
      <section className="py-20 px-4 bg-gradient-to-b from-slate-950 to-slate-900">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-12">
            <h2 className="text-3xl md:text-4xl font-bold mb-4 text-slate-100">
              Explore Our Dashboards
            </h2>
            <p className="text-xl text-slate-400 max-w-2xl mx-auto">
              Interactive previews of our powerful analytical tools
            </p>
          </div>
          <StackedDashboardCards />
        </div>
      </section>

      {/* Target Audience Section */}
      <section className="py-20 px-4 bg-slate-900">
        <div className="max-w-6xl mx-auto">
          <h2 className="text-3xl md:text-4xl font-bold text-center mb-4 text-slate-100">
            Built For
          </h2>
          <p className="text-center text-slate-400 mb-12 max-w-2xl mx-auto">
            Whether you're managing risk or seeking alpha, we've got you covered
          </p>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {[
              {
                title: "Active Traders",
                description: "Real-time regime signals help time entries and exits. Know when risk-on turns to risk-off before the crowd.",
                icon: "📈"
              },
              {
                title: "Portfolio Managers",
                description: "Macro context for asset allocation and risk management. Make allocation decisions with confidence.",
                icon: "💼"
              },
              {
                title: "Research Analysts",
                description: "Comprehensive data sets and analysis frameworks. Everything you need for deep macro research.",
                icon: "🔬"
              }
            ].map((audience, idx) => (
              <div key={idx} className="bg-slate-950 rounded-xl p-8 border border-slate-800 text-center">
                <div className="text-5xl mb-4">{audience.icon}</div>
                <h3 className="text-xl font-semibold mb-3 text-slate-100">{audience.title}</h3>
                <p className="text-slate-400 leading-relaxed">{audience.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Pricing Section */}
      <section id="pricing" className="py-20 px-4 bg-slate-950">
        <div className="max-w-5xl mx-auto">
          <h2 className="text-3xl md:text-4xl font-bold text-center mb-4 text-slate-100">
            Simple, Transparent Pricing
          </h2>
          <p className="text-center text-slate-400 mb-12">
            Start free, upgrade when you need premium features
          </p>
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            {/* Free Tier */}
            <div className="bg-slate-900 rounded-xl p-8 border border-slate-800">
              <h3 className="text-2xl font-bold mb-2 text-slate-100">Free</h3>
              <div className="text-4xl font-bold mb-6">
                $0<span className="text-lg text-slate-400 font-normal">/month</span>
              </div>
              <ul className="space-y-3 mb-8">
                {[
                  "Economic Plumbing (PALS)",
                  "Wealth Dynamics Dashboard",
                  "Historical data access",
                  "Community support"
                ].map((feature, idx) => (
                  <li key={idx} className="flex items-start text-slate-300">
                    <span className="text-cyan-400 mr-3 mt-1">✓</span>
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
              <Link
                to="/signup"
                className="block w-full py-3 px-6 bg-slate-800 hover:bg-slate-700 text-center rounded-lg transition-colors font-medium"
              >
                Get Started Free
              </Link>
            </div>
            
            {/* Premium Tier */}
            <div className="bg-gradient-to-br from-cyan-950/50 to-slate-900 rounded-xl p-8 border-2 border-cyan-500/50 relative">
              <div className="absolute top-4 right-4 px-3 py-1 bg-cyan-600 text-white text-xs font-semibold rounded-full">
                POPULAR
              </div>
              <h3 className="text-2xl font-bold mb-2 text-slate-100">Premium</h3>
              <div className="text-4xl font-bold mb-6">
                <span className="text-slate-400 line-through text-2xl mr-2">$XX</span>
                <span>Custom</span>
                <span className="text-lg text-slate-400 font-normal">/month</span>
              </div>
              <ul className="space-y-3 mb-8">
                {[
                  "All Free features",
                  "Yield Curve Analysis",
                  "Liquidity Dynamics",
                  "Market Dynamics (13 regimes)",
                  "Real-time data updates",
                  "Priority support",
                  "Historical backtesting"
                ].map((feature, idx) => (
                  <li key={idx} className="flex items-start text-slate-300">
                    <span className="text-cyan-400 mr-3 mt-1">✓</span>
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
              <Link
                to="/signup"
                className="block w-full py-3 px-6 bg-cyan-600 hover:bg-cyan-700 text-center rounded-lg transition-colors font-semibold"
              >
                Start 14-Day Trial
              </Link>
            </div>
          </div>
          
          <p className="text-center text-slate-500 text-sm mt-8">
            All plans include 14-day free trial. Cancel anytime. No credit card required for free tier.
          </p>
        </div>
      </section>

      {/* Trust Indicators */}
      <section className="py-12 px-4 bg-slate-900 border-t border-slate-800">
        <div className="max-w-4xl mx-auto">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8 text-center">
            {[
              { label: "Data Sources", value: "FRED, CBOE, IBKR" },
              { label: "Uptime", value: "99.9%" },
              { label: "Update Frequency", value: "Real-time" },
              { label: "Security", value: "Bank-level" }
            ].map((indicator, idx) => (
              <div key={idx}>
                <div className="text-2xl font-bold text-cyan-400 mb-1">{indicator.value}</div>
                <div className="text-sm text-slate-400">{indicator.label}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Final CTA Section */}
      <section className="py-20 px-4 bg-gradient-to-b from-slate-900 to-slate-950">
        <div className="max-w-3xl mx-auto text-center">
          <h2 className="text-3xl md:text-4xl font-bold mb-4 text-slate-100">
            Ready to get started?
          </h2>
          <p className="text-xl text-slate-400 mb-8">
            Join traders and analysts using Macro Mechanics to make better decisions
          </p>
          <Link
            to="/signup"
            className="inline-block px-8 py-4 bg-cyan-600 hover:bg-cyan-700 text-white text-lg font-semibold rounded-lg transition-all hover:scale-105 shadow-lg shadow-cyan-500/25"
          >
            Start Free Trial
          </Link>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-slate-950 border-t border-slate-800 py-12 px-4">
        <div className="max-w-7xl mx-auto">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-8 mb-8">
            <div>
              <h3 className="text-lg font-bold text-slate-100 mb-4">Macro Mechanics</h3>
              <p className="text-slate-400 text-sm">
                Institutional-grade macro intelligence for traders and analysts.
              </p>
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-300 mb-3 uppercase tracking-wider">Product</h4>
              <ul className="space-y-2 text-sm text-slate-400">
                <li><a href="#pricing" className="hover:text-cyan-400 transition-colors">Pricing</a></li>
                <li><Link to="/login" className="hover:text-cyan-400 transition-colors">Login</Link></li>
                <li><Link to="/signup" className="hover:text-cyan-400 transition-colors">Sign Up</Link></li>
              </ul>
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-300 mb-3 uppercase tracking-wider">Resources</h4>
              <ul className="space-y-2 text-sm text-slate-400">
                <li><a href="#" className="hover:text-cyan-400 transition-colors">Documentation</a></li>
                <li><a href="#" className="hover:text-cyan-400 transition-colors">API Reference</a></li>
                <li><a href="#" className="hover:text-cyan-400 transition-colors">Blog</a></li>
              </ul>
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-300 mb-3 uppercase tracking-wider">Legal</h4>
              <ul className="space-y-2 text-sm text-slate-400">
                <li><a href="#" className="hover:text-cyan-400 transition-colors">Terms of Service</a></li>
                <li><a href="#" className="hover:text-cyan-400 transition-colors">Privacy Policy</a></li>
                <li><a href="#" className="hover:text-cyan-400 transition-colors">Contact</a></li>
              </ul>
            </div>
          </div>
          <div className="border-t border-slate-800 pt-8 text-center text-sm text-slate-500">
            <p>© {new Date().getFullYear()} Macro Mechanics. All rights reserved.</p>
            <p className="mt-2">Powered by FRED, CBOE, IBKR data</p>
          </div>
        </div>
      </footer>
    </div>
  )
}

