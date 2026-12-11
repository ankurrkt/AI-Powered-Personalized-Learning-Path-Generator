import { useState, type FormEvent } from 'react'
import { ArrowRight, ArrowUpRight, BookOpenCheck, LoaderCircle, Sparkles, Target, TrendingUp, WandSparkles } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { useHealth } from '../hooks/useHealth'
import { api } from '../services/api'
import AssessmentDashboard from '../components/AssessmentDashboard'
import SkillGapDashboard from '../components/SkillGapDashboard'
import '../journey.css'

export default function DashboardPage() {
  const health = useHealth()
  const auth = useAuth()
  const navigate = useNavigate()
  const profileEntry = auth.status === 'authenticated' ? '/profile/setup' : '/register'
  const today = new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(new Date()).toUpperCase()
  return (
    <>
      <section className="welcome-row">
        <div><div className="eyebrow"><span className="eyebrow-line" /> {today}</div><h1>Your future, <span>in focus.</span></h1><p className="welcome-copy">A little progress each day adds up to remarkable things.</p></div>
        <button className="button button-secondary" onClick={() => navigate(profileEntry)}><Sparkles size={16} /> Build my learning profile <ArrowRight size={15} /></button>
      </section>

      <section className="hero-card">
        <div className="hero-glow glow-one" /><div className="hero-glow glow-two" />
        <div className="hero-content"><div className="hero-kicker"><span><WandSparkles size={14} /> YOUR PERSONAL LEARNING SPACE</span><span className="pilot-tag">FOUNDATION PREVIEW</span></div><h2>Big goals begin with<br /><em>a clear next step.</em></h2><p>Share your skills, interests, and career goals to shape a learning journey that fits your life.</p><button className="button button-primary" onClick={() => navigate(profileEntry)}>Start with your goals <ArrowUpRight size={16} /></button><div className="hero-footnote"><span className="tiny-check">✓</span> Built around your pace, not someone else’s</div></div>
        <div className="hero-art" aria-hidden="true"><div className="orbit orbit-a" /><div className="orbit orbit-b" /><div className="orbit orbit-c" /><div className="orbit-center"><Target size={33} strokeWidth={1.5} /></div><div className="orbit-node node-a"><BookOpenCheck size={17} /></div><div className="orbit-node node-b"><Sparkles size={16} /></div><div className="orbit-node node-c"><TrendingUp size={17} /></div><div className="orbit-label label-a">YOUR GOAL</div><div className="orbit-label label-b">YOUR PACE</div></div>
      </section>

      {auth.status === 'authenticated' && <JourneyPrompt />}
      {auth.status === 'authenticated' && <SkillGapDashboard />}
      {auth.status === 'authenticated' && <AssessmentDashboard />}

      <footer className="dashboard-footer"><div className="health-check"><span className={`health-indicator ${health.status}`} />{health.status === 'loading' ? 'Connecting to your learning space…' : health.status === 'ready' ? 'Learning space connected' : health.message}{health.status === 'ready' && <span className="db-label">API & DATABASE READY</span>}</div><span>Designed for your journey <span className="footer-star">✳</span></span></footer>
    </>
  )
}

function JourneyPrompt() {
  const auth = useAuth()
  const navigate = useNavigate()
  const [goal, setGoal] = useState('')
  const [error, setError] = useState('')
  const [starting, setStarting] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (auth.status !== 'authenticated' || starting) return
    setError('')
    setStarting(true)
    try {
      await api.quickStartJourney(goal.trim(), auth.csrf)
      navigate('/path')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Your learning journey could not be created.')
    } finally {
      setStarting(false)
    }
  }

  return <section className="panel journey-quick-start">
    <div><div className="section-eyebrow">AI LEARNING PLANNER</div><h2>What do you want to learn or build?</h2><p>Describe your idea in your own words. AI maps it to a supported career, retrieves relevant learning resources, and creates a personalized path using your saved assessment evidence.</p></div>
    <form onSubmit={event => void submit(event)}>
      <label className="sr-only" htmlFor="journey-goal">Career goal</label>
      <input id="journey-goal" className="form-input" value={goal} onChange={event => setGoal(event.target.value)} maxLength={1200} placeholder="I want to build a data dashboard that helps local shops…" required />
      <button className="button button-primary" type="submit" disabled={starting || !goal.trim()}>{starting ? <LoaderCircle className="spin" size={16} /> : <Sparkles size={16} />}{starting ? 'Researching and building…' : 'Plan my learning path'}<ArrowRight size={14} /></button>
    </form>
    {error && <div className="form-alert journey-alert" role="alert">{error}</div>}
    <small>Uses the configured AI provider and approved indexed learning sources. Plans start with 1 hour a day, 5 days a week, and a 12-week target; adjust timing on your roadmap. Assessment scores stay deterministic.</small>
  </section>
}
