import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../services/api'
import type { UserIdentity } from '../types/api'

type AuthState =
  | { status: 'loading'; user: null; csrf: null; error: null }
  | { status: 'anonymous'; user: null; csrf: null; error: null }
  | { status: 'authenticated'; user: UserIdentity; csrf: string; error: null }
  | { status: 'error'; user: null; csrf: null; error: string }

type AuthContextValue = AuthState & {
  refresh: () => Promise<void>
  login: (email: string, password: string) => Promise<void>
  register: (fullName: string, email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading', user: null, csrf: null, error: null })

  const refresh = useCallback(async () => {
    setState({ status: 'loading', user: null, csrf: null, error: null })
    try {
      const session = await api.session()
      setState(session.authenticated
        ? { status: 'authenticated', user: session.user, csrf: session.csrf_token, error: null }
        : { status: 'anonymous', user: null, csrf: null, error: null })
    } catch (error) {
      setState({ status: 'error', user: null, csrf: null, error: error instanceof Error ? error.message : 'Unable to check your session.' })
    }
  }, [])

  useEffect(() => { void refresh() }, [refresh])

  const acceptCredentials = useCallback((result: { user: UserIdentity; csrf_token: string }) => {
    setState({ status: 'authenticated', user: result.user, csrf: result.csrf_token, error: null })
  }, [])
  const login = useCallback(async (email: string, password: string) => acceptCredentials(await api.login({ email, password })), [acceptCredentials])
  const register = useCallback(async (fullName: string, email: string, password: string) => acceptCredentials(await api.register({ full_name: fullName, email, password })), [acceptCredentials])
  const logout = useCallback(async () => {
    if (state.status !== 'authenticated') return
    await api.logout(state.csrf)
    setState({ status: 'anonymous', user: null, csrf: null, error: null })
  }, [state])

  const value = useMemo(() => ({ ...state, refresh, login, register, logout }), [state, refresh, login, register, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within AuthProvider')
  return context
}
