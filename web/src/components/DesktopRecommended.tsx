import { ReactNode, useState, useEffect } from 'react'
import { useIsMobile } from '../hooks/useIsMobile'

interface DesktopRecommendedProps {
  children: ReactNode
  /**
   * Minimum width in pixels to show desktop content
   * Default: 1024px (tablets and below see message)
   */
  minWidth?: number
}

const BYPASS_KEY = 'capital-dynamics-mobile-bypass'

/**
 * Component that shows a "Desktop Recommended" message on mobile/small screens
 * while allowing full access on desktop. Perfect for complex dashboards designed
 * for large monitors.
 * 
 * Users can bypass the check if they want to view on mobile anyway.
 */
export default function DesktopRecommended({ 
  children, 
  minWidth = 1024 
}: DesktopRecommendedProps) {
  const isMobile = useIsMobile()
  const [bypassMobile, setBypassMobile] = useState(false)

  useEffect(() => {
    // Check if user has previously bypassed mobile check
    const saved = localStorage.getItem(BYPASS_KEY)
    if (saved === 'true') {
      setBypassMobile(true)
    }
  }, [])

  const handleBypass = () => {
    localStorage.setItem(BYPASS_KEY, 'true')
    setBypassMobile(true)
  }

  const handleReset = () => {
    localStorage.removeItem(BYPASS_KEY)
    setBypassMobile(false)
  }

  // Show desktop content if: desktop OR user bypassed mobile check
  if (!isMobile || bypassMobile) {
    return (
      <>
        {children}
        {/* Show "Back to Desktop View" banner on mobile if bypassed */}
        {isMobile && bypassMobile && (
          <div className="fixed bottom-4 left-4 right-4 md:left-auto md:right-4 md:w-80 z-50 bg-amber-900/90 border border-amber-700 rounded-lg p-3 shadow-lg">
            <div className="flex items-start justify-between gap-2">
              <div className="flex-1">
                <p className="text-sm font-semibold text-amber-100 mb-1">
                  Viewing Desktop Experience on Mobile
                </p>
                <p className="text-xs text-amber-200/80">
                  Some features may not work optimally. For best experience, use a desktop browser.
                </p>
              </div>
              <button
                onClick={handleReset}
                className="text-amber-200 hover:text-white text-xs underline shrink-0"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}
      </>
    )
  }

  // Show desktop recommended message
  if (isMobile) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center px-4 py-8">
        <div className="max-w-md w-full text-center">
          {/* Icon */}
          <div className="text-6xl mb-6">🖥️</div>
          
          {/* Title */}
          <h1 className="text-2xl md:text-3xl font-bold text-slate-100 mb-4">
            Desktop Experience Recommended
          </h1>
          
          {/* Description */}
          <p className="text-slate-300 text-base md:text-lg mb-6 leading-relaxed">
            dabuntu dashboards are designed for desktop browsers to provide 
            the best experience with our rich, interactive charts and analytics.
          </p>
          
          <div className="bg-slate-900/50 border border-slate-800 rounded-lg p-4 mb-6">
            <p className="text-slate-400 text-sm mb-3">
              <strong className="text-slate-200">Recommended:</strong>
            </p>
            <ul className="text-left text-sm text-slate-400 space-y-2">
              <li className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">✓</span>
                <span>Desktop or laptop browser (Chrome, Firefox, Safari, Edge)</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">✓</span>
                <span>Minimum screen width: 1280px</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">✓</span>
                <span>Optimal resolution: 1920x1080 or higher</span>
              </li>
            </ul>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <a
              href="/"
              className="px-6 py-3 bg-cyan-600 hover:bg-cyan-700 text-white font-semibold rounded-lg transition-colors"
            >
              Return to Home
            </a>
            <button
              onClick={handleBypass}
              className="px-6 py-3 bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold rounded-lg transition-colors border border-slate-700"
            >
              Continue on Mobile Anyway
            </button>
          </div>

          {/* Footer Note */}
          <p className="text-xs text-slate-500 mt-6">
            Mobile access for account management and basic features is available, 
            but full dashboard functionality requires a desktop browser.
          </p>
        </div>
      </div>
    )
  }

  return <>{children}</>
}

