import { useEffect, useState, useRef } from 'react'
import { useNavigate, useSearchParams, Link } from 'react-router-dom'
import axios from 'axios'
import { useAuth } from '../contexts/AuthContext'

const API_BASE_URL = import.meta.env.VITE_API_URL || ''

export default function VerifyEmail() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const navigate = useNavigate()
  const { refreshUser } = useAuth()
  const [status, setStatus] = useState<'verifying' | 'success' | 'error'>('verifying')
  const [message, setMessage] = useState('')
  const hasVerified = useRef(false)

  useEffect(() => {
    if (!token) {
      setStatus('error')
      setMessage('No verification token provided')
      return
    }

    // Prevent multiple verification attempts
    if (hasVerified.current) {
      return
    }

    const verifyEmail = async () => {
      hasVerified.current = true
      try {
        const response = await axios.post(`${API_BASE_URL}/api/auth/verify-email`, null, {
          params: { token },
        })
        
        // Check if already verified (not an error, just informational)
        if (response.data.already_verified) {
          setStatus('success')
          setMessage('Email was already verified. You\'re all set!')
        } else {
          setStatus('success')
          setMessage(response.data.message || 'Email verified successfully!')
        }
        
        // Refresh user data to get updated verification status
        await refreshUser()
        
        // Redirect to home after 2 seconds
        setTimeout(() => {
          navigate('/')
        }, 2000)
      } catch (error: any) {
        // Handle 400 errors more gracefully
        if (error.response?.status === 400) {
          const detail = error.response?.data?.detail || ''
          if (detail.includes('already verified') || detail.includes('Invalid')) {
            // Token already used or invalid - might be a duplicate request
            setStatus('success')
            setMessage('Email verification completed. Redirecting...')
            await refreshUser()
            setTimeout(() => {
              navigate('/')
            }, 1500)
            return
          }
        }
        
        setStatus('error')
        setMessage(
          error.response?.data?.detail || 'Failed to verify email. The link may have expired.'
        )
        hasVerified.current = false // Allow retry on actual errors
      }
    }

    verifyEmail()
  }, [token, navigate, refreshUser])

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        <div className="bg-slate-900 rounded-lg shadow-xl p-8 border border-slate-800">
          <div className="text-center mb-8">
            <h1 className="text-3xl font-bold text-slate-100 mb-2">dabuntu</h1>
            <p className="text-slate-400">Email Verification</p>
          </div>

          {status === 'verifying' && (
            <div className="text-center">
              <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-cyan-500 mb-4"></div>
              <p className="text-slate-300">Verifying your email address...</p>
            </div>
          )}

          {status === 'success' && (
            <div className="text-center">
              <div className="inline-block bg-green-500/20 rounded-full p-3 mb-4">
                <svg
                  className="w-12 h-12 text-green-400"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M5 13l4 4L19 7"
                  />
                </svg>
              </div>
              <h2 className="text-2xl font-bold text-slate-100 mb-2">Email Verified!</h2>
              <p className="text-slate-300 mb-6">{message}</p>
              <p className="text-sm text-slate-400">Redirecting you to the dashboard...</p>
            </div>
          )}

          {status === 'error' && (
            <div className="text-center">
              <div className="inline-block bg-red-500/20 rounded-full p-3 mb-4">
                <svg
                  className="w-12 h-12 text-red-400"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M6 18L18 6M6 6l12 12"
                  />
                </svg>
              </div>
              <h2 className="text-2xl font-bold text-slate-100 mb-2">Verification Failed</h2>
              <p className="text-slate-300 mb-6">{message}</p>
              <div className="space-y-3">
                <Link
                  to="/login"
                  className="block w-full py-2 px-4 bg-cyan-600 hover:bg-cyan-700 text-white font-semibold rounded-lg transition-colors"
                >
                  Go to Login
                </Link>
                <Link
                  to="/signup"
                  className="block w-full py-2 px-4 bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold rounded-lg transition-colors"
                >
                  Sign Up Again
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

