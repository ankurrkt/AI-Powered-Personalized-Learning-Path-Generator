import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

export default function GuestRoute({ children }: { children: ReactNode }) {
  const auth = useAuth()
  if (auth.status === 'loading') return <div className="auth-check-screen"><div className="loading-orbit" /><p>Checking your learning space…</p></div>
  if (auth.status === 'authenticated') return <Navigate to="/profile" replace />
  return children
}
