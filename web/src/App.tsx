import { BrowserRouter, Routes, Route, NavLink, Navigate, useNavigate } from 'react-router-dom'
import { useState, useRef, useEffect } from 'react'
import { AuthProvider } from './contexts/AuthContext'
import WealthEffect from './pages/WealthEffect'
import MoneySupply from './pages/MoneySupply'
import EconomicPlumbing from './pages/EconomicPlumbing'
import LiquidityMap from './pages/LiquidityMap'
// import RLMarketRegimes from './pages/RLMarketRegimes' // Experimental, disabled
import YieldCurve from './pages/YieldCurve'
import Login from './pages/Login'
import Signup from './pages/Signup'
import VerifyEmail from './pages/VerifyEmail'
import ChangePassword from './pages/ChangePassword'
import ForgotPassword from './pages/ForgotPassword'
import ResetPassword from './pages/ResetPassword'
import Subscription from './pages/Subscription'
import Landing from './pages/Landing'
import Communities from './pages/Communities'
import CommunityDetail from './pages/CommunityDetail'
import ChartLab from './pages/ChartLab'
import ProtectedRoute from './components/ProtectedRoute'
import DesktopRecommended from './components/DesktopRecommended'
import EmailVerificationBanner from './components/EmailVerificationBanner'
import Watermark, { CopyrightFooter } from './components/Watermark'
import { useAuth } from './contexts/AuthContext'

// Navigation items
const NAV_ITEMS = [
  {
    path: '/economic-plumbing',
    label: 'Total View',
    emoji: '🔧',
    description: 'Productivity • Asset Integrity • Liquidity • Solvency',
    color: 'cyan',
  },
  {
    path: '/yield-curve',
    label: 'Yield Complex',
    emoji: '📊',
    description: 'Spreads • Inversion • Recession Signals',
    color: 'rose',
  },
  {
    path: '/money-supply',
    label: 'Liquidity Dynamics',
    emoji: '💵',
    description: 'M2 • Velocity • Net Liquidity • Multiplier',
    color: 'green',
    beta: true,
  },
  {
    path: '/liquidity-map',
    label: 'Market Dynamics',
    emoji: '🗺️',
    description: 'Rule-Based • 13 Regimes • Production',
    color: 'purple',
    beta: true,
  },
  {
    path: '/wealth-effect',
    label: 'Wealth Dynamics',
    emoji: '💰',
    description: 'US Household Wealth • Valuations • Risk Metrics',
    color: 'amber',
  },
  {
    path: '/communities',
    label: 'Communities',
    emoji: '👥',
    description: 'Join discussions • Share insights • Connect',
    color: 'cyan',
  },
  {
    path: '/chart-lab',
    label: 'Macro Assistant',
    emoji: '📈',
    description: 'Conversational chart builder • Ask & plot',
    color: 'violet',
    beta: true,
  },
]

// User Profile Dropdown Component
function UserProfileDropdown() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [isOpen, setIsOpen] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }

    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside)
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [isOpen])

  const handleMenuItemClick = (path: string) => {
    navigate(path)
    setIsOpen(false)
  }

  const handleLogout = () => {
    logout()
    setIsOpen(false)
  }

  const getTierColor = (tier: string) => {
    if (tier === 'premium') return 'bg-cyan-600/20 text-cyan-300 border-cyan-500/50'
    return 'bg-slate-800 text-slate-300 border-slate-700'
  }

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center gap-2 px-2 md:px-3 py-2 rounded-lg bg-slate-800/50 hover:bg-slate-800 border border-slate-700 transition-colors"
      >
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 md:w-8 md:h-8 rounded-full bg-slate-700 flex items-center justify-center text-xs md:text-sm font-semibold text-slate-300">
            {user?.username?.charAt(0).toUpperCase() || 'U'}
          </div>
          <div className="hidden sm:block text-left">
            <div className="text-xs md:text-sm font-medium text-slate-200">{user?.username}</div>
            <div className="text-xs text-slate-400 capitalize">{user?.subscription_tier || 'free'}</div>
          </div>
        </div>
        <svg
          className={`w-4 h-4 text-slate-400 transition-transform ${isOpen ? 'rotate-180' : ''}`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {isOpen && (
        <div className="absolute right-0 mt-2 w-56 md:w-56 sm:w-64 bg-slate-900 border border-slate-700 rounded-lg shadow-xl z-50 overflow-hidden">
          {/* User Info Header */}
          <div className="px-4 py-3 border-b border-slate-700">
            <div className="text-sm font-medium text-slate-200">{user?.username}</div>
            <div className="text-xs text-slate-400 mt-1">{user?.email}</div>
            <div className="mt-2">
              <span className={`inline-flex items-center px-2 py-1 rounded text-xs font-medium border ${getTierColor(user?.subscription_tier || 'free')}`}>
                {user?.subscription_tier === 'premium' ? '⭐ Premium' : 'Free'}
              </span>
            </div>
          </div>

          {/* Menu Items */}
          <div className="py-1">
            <button
              onClick={() => handleMenuItemClick('/subscription')}
              className="w-full text-left px-4 py-2 text-sm text-slate-300 hover:bg-slate-800 transition-colors flex items-center gap-2"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z" />
              </svg>
              Subscription
            </button>
            <button
              onClick={() => handleMenuItemClick('/change-password')}
              className="w-full text-left px-4 py-2 text-sm text-slate-300 hover:bg-slate-800 transition-colors flex items-center gap-2"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 7a2 2 0 012 2m4 0a6 6 0 01-7.743 5.743L11 17H9v2H7v2H4a1 1 0 01-1-1v-2.586a1 1 0 01.293-.707l5.964-5.964A6 6 0 1121 9z" />
              </svg>
              Change Password
            </button>
          </div>

          {/* Logout */}
          <div className="border-t border-slate-700 py-1">
            <button
              onClick={handleLogout}
              className="w-full text-left px-4 py-2 text-sm text-red-400 hover:bg-slate-800 transition-colors flex items-center gap-2"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
              </svg>
              Logout
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

// Main Layout with Top Header
function Layout({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  return (
    <div className="h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Header */}
      <header className="flex-shrink-0 bg-slate-900 border-b border-slate-800 px-3 md:px-4 py-2">
        <div className="flex items-center justify-between">
          {/* Left: Logo/Brand */}
          <div className="flex items-center">
            <h1 className="text-lg md:text-xl font-bold text-slate-200 font-mono tracking-tight">
              dabuntu
            </h1>            
          </div>

          {/* Desktop Navigation + Auth - Hidden on mobile */}
          <div className="hidden md:flex items-center gap-4">
            <nav className="flex items-center gap-2">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  className={({ isActive }) =>
                    `px-4 py-2 rounded-lg transition-all flex items-center gap-2 ${
                      isActive
                        ? item.color === 'cyan'
                          ? 'bg-cyan-600/20 border border-cyan-500/50 text-white'
                          : item.color === 'amber'
                          ? 'bg-amber-600/20 border border-amber-500/50 text-white'
                          : item.color === 'purple'
                          ? 'bg-purple-600/20 border border-purple-500/50 text-white'
                          : item.color === 'violet'
                          ? 'bg-violet-600/20 border border-violet-500/50 text-white'
                          : item.color === 'rose'
                          ? 'bg-rose-600/20 border border-rose-500/50 text-white'
                          : 'bg-green-600/20 border border-green-500/50 text-white'
                        : 'bg-slate-800/50 border border-transparent text-slate-400 hover:bg-slate-800 hover:text-slate-200'
                    }`
                  }
                >
                  <div className="text-sm 2xl:text-base font-semibold">{item.label}</div>
                  {item.beta && (
                    <span className="px-1 py-0.5 bg-orange-600/20 text-orange-400 text-[6px] 2xl:text-[7px] font-semibold rounded border border-orange-500/50">
                      BETA
                    </span>
                  )}
                </NavLink>
              ))}
            </nav>

            {/* Auth Section */}
            <div className="flex items-center gap-3 border-l border-slate-700 pl-4">
              {isAuthenticated ? (
                <UserProfileDropdown />
              ) : (
                <>
                  <NavLink
                    to="/login"
                    className="px-3 py-1 text-sm bg-slate-800 hover:bg-slate-700 rounded transition-colors"
                  >
                    Login
                  </NavLink>
                  <NavLink
                    to="/signup"
                    className="px-3 py-1 text-sm bg-cyan-600 hover:bg-cyan-700 rounded transition-colors"
                  >
                    Sign Up
                  </NavLink>
                </>
              )}
            </div>
          </div>

          {/* Mobile: Hamburger Menu + Auth */}
          <div className="flex md:hidden items-center gap-2">
            {isAuthenticated ? (
              <UserProfileDropdown />
            ) : (
              <>
                <NavLink
                  to="/login"
                  className="px-2 py-1.5 text-xs bg-slate-800 hover:bg-slate-700 rounded transition-colors"
                >
                  Login
                </NavLink>
                <NavLink
                  to="/signup"
                  className="px-2 py-1.5 text-xs bg-cyan-600 hover:bg-cyan-700 rounded transition-colors"
                >
                  Sign Up
                </NavLink>
              </>
            )}
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-2 rounded-lg bg-slate-800/50 hover:bg-slate-800 border border-slate-700 transition-colors"
              aria-label="Toggle menu"
            >
              <svg
                className="w-6 h-6 text-slate-200"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                {mobileMenuOpen ? (
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                ) : (
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
                )}
              </svg>
            </button>
          </div>
        </div>

        {/* Mobile Menu Drawer */}
        {mobileMenuOpen && (
          <div className="md:hidden border-t border-slate-800 mt-2 pt-2 pb-2">
            <nav className="flex flex-col gap-1">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    `px-4 py-3 rounded-lg transition-all flex items-center gap-2 ${
                      isActive
                        ? item.color === 'cyan'
                          ? 'bg-cyan-600/20 border border-cyan-500/50 text-white'
                          : item.color === 'amber'
                          ? 'bg-amber-600/20 border border-amber-500/50 text-white'
                          : item.color === 'purple'
                          ? 'bg-purple-600/20 border border-purple-500/50 text-white'
                          : item.color === 'violet'
                          ? 'bg-violet-600/20 border border-violet-500/50 text-white'
                          : item.color === 'rose'
                          ? 'bg-rose-600/20 border border-rose-500/50 text-white'
                          : 'bg-green-600/20 border border-green-500/50 text-white'
                        : 'bg-slate-800/50 border border-transparent text-slate-400 hover:bg-slate-800 hover:text-slate-200'
                    }`
                  }
                >
                  <span className="text-lg">{item.emoji}</span>
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <div className="text-sm font-semibold">{item.label}</div>
                      {item.beta && (
                        <span className="px-1 py-0.5 bg-orange-600/20 text-orange-400 text-[6px] font-semibold rounded border border-orange-500/50">
                          BETA
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500">{item.description}</div>
                  </div>
                </NavLink>
              ))}
            </nav>
          </div>
        )}
      </header>

      {/* Email Verification Banner */}
      {isAuthenticated && <EmailVerificationBanner />}

      {/* Main Content Area with Watermark */}
      <main className="flex-1 overflow-auto relative">
        {/* Subtle overlay watermark - only in production */}
        <Watermark 
          enabled={import.meta.env.PROD}
          mode="overlay"
          opacity={0.05}
          fontSize={17}
          text="Asanee AI"
          showCopyright={true}
        />
        {children}
      </main>

      {/* Footer Copyright */}
      <CopyrightFooter 
        company="Asanee AI"
        additionalText="Proprietary Data Visualization"
      />
    </div>
  )
}

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Landing Page (public, no layout) */}
          <Route path="/" element={<Landing />} />
          
          {/* Auth Routes (no layout) */}
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route
            path="/subscription"
            element={
              <ProtectedRoute>
                <Subscription />
              </ProtectedRoute>
            }
          />
          <Route
            path="/change-password"
            element={
              <ProtectedRoute>
                <ChangePassword />
              </ProtectedRoute>
            }
          />

          {/* Protected Routes (with layout) */}
          <Route
            path="/*"
            element={
              <Layout>
                <Routes>
                  {/* Default to Economic Plumbing */}
                  <Route path="/dashboard" element={<Navigate to="/economic-plumbing" replace />} />
                  <Route
                    path="/economic-plumbing"
                    element={
                      <ProtectedRoute>
                        <DesktopRecommended>
                          <EconomicPlumbing />
                        </DesktopRecommended>
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/wealth-effect"
                    element={
                      <ProtectedRoute>
                        <DesktopRecommended>
                          <WealthEffect />
                        </DesktopRecommended>
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/yield-curve"
                    element={
                      <ProtectedRoute requirePermission="yield_curve:view">
                        <DesktopRecommended>
                          <YieldCurve />
                        </DesktopRecommended>
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/liquidity-map"
                    element={
                      <ProtectedRoute requirePermission="regime:view">
                        <DesktopRecommended>
                          <LiquidityMap />
                        </DesktopRecommended>
                      </ProtectedRoute>
                    }
                  />
                  {/* RL Market Regimes - Premium Feature */}
                  {/* <Route
                    path="/rl-market-regimes"
                    element={
                      <ProtectedRoute requirePermission="rl_regime:view">
                        <DesktopRecommended>
                          <RLMarketRegimes />
                        </DesktopRecommended>
                      </ProtectedRoute>
                    }
                  /> */}
                  <Route
                    path="/money-supply"
                    element={
                      <ProtectedRoute requirePermission="money_supply:view">
                        <DesktopRecommended>
                          <MoneySupply />
                        </DesktopRecommended>
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/communities"
                    element={
                      <ProtectedRoute>
                        <Communities />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/chart-lab"
                    element={
                      <ProtectedRoute>
                        <DesktopRecommended>
                          <ChartLab />
                        </DesktopRecommended>
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/communities/:id"
                    element={
                      <ProtectedRoute>
                        <CommunityDetail />
                      </ProtectedRoute>
                    }
                  />
                </Routes>
              </Layout>
            }
          />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
