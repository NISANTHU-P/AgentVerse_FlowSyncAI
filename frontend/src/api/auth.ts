import { apiClient, setTokens, clearTokens } from './client'
import type { AuthResponse, TokenResponse, UserResponse, UserUpdate, PasswordChange } from '@/types'

export const authApi = {
  register: async (payload: {
    full_name: string
    email: string
    password: string
    timezone?: string
  }): Promise<AuthResponse> => {
    const { data } = await apiClient.post<AuthResponse>('/auth/register', payload)
    return data
  },

  login: async (email: string, password: string): Promise<AuthResponse> => {
    const { data } = await apiClient.post<AuthResponse>('/auth/login', { email, password })
    return data
  },

  refresh: async (refreshToken: string): Promise<TokenResponse> => {
    const { data } = await apiClient.post<TokenResponse>('/auth/refresh', {
      refresh_token: refreshToken,
    })
    return data
  },

  logout: async (refreshToken: string): Promise<void> => {
    await apiClient.post('/auth/logout', { refresh_token: refreshToken })
    clearTokens()
  },
}

export const userApi = {
  getMe: async (): Promise<UserResponse> => {
    const { data } = await apiClient.get<{ data: UserResponse }>('/users/me')
    return data.data!
  },

  updateMe: async (payload: UserUpdate): Promise<UserResponse> => {
    const { data } = await apiClient.patch<{ data: UserResponse }>('/users/me', payload)
    return data.data!
  },

  changePassword: async (payload: PasswordChange): Promise<void> => {
    await apiClient.post('/users/me/password', payload)
  },

  deactivateAccount: async (): Promise<void> => {
    await apiClient.delete('/users/me')
    clearTokens()
  },
}

export { setTokens, clearTokens }
