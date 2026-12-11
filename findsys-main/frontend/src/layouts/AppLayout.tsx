import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { BookOpen, Compass, LogOut, Menu, Moon, Sun, X } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'

const nav = [
  { label: 'Course planner', to: '/', icon: BookOpen },
  { label: 'Learning map', to: '/path', icon: Compass },
]

export default function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [light, setLight] = useState(() => localStorage.getItem('orbit-theme') !== 'dark')
  const [logoutError, setLogoutError] = useState('')
  const auth = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const navigationState = location.state as { learningNotice?: unknown } | null
  const learningNotice = typeof navigationState?.learningNotice === 'string'
    ? navigationState.learningNotice : ''

  useEffect(() => {
    document.documentElement.dataset.theme = light ? 'light' : 'dark'
  }, [light])

  function toggleTheme() {
    const next = !light
    setLight(next)
    localStorage.setItem('orbit-theme', next ? 'light' : 'dark')
  }

  async function signOut() {
    setLogoutError('')
    try { await auth.logout(); navigate('/login', { replace: true }) }
    catch (error) { setLogoutError(error instanceof Error ? error.message : 'Could not sign out. Try again.') }
  }

  const profileHref = auth.status === 'authenticated' ? '/profile' : '/login'
  const profileName = auth.status === 'authenticated' ? auth.user.full_name : 'Sign in'
  const profileInitial = profileName.trim().charAt(0).toUpperCase() || 'S'
  const pageTitle = location.pathname === '/path' ? 'Learning map'
    : location.pathname.startsWith('/course-assessment/') ? 'Stage assessment'
      : location.pathname.startsWith('/profile') ? 'Account'
        : 'Course planner'

  return (
    <div className="app-shell">
      {mobileOpen && <button aria-label="Close navigation" className="mobile-scrim" onClick={() => setMobileOpen(false)} />}
      <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
        <div className="brand"><div className="brand-mark"><BookOpen size={19} strokeWidth={2} /></div><span>orbit<span className="brand-dot">.</span></span><button className="icon-button sidebar-close" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18} /></button></div>
        <nav className="side-nav" aria-label="Learning navigation">
          {nav.map(({ label, to, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} onClick={() => setMobileOpen(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><Icon size={17} strokeWidth={1.8} /><span>{label}</span></NavLink>)}
        </nav>
      </aside>
      <main className="main-area">
        <header className="topbar"><button className="icon-button menu-trigger" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Menu size={20} /></button><div className="breadcrumb"><span>Orbit</span><span className="crumb-slash">/</span><b>{pageTitle}</b></div><div className="topbar-actions"><div className="phase-pill"><span className="status-dot" /> {pageTitle === 'Learning map' ? 'Stage-by-stage learning' : pageTitle === 'Stage assessment' ? 'Assessment and review' : 'A plan for your next step'}</div><button className="icon-button theme-toggle" onClick={toggleTheme} aria-label={`Switch to ${light ? 'dark' : 'light'} theme`}>{light ? <Moon size={17} /> : <Sun size={17} />}</button>{auth.status === 'authenticated' && <button className="signout-button" onClick={() => void signOut()}><LogOut size={14} /> Sign out</button>}<Link className="top-avatar" to={profileHref} aria-label={auth.status === 'authenticated' ? 'Open account settings' : 'Sign in'}>{profileInitial}</Link></div></header>
        {logoutError && <div className="layout-error" role="alert">{logoutError}</div>}
        {learningNotice && <div className="copilot-action-notice" role="status"><BookOpen size={14} /><span>{learningNotice}</span></div>}
        <div className="page-content"><Outlet /></div>
      </main>
    </div>
  )
}
