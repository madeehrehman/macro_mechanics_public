import { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

interface ProtectedRouteProps {
  children: ReactNode
  requireAuth?: boolean
  requirePermission?: string
}

export default function ProtectedRoute({
  children,
  requireAuth = true,
  requirePermission,
}: ProtectedRouteProps) {
  const { isAuthenticated, loading, hasPermission } = useAuth()

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-slate-400">Loading...</div>
      </div>
    )
  }

  if (requireAuth && !isAuthenticated) {
    return <Navigate to="/login" replace />
  }

  if (requirePermission && !hasPermission(requirePermission)) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-center max-w-md px-4">
          <h2 className="text-2xl font-bold text-slate-200 mb-4">Premium Feature</h2>
          <p className="text-slate-400 mb-6">
            This feature requires a Premium subscription. Upgrade to access Yield Curve, Liquidity Dynamics, and Market Dynamics.
          </p>
          <div className="flex gap-4 justify-center">
            <a
              href="/subscription"
              className="inline-block px-6 py-2 bg-cyan-600 hover:bg-cyan-700 text-white font-semibold rounded-lg transition-colors"
            >
              Upgrade to Premium
            </a>
            <a
              href="/"
              className="inline-block px-6 py-2 bg-slate-700 hover:bg-slate-600 text-white font-semibold rounded-lg transition-colors"
            >
              Go Back
            </a>
          </div>
        </div>
      </div>
    )
  }

  return <>{children}</>
}

