import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { apiRequest, setApiSession } from '../api/client'

export interface User {
  id: number
  username: string
  role: 'admin' | 'viewer'
  is_active: boolean
  created_at: string
}

interface AuthContextValue {
  user: User | null
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

function isUser(value: unknown): value is User {
  return typeof value === 'object' && value !== null
    && 'id' in value && typeof value.id === 'number'
    && 'username' in value && typeof value.username === 'string'
    && 'role' in value && (value.role === 'admin' || value.role === 'viewer')
    && 'is_active' in value && value.is_active === true
    && 'created_at' in value && typeof value.created_at === 'string'
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const generation = useRef(0)
  const loginController = useRef<AbortController | null>(null)

  const logout = useCallback(() => {
    generation.current += 1
    loginController.current?.abort()
    loginController.current = null
    setApiSession(null, null)
    setUser(null)
  }, [])

  useEffect(() => () => {
    generation.current += 1
    loginController.current?.abort()
    setApiSession(null, null)
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    loginController.current?.abort()
    const controller = new AbortController()
    loginController.current = controller
    const attempt = ++generation.current
    const response = await apiRequest('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
      signal: controller.signal,
    }, { public: true })
    if (!response.ok) throw new Error(response.status === 401 ? 'Invalid username or password.' : 'Unable to sign in. Please try again.')
    const data: unknown = await response.json()
    if (typeof data !== 'object' || data === null || !('access_token' in data) || typeof data.access_token !== 'string') {
      throw new Error('Unable to sign in. Please try again.')
    }
    const profile = await apiRequest('/auth/me', { signal: controller.signal }, { token: data.access_token })
    if (!profile.ok) throw new Error('Unable to sign in. Please try again.')
    const value: unknown = await profile.json()
    if (!isUser(value)) throw new Error('Unable to sign in. Please try again.')
    if (attempt !== generation.current || controller.signal.aborted) return
    setApiSession(data.access_token, logout)
    setUser(value)
    loginController.current = null
  }, [logout])

  return <AuthContext.Provider value={{ user, login, logout }}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('AuthProvider is required.')
  return context
}
