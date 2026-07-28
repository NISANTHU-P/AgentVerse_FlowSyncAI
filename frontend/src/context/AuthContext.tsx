import React, { createContext, useContext, useState, useCallback, useEffect } from 'react'
import type { UserResponse } from '@/types'
import { authApi, setTokens, clearTokens } from '@/api/auth'

interface AuthContextValue {
  user: UserResponse | null
  isAuthenticated: boolean
  isLoading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (payload: { full_name: string; email: string; password: string; timezone?: string }) => Promise<void>
  logout: () => Promise<void>
  setUser: (user: UserResponse) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUserState] = useState<UserResponse | null>(() => {
    try {
      const stored = localStorage.getItem('user')
      return stored ? JSON.parse(stored) : null
    } catch {
      return null
    }
  })
  const [isLoading, setIsLoading] = useState(false)

  const setUser = useCallback((u: UserResponse) => {
    setUserState(u)
    localStorage.setItem('user', JSON.stringify(u))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    setIsLoading(true)
    try {
      const response = await authApi.login(email, password)
      setTokens(response.data.access_token, response.data.refresh_token)
      setUser(response.user)
    } finally {
      setIsLoading(false)
    }
  }, [setUser])

  const register = useCallback(async (payload: { full_name: string; email: string; password: string; timezone?: string }) => {
    setIsLoading(true)
    try {
      const response = await authApi.register(payload)
      setTokens(response.data.access_token, response.data.refresh_token)
      setUser(response.user)
    } finally {
      setIsLoading(false)
    }
  }, [setUser])

  const logout = useCallback(async () => {
    const refreshToken = localStorage.getItem('refresh_token')
    if (refreshToken) {
      try {
        await authApi.logout(refreshToken)
      } catch {
        // ignore errors on logout
      }
    }
    clearTokens()
    localStorage.removeItem('user')
    setUserState(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, isAuthenticated: !!user, isLoading, login, register, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
