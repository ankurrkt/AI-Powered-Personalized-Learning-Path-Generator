import { useEffect, useMemo, useState } from 'react'
import { Activity, BookOpen, ClipboardList, RefreshCw, Route, Search, ShieldCheck, Users } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { api } from '../services/api'
import type { AdminCounts, AdminLearnerRecord, AdminLearnerSummary } from '../types/api'
import '../admin.css'

export default function AdminPage() {
  const auth = useAuth()
  const [counts, setCounts] = useState<AdminCounts | null>(null)
  const [learners, setLearners] = useState<AdminLearnerSummary[]>([])
  const [total, setTotal] = useState(0)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [record, setRecord] = useState<AdminLearnerRecord | null>(null)
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [recordLoading, setRecordLoading] = useState(false)
  const [error, setError] = useState('')
  const [recordError, setRecordError] = useState('')
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    Promise.all([api.adminOverview(), api.adminLearners()])
      .then(([overview, result]) => {
        if (!active) return
        setCounts(overview.counts)
        setLearners(result.learners)
        setTotal(result.total)
        setSelectedId(current => current ?? result.learners[0]?.id ?? null)
      })
      .catch(reason => {
        if (active) setError(reason instanceof Error ? reason.message : 'Admin data could not be loaded.')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [refresh])

  useEffect(() => {
    if (selectedId === null) {
      setRecord(null)
      return
    }
    let active = true
    setRecordLoading(true)
    setRecordError('')
    api.adminLearner(selectedId)
      .then(result => { if (active) setRecord(result.learner) })
      .catch(reason => {
        if (active) setRecordError(reason instanceof Error ? reason.message : 'Learner record could not be loaded.')
      })
      .finally(() => { if (active) setRecordLoading(false) })
    return () => { active = false }
  }, [selectedId, refresh])

  const visibleLearners = useMemo(() => {
    const query = search.trim().toLocaleLowerCase()
    if (!query) return learners
    return learners.filter(learner => [
      learner.full_name, learner.email, learner.career_goal ?? '', learner.target_career ?? '',
    ].some(value => value.toLocaleLowerCase().includes(query)))
  }, [learners, search])

  async function loadMore() {
    setError('')
    try {
      const next = await api.adminLearners(50, learners.length)
      setLearners(current => [...current, ...next.learners])
      setTotal(next.total)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'More accounts could not be loaded.')
    }
  }

  if (auth.status === 'loading') return <div className="admin-state">Checking administrator access…</div>
  if (auth.status !== 'authenticated' || !auth.user.is_admin) {
    return <section className="admin-page"><div className="panel admin-denied"><ShieldCheck size={24} /><h1>Administrator access required</h1><p>This read-only portal is available only to authorized administrator accounts.</p></div></section>
  }

  return <section className="admin-page">
    <header className="admin-header">
      <div><div className="section-eyebrow">PLATFORM OVERSIGHT</div><h1>Admin portal<span>.</span></h1><p>Read-only account, assessment, roadmap, and learning-source status. Learner answers and passwords are never displayed.</p></div>
      <button className="button button-secondary" onClick={() => setRefresh(value => value + 1)} disabled={loading}><RefreshCw size={14} /> Refresh</button>
    </header>

    {error && <div className="admin-alert" role="alert">{error}</div>}
    {loading && !counts ? <div className="panel admin-state">Loading platform records…</div> : counts && <div className="admin-stat-grid">
      <article className="panel admin-stat"><Users size={18} /><small>ACCOUNTS</small><b>{counts.accounts}</b><em>{counts.admin_accounts} administrator accounts</em></article>
      <article className="panel admin-stat"><ClipboardList size={18} /><small>BASELINE ASSESSMENTS</small><b>{counts.submitted_baseline_assessments}</b><em>Across all learners</em></article>
      <article className="panel admin-stat"><Activity size={18} /><small>PRACTICE ASSESSMENTS</small><b>{counts.submitted_practice_assessments}</b><em>Excluded from readiness evidence</em></article>
      <article className="panel admin-stat"><Route size={18} /><small>LEARNING PATHS</small><b>{counts.roadmaps}</b><em>{counts.assessment_attempts} total assessment attempts</em></article>
      <article className="panel admin-stat"><BookOpen size={18} /><small>RAG KNOWLEDGE BASE</small><b>{counts.rag_sources}</b><em>{counts.rag_chunks} indexed source chunks</em></article>
    </div>}

    <div className="admin-workspace">
      <article className="panel admin-accounts">
        <div className="admin-panel-heading"><div><div className="section-eyebrow">ACCOUNT DIRECTORY</div><h2>Learners and administrators</h2></div><span className="admin-count">{learners.length} / {total}</span></div>
        <label className="admin-search"><Search size={15} /><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search loaded accounts" aria-label="Search accounts" /></label>
        {loading && !learners.length ? <p className="admin-empty">Loading accounts…</p> : visibleLearners.length ? <div className="admin-account-list">
          {visibleLearners.map(learner => <button key={learner.id} className={`admin-account ${selectedId === learner.id ? 'selected' : ''}`} onClick={() => setSelectedId(learner.id)}>
            <span className="admin-account-avatar">{learner.full_name.trim().charAt(0).toUpperCase() || 'U'}</span>
            <span className="admin-account-info"><b>{learner.full_name || 'Unnamed account'}</b><small>{learner.email}</small><small>{learner.target_career || learner.career_goal || 'Career goal not set'}</small></span>
            <span className="admin-account-summary"><b>{learner.mean_baseline_accuracy === null ? '—' : `${learner.mean_baseline_accuracy}%`}</b><small>{learner.submitted_baseline_assessments} baseline · {learner.roadmaps} paths</small>{learner.is_admin && <em>Admin</em>}</span>
          </button>)}
        </div> : <p className="admin-empty">{learners.length ? 'No loaded accounts match this search.' : 'No accounts found.'}</p>}
        {learners.length < total && <button className="admin-load-more" onClick={() => void loadMore()}>Load more accounts</button>}
      </article>

      <article className="panel admin-record">
        {recordLoading && <p className="admin-empty">Loading learner record…</p>}
        {recordError && <div className="admin-alert" role="alert">{recordError}</div>}
        {!recordLoading && !recordError && record && <>
          <div className="admin-panel-heading"><div><div className="section-eyebrow">LEARNER RECORD</div><h2>{record.full_name || 'Unnamed account'}</h2><p>{record.email}</p></div>{record.is_admin && <span className="admin-role-badge">Administrator</span>}</div>
          <div className="admin-record-summary"><div><small>CAREER GOAL</small><b>{record.target_career || record.career_goal || 'Not set'}</b></div><div><small>PROFILE SKILLS</small><b>{record.skills.length}</b></div></div>
          {record.skills.length > 0 && <div className="admin-skill-tags">{record.skills.map(skill => <span key={`${skill.name}-${skill.category}`}>{skill.name} · {skill.proficiency}</span>)}</div>}

          <section className="admin-record-section"><div className="admin-section-heading"><h3>Assessment history</h3><span>{record.assessments.length} latest attempts</span></div>
            {record.assessments.length ? <div className="admin-assessment-list">{record.assessments.map(attempt => <article className="admin-assessment" key={attempt.attempt_id}>
              <div className="admin-assessment-top"><div><b>{attempt.skill_name}</b><small>{attempt.submitted_at ? new Date(attempt.submitted_at).toLocaleString() : 'Not submitted'}</small></div><span className={attempt.is_practice ? 'admin-mode practice' : 'admin-mode'}>{attempt.is_practice ? 'Practice' : 'Baseline'}</span></div>
              <div className="admin-assessment-score"><b>{attempt.accuracy === null ? 'In progress' : `${attempt.accuracy}%`}</b><span>{attempt.proficiency ?? attempt.status}</span>{attempt.correct_count !== null && <small>{attempt.correct_count} / {attempt.question_count} served questions correct</small>}</div>
              {attempt.topics.length > 0 && <div className="admin-topic-list">{attempt.topics.map(topic => <span key={topic.topic}>{topic.topic}: {topic.accuracy}%</span>)}</div>}
            </article>)}</div> : <p className="admin-empty">No assessment attempts recorded for this account.</p>}
          </section>

          <section className="admin-record-section"><div className="admin-section-heading"><h3>Learning paths</h3><span>{record.roadmaps.length}</span></div>
            {record.roadmaps.length ? <div className="admin-path-list">{record.roadmaps.map(path => <article className="admin-path" key={path.id}><div><b>{path.title}</b><small>{path.career_goal || 'Career goal not set'} · {path.status}</small></div><span>{path.progress.progress_percent}%<small>{path.progress.completed_items}/{path.progress.total_items} modules</small></span></article>)}</div> : <p className="admin-empty">No learning paths created.</p>}
          </section>

          <section className="admin-record-section"><div className="admin-section-heading"><h3>Career skill-gap history</h3><span>{record.skill_gap_history.length}</span></div>
            {record.skill_gap_history.length ? <div className="admin-gap-list">{record.skill_gap_history.map(gap => <div className="admin-gap" key={gap.analysis_id}><b>{gap.career_title}</b><span>{gap.coverage_score === null ? 'Awaiting baseline evidence' : `${gap.coverage_score}% measured coverage`}</span><small>{gap.assessed_requirement_count}/{gap.total_requirement_count} requirements assessed · {new Date(gap.created_at).toLocaleDateString()}</small></div>)}</div> : <p className="admin-empty">No career skill-gap analyses recorded.</p>}
          </section>
        </>}
        {!recordLoading && !recordError && !record && learners.length === 0 && <p className="admin-empty">Create an account to see its learning record here.</p>}
      </article>
    </div>
  </section>
}
