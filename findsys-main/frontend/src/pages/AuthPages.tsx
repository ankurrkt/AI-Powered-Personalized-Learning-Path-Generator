import { useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, BrainCircuit, Eye, EyeOff, LockKeyhole, Mail, UserRound } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

function AuthShell({ children, eyebrow, title, subtitle }: { children: React.ReactNode; eyebrow: string; title: string; subtitle: string }) {
  return <main className="auth-page"><div className="auth-decoration decor-left" /><div className="auth-decoration decor-right" /><header className="auth-top"><Link className="brand auth-brand" to="/"><span className="brand-mark"><BrainCircuit size={19} /></span><span>orbit<span className="brand-dot">.</span></span></Link><Link className="auth-back" to="/"><ArrowLeft size={14} /> Back to overview</Link></header><section className="auth-card"><div className="auth-card-kicker">{eyebrow}</div><h1>{title}</h1><p className="auth-subtitle">{subtitle}</p>{children}</section><footer className="auth-footer">A learning space designed around you <span>✳</span></footer></main>
}

export function RegisterPage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (password !== confirm) { setError('Those passwords don’t match yet.'); return }
    setBusy(true)
    try {
      await auth.register(fullName.trim(), email.trim(), password)
      navigate('/profile/setup', { replace: true })
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Account creation failed. Try again.')
    } finally { setBusy(false) }
  }

  return <AuthShell eyebrow="YOUR NEXT CHAPTER STARTS HERE" title="Create your space." subtitle="One account. A learning journey shaped around where you want to go."><form className="auth-form" onSubmit={submit}>
    {error && <div className="form-alert" role="alert">{error}</div>}
    <label className="field-label">Full name<div className="input-wrap"><UserRound size={16} /><input autoComplete="name" required maxLength={120} value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="How should we call you?" /></div></label>
    <label className="field-label">Email address<div className="input-wrap"><Mail size={16} /><input type="email" autoComplete="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" /></div></label>
    <label className="field-label">Password<div className="input-wrap"><LockKeyhole size={16} /><input type={showPassword ? 'text' : 'password'} autoComplete="new-password" required minLength={10} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 10 characters" /><button type="button" className="input-action" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={15} /> : <Eye size={15} />}</button></div><small className="field-help">Use 10 or more characters.</small></label>
    <label className="field-label">Confirm password<div className="input-wrap"><LockKeyhole size={16} /><input type={showPassword ? 'text' : 'password'} autoComplete="new-password" required minLength={10} maxLength={128} value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder="Type it again" /></div></label>
    <button className="button button-primary auth-submit" disabled={busy}>{busy ? 'Creating your account…' : 'Create account'} <ArrowRight size={16} /></button>
    <p className="auth-switch">Already have a space? <Link to="/login">Sign in</Link></p>
  </form></AuthShell>
}

export function LoginPage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const destination = (location.state as { from?: string } | null)?.from ?? '/profile'

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await auth.login(email.trim(), password)
      navigate(destination, { replace: true })
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Sign in failed. Try again.')
    } finally { setBusy(false) }
  }

  return <AuthShell eyebrow="WELCOME BACK" title="Pick up where you left off." subtitle="Sign in to continue building your learning profile."><form className="auth-form" onSubmit={submit}>
    {error && <div className="form-alert" role="alert">{error}</div>}
    <label className="field-label">Email address<div className="input-wrap"><Mail size={16} /><input type="email" autoComplete="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" /></div></label>
    <label className="field-label">Password<div className="input-wrap"><LockKeyhole size={16} /><input type={showPassword ? 'text' : 'password'} autoComplete="current-password" required maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Your password" /><button type="button" className="input-action" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={15} /> : <Eye size={15} />}</button></div></label>
    <button className="button button-primary auth-submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'} <ArrowRight size={16} /></button>
    <p className="auth-switch">New to Orbit? <Link to="/register">Create your account</Link></p>
  </form></AuthShell>
}
