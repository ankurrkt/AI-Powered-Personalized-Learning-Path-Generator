import { useEffect, useState, type FormEvent } from 'react'
import { BookOpen, LoaderCircle, Map, Send } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { api } from '../services/api'
import '../rag.css'
import '../course-learning.css'

const examples = [
  'Teach me Python from the basics through building a useful project',
  'I want to learn machine learning and build a classifier',
  'Create a React course that takes me from fundamentals to a full-stack app',
]

const errorText = (error: unknown) => error instanceof Error
  ? error.message : 'The course planner could not complete this request.'

export default function ResourcesPage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const [goal, setGoal] = useState('')
  const [loading, setLoading] = useState(false)
  const [sourceStatus, setSourceStatus] = useState<{ ready: boolean; indexed_source_count: number } | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    void api.ragStatus()
      .then(result => setSourceStatus({
        ready: result.ready,
        indexed_source_count: result.indexed_source_count,
      }))
      .catch(() => setSourceStatus(null))
  }, [])

  async function createCourse(event: FormEvent) {
    event.preventDefault()
    const request = goal.trim()
    if (!request || loading || auth.status !== 'authenticated') return
    setError('')
    setLoading(true)
    try {
      const result = await api.generateCourse(request, auth.csrf)
      const notice = result.cache_hit
        ? 'A matching cached syllabus is ready. Continue from your current stage.'
        : 'Your new course map is ready. Complete each stage assessment to unlock the next one.'
      navigate('/path', { state: { learningNotice: notice } })
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setLoading(false)
    }
  }

  return <div className="course-planner-page">
    <header className="course-planner-heading">
      <div className="section-eyebrow">LEARNING PLANNER</div>
      <h1>Tell us what you want to learn<span>.</span></h1>
      <p>Build a course with trusted references, a downloadable syllabus for every stage, and a complete assessment at each step.</p>
    </header>

    <section className="panel course-chat-panel">
      <div className="course-chat-brand">
        <span className="course-chat-mark"><BookOpen size={18} /></span>
        <div><b>Your course planner</b><small>A clear route from first steps to a finished project</small></div>
        <div className={`course-source-status ${sourceStatus?.ready ? 'is-ready' : ''}`} role="status">
          <span />{sourceStatus?.ready ? `${sourceStatus.indexed_source_count} approved source sites` : 'RAG source library unavailable'}
        </div>
      </div>
      <div className="course-chat-intro">
        <div className="course-chat-icon"><BookOpen size={22} /></div>
        <h2>What would you like to learn?</h2>
        <p>Describe a skill, course, or project. We’ll shape it into practical stages using approved learning resources.</p>
        <div className="course-goal-examples">
          {examples.map(example => <button key={example} type="button" onClick={() => setGoal(example)}>{example}</button>)}
        </div>
      </div>
      <form className="course-goal-form" onSubmit={event => void createCourse(event)}>
        <label className="sr-only" htmlFor="course-goal">Your learning goal</label>
        <textarea
          id="course-goal"
          value={goal}
          onChange={event => setGoal(event.target.value)}
          onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }
          }}
          maxLength={1200}
          rows={3}
          placeholder="For example: I want to learn data science well enough to build and explain a prediction project…"
          required
        />
        <button className="button button-primary" type="submit" disabled={loading || !goal.trim()}>
          {loading ? <LoaderCircle className="spin" size={16} /> : <Send size={15} />}
          {loading ? 'Researching and building your course…' : 'Build my learning map'}
          {!loading && <Map size={15} />}
        </button>
      </form>
      {error && <div className="rag-error" role="alert">{error}</div>}
      {!sourceStatus?.ready && <div className="rag-index-notice">Course plans and stage exams need the configured model provider and an indexed approved-source library. Check the backend's RAG settings and sync the approved sources first.</div>}
      <p className="course-planner-note">Every stage includes a PDF syllabus with its objectives and trusted references, 20 multiple-choice questions, and one AI-reviewed coding question. After you submit, the RAG learning assistant can explain your topic-level strengths and areas to improve using approved documentation. Pass to unlock the next stage. YouTube recommendations appear after a server-side YouTube Data API key is configured; no video or course is scraped or copied.</p>
    </section>
  </div>
}
