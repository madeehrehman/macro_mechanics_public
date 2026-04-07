import { createContext, useContext, useState, useEffect, ReactNode } from 'react'
import axios from 'axios'

// Use relative URLs so nginx proxy handles routing to backend
// In production, nginx proxies /api/* to backend:8000
// For local dev without Docker, use http://localhost:8000
const API_BASE_URL = import.meta.env.VITE_API_URL || ''

interface User {
  id: number
  email: string
  username: string
  subscription_tier: string
  subscription_status: string
  is_active: boolean
  is_verified: boolean
  full_name: string | null
  company: string | null
  permissions: string[]
}

interface AuthContextType {
  user: User | null
  loading: boolean
  login: (username: string, password: string) => Promise<void>
  signup: (email: string, username: string, password: string, fullName?: string, company?: string) => Promise<void>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
  hasPermission: (permission: string) => boolean
  isAuthenticated: boolean
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  // Configure axios defaults
  useEffect(() => {
    const token = localStorage.getItem('access_token')
    if (token) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${token}`
    }

    // Load user on mount
    loadUser()
  }, [])

  const loadUser = async () => {
    try {
      const token = localStorage.getItem('access_token')
      if (!token) {
        setLoading(false)
        return
      }

      const response = await axios.get(`${API_BASE_URL}/api/auth/me`)
      setUser(response.data)
    } catch (error) {
      console.error('Failed to load user:', error)
      // Clear invalid token
      localStorage.removeItem('access_token')
      localStorage.removeItem('refresh_token')
      delete axios.defaults.headers.common['Authorization']
    } finally {
      setLoading(false)
    }
  }

  const login = async (username: string, password: string) => {
    const formData = new FormData()
    formData.append('username', username)
    formData.append('password', password)

    const response = await axios.post(`${API_BASE_URL}/api/auth/login`, formData, {
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
    })

    const { access_token, refresh_token } = response.data
    localStorage.setItem('access_token', access_token)
    localStorage.setItem('refresh_token', refresh_token)
    axios.defaults.headers.common['Authorization'] = `Bearer ${access_token}`

    // Load user info
    await refreshUser()
  }

  const signup = async (
    email: string,
    username: string,
    password: string,
    fullName?: string,
    company?: string
  ) => {
    await axios.post(`${API_BASE_URL}/api/auth/signup`, {
      email,
      username,
      password,
      full_name: fullName,
      company,
    })

    // Auto-login after signup
    await login(username, password)
  }

  const logout = async () => {
    try {
      await axios.post(`${API_BASE_URL}/api/auth/logout`)
    } catch (error) {
      console.error('Logout error:', error)
    } finally {
      localStorage.removeItem('access_token')
      localStorage.removeItem('refresh_token')
      delete axios.defaults.headers.common['Authorization']
      setUser(null)
    }
  }

  const refreshUser = async () => {
    try {
      const response = await axios.get(`${API_BASE_URL}/api/auth/me`)
      setUser(response.data)
    } catch (error) {
      console.error('Failed to refresh user:', error)
      // Try to refresh token
      await refreshAccessToken()
    }
  }

  const refreshAccessToken = async () => {
    try {
      const refreshToken = localStorage.getItem('refresh_token')
      if (!refreshToken) {
        throw new Error('No refresh token')
      }

      const response = await axios.post(`${API_BASE_URL}/api/auth/refresh`, {
        refresh_token: refreshToken,
      })

      const { access_token } = response.data
      localStorage.setItem('access_token', access_token)
      axios.defaults.headers.common['Authorization'] = `Bearer ${access_token}`

      // Retry loading user
      await refreshUser()
    } catch (error: any) {
      console.error('Failed to refresh token:', error)
      // If it's a 401, the token is invalid - clear everything
      if (error.response?.status === 401) {
        // Clear tokens and logout
        localStorage.removeItem('access_token')
        localStorage.removeItem('refresh_token')
        delete axios.defaults.headers.common['Authorization']
        setUser(null)
        // Don't retry - token is invalid
        return
      }
      // For other errors, clear tokens anyway to be safe
      localStorage.removeItem('access_token')
      localStorage.removeItem('refresh_token')
      delete axios.defaults.headers.common['Authorization']
      setUser(null)
    }
  }

  const hasPermission = (permission: string): boolean => {
    if (!user) return false
    return user.permissions.includes(permission)
  }

  const isAuthenticated = user !== null

  // Set up axios interceptor to refresh token on 401
  useEffect(() => {
    const interceptor = axios.interceptors.response.use(
      (response) => response,
      async (error) => {
        // Only retry once, and only for 401 errors
        if (error.response?.status === 401 && !error.config._retry) {
          error.config._retry = true
          try {
            await refreshAccessToken()
            // Only retry if we successfully got a new token
            if (localStorage.getItem('access_token')) {
              return axios(error.config)
            }
          } catch (refreshError) {
            // Refresh failed, don't retry
            console.error('Token refresh failed, redirecting to login')
          }
        }
        return Promise.reject(error)
      }
    )

    return () => {
      axios.interceptors.response.eject(interceptor)
    }
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        login,
        signup,
        logout,
        refreshUser,
        hasPermission,
        isAuthenticated,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}

