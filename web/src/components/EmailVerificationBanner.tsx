import { useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_URL || ''

export default function EmailVerificationBanner() {
  const { user, refreshUser } = useAuth()
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(
    null
  )

  if (!user || user.is_verified) {
    return null
  }

  const handleResend = async () => {
    setLoading(true)
    setMessage(null)

    try {
      await axios.post(`${API_BASE_URL}/api/auth/resend-verification`)
      setMessage({ type: 'success', text: 'Verification email sent! Check your inbox.' })
      await refreshUser()
    } catch (error: any) {
      setMessage({
        type: 'error',
        text: error.response?.data?.detail || 'Failed to send verification email',
      })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="bg-amber-500/20 border-b border-amber-500/50 px-4 py-3">
      <div className="max-w-7xl mx-auto flex items-center justify-between">
        <div className="flex items-center gap-3">
          <svg
            className="w-5 h-5 text-amber-400"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
            />
          </svg>
          <div>
            <p className="text-sm font-medium text-amber-300">
              Please verify your email address ({user.email})
            </p>
            {message && (
              <p
                className={`text-xs mt-1 ${
                  message.type === 'success' ? 'text-green-300' : 'text-red-300'
                }`}
              >
                {message.text}
              </p>
            )}
          </div>
        </div>
        <button
          onClick={handleResend}
          disabled={loading}
          className="px-4 py-1.5 text-sm bg-amber-600 hover:bg-amber-700 text-white font-medium rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {loading ? 'Sending...' : 'Resend Email'}
        </button>
      </div>
    </div>
  )
}

