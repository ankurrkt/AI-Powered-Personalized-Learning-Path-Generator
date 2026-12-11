import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

export default function ProtectedRoute({ children }: { children: ReactNode }) {
  const auth = useAuth()
  const location = useLocation()
  if (auth.status === 'loading') return <div className="auth-check-screen"><div className="loading-orbit" /><p>Checking your learning space…</p></div>
  if (auth.status === 'error') return <div className="auth-check-screen"><p>{auth.error}</p><button className="button button-secondary" onClick={() => void auth.refresh()}>Try again</button></div>
  if (auth.status === 'anonymous') return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return children
}
