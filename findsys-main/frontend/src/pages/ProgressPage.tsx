import { useEffect, useMemo, useState } from 'react'
import { ArrowRight, BarChart3, BrainCircuit, Compass, Target, TrendingUp } from 'lucide-react'
import { Link } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../services/api'
import type { AssessmentHistoryItem, LearningRoadmap, SkillAnalysis, SkillGapHistoryItem } from '../types/api'
import '../progress.css'

export default function ProgressPage() {
  const [history, setHistory] = useState<AssessmentHistoryItem[]>([])
  const [analysis, setAnalysis] = useState<SkillAnalysis | null>(null)
  const [gapHistory, setGapHistory] = useState<SkillGapHistoryItem[]>([])
  const [roadmap, setRoadmap] = useState<LearningRoadmap | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([api.assessmentHistory(), api.skillAnalysis(), api.skillGapHistory(), api.latestRoadmap()])
      .then(([assessments, skills, gaps, latestPath]) => {
        setHistory(assessments.history)
        setAnalysis(skills)
        setGapHistory(gaps.history)
        setRoadmap(latestPath.roadmap)
      })
      .catch(reason => setError(reason instanceof Error ? reason.message : 'Progress data could not be loaded.'))
      .finally(() => setLoading(false))
  }, [])

  const baseline = useMemo(() => history.filter(row => !row.is_practice && row.status === 'submitted' && row.accuracy !== null), [history])
  const practices = useMemo(() => history.filter(row => row.is_practice && row.status === 'submitted'), [history])
  const scoreTrend = useMemo(() => baseline.slice(0, 20).reverse().map((row, index) => ({
    label: `${new Date(row.started_at).toLocaleDateString()} · ${row.skill_name}`,
    attempt: index + 1,
    accuracy: row.accuracy,
  })), [baseline])
  const repeatedSkillChanges = useMemo(() => {
    const groups = new Map<string, AssessmentHistoryItem[]>()
    for (const row of baseline) groups.set(row.skill_key, [...(groups.get(row.skill_key) ?? []), row])
    return [...groups.values()].filter(rows => rows.length > 1).map(rows => ({
      skill: rows[0].skill_name,
      change: Number((rows[0].accuracy! - rows[1].accuracy!).toFixed(2)),
    }))
  }, [baseline])
  const averageChange = repeatedSkillChanges.length
    ? Number((repeatedSkillChanges.reduce((sum, row) => sum + row.change, 0) / repeatedSkillChanges.length).toFixed(2))
    : null
  const weakTopics = useMemo(() => {
    const latestBySkill = new Map<string, AssessmentHistoryItem>()
    for (const row of baseline) if (!latestBySkill.has(row.skill_key)) latestBySkill.set(row.skill_key, row)
    return [...latestBySkill.values()]
      .flatMap(row => row.topic_performance.filter(topic => topic.accuracy < 70).map(topic => ({ ...topic, skill: row.skill_name })))
      .sort((left, right) => left.accuracy - right.accuracy)
      .slice(0, 8)
  }, [baseline])
  const coverageTrend = useMemo(() => gapHistory.filter(row => row.coverage_score !== null).slice(0, 12).reverse().map((row, index) => ({
    label: `${new Date(row.created_at).toLocaleDateString()} · ${row.career_title}`,
    analysis: index + 1,
    coverage: row.coverage_score,
  })), [gapHistory])

  if (loading) return <div className="progress-state">Loading your learning statistics…</div>
  if (error) return <div className="progress-state progress-error" role="alert">{error}</div>

  return <section className="progress-page">
    <header className="progress-header"><div><div className="section-eyebrow">EVIDENCE OVER TIME</div><h1>Your progress<span>.</span></h1><p>Scores are calculated from submitted answers. Practice tests are shown separately and never change career-readiness evidence.</p></div><Link className="button button-secondary" to="/assessments/history">Assessment history <ArrowRight size={14} /></Link></header>
    <div className="progress-stat-grid">
      <article className="panel progress-stat"><BrainCircuit size={18} /><small>ASSESSED SKILLS</small><b>{analysis?.skills_assessed_count ?? 0}<span> / {analysis?.total_skills ?? 0}</span></b><em>Latest eligible result per skill</em></article>
      <article className="panel progress-stat"><Target size={18} /><small>MEAN ACCURACY</small><b>{analysis?.overall_accuracy === null || analysis?.overall_accuracy === undefined ? '—' : `${analysis.overall_accuracy}%`}</b><em>Average of latest baseline scores</em></article>
      <article className="panel progress-stat"><TrendingUp size={18} /><small>REPEAT-SKILL CHANGE</small><b>{averageChange === null ? '—' : `${averageChange > 0 ? '+' : ''}${averageChange} pp`}</b><em>{repeatedSkillChanges.length ? `Across ${repeatedSkillChanges.length} skills retested` : 'Retake a skill to measure change'}</em></article>
      <article className="panel progress-stat"><Compass size={18} /><small>ROADMAP</small><b>{roadmap ? `${roadmap.progress.progress_percent}%` : '—'}</b><em>{roadmap ? `${roadmap.progress.completed_items} of ${roadmap.progress.total_items} modules complete` : 'Create a learning path to track modules'}</em></article>
    </div>
    <div className="progress-chart-grid">
      <article className="panel progress-chart-card"><div className="panel-heading"><div><div className="section-eyebrow">BASELINE ASSESSMENTS</div><h2>Score history</h2></div><BarChart3 size={18} /></div>{scoreTrend.length ? <div className="progress-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={scoreTrend} margin={{ top: 8, right: 12, left: -16, bottom: 4 }}><CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} /><XAxis dataKey="attempt" tick={{ fill: 'var(--muted)', fontSize: 10 }} axisLine={false} tickLine={false} /><YAxis domain={[0, 100]} tick={{ fill: 'var(--muted)', fontSize: 10 }} axisLine={false} tickLine={false} /><Tooltip labelFormatter={label => scoreTrend.find(row => row.attempt === Number(label))?.label ?? String(label)} formatter={(value) => [`${value}%`, 'Accuracy']} contentStyle={{ background: 'var(--panel)', border: '1px solid var(--border)', borderRadius: 9, color: 'var(--text)' }} /><Line type="monotone" dataKey="accuracy" name="Accuracy" stroke="var(--text)" strokeWidth={2.5} dot={{ r: 3 }} connectNulls /></LineChart></ResponsiveContainer></div> : <p className="progress-empty">Complete a baseline assessment to begin a score trend.</p>}<small className="progress-chart-note">Each point is a separate skill assessment; compare repeated attempts for the same skill rather than treating this as a single standardized exam. {practices.length} practice attempts are excluded.</small></article>
      <article className="panel progress-chart-card"><div className="panel-heading"><div><div className="section-eyebrow">CAREER FIT</div><h2>Measured coverage</h2></div><Target size={18} /></div>{coverageTrend.length ? <div className="progress-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={coverageTrend} margin={{ top: 8, right: 12, left: -16, bottom: 4 }}><CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} /><XAxis dataKey="analysis" tick={{ fill: 'var(--muted)', fontSize: 10 }} axisLine={false} tickLine={false} /><YAxis domain={[0, 100]} tick={{ fill: 'var(--muted)', fontSize: 10 }} axisLine={false} tickLine={false} /><Tooltip labelFormatter={label => coverageTrend.find(row => row.analysis === Number(label))?.label ?? String(label)} formatter={(value) => [value == null ? 'No measured coverage' : `${value}%`, 'Coverage']} contentStyle={{ background: 'var(--panel)', border: '1px solid var(--border)', borderRadius: 9, color: 'var(--text)' }} /><Line type="monotone" dataKey="coverage" name="Measured coverage" stroke="var(--muted)" strokeWidth={2.5} dot={{ r: 3 }} connectNulls /></LineChart></ResponsiveContainer></div> : <p className="progress-empty">{gapHistory.length ? 'Complete baseline assessments to see measured career coverage.' : 'Run a career skill-gap analysis to begin tracking measured coverage.'}</p>}<small className="progress-chart-note">Coverage is based only on current assessment evidence and is not hiring probability. Different career roles may have different requirement weights.</small></article>
    </div>
    <div className="progress-detail-grid">
      <article className="panel progress-list"><div className="panel-heading"><div><div className="section-eyebrow">CURRENT FOCUS</div><h2>Lowest-scoring skills</h2></div><Link className="text-link" to="/assessments">Assess skills <ArrowRight size={13} /></Link></div>{analysis?.weakest_skills.length ? analysis.weakest_skills.map(skill => <div className="progress-row" key={skill.skill_key}><span>{skill.skill_name}</span><b>{skill.accuracy}%</b><small>{skill.proficiency}</small></div>) : <p className="progress-empty">Complete baseline assessments to identify measured focus areas.</p>}</article>
      <article className="panel progress-list"><div className="panel-heading"><div><div className="section-eyebrow">TOPIC BREAKDOWN</div><h2>Topics to review</h2></div></div>{weakTopics.length ? weakTopics.map(row => <div className="progress-row" key={`${row.skill}-${row.topic}`}><span><b>{row.topic}</b><small>{row.skill} · {row.question_count} questions</small></span><strong>{row.accuracy}%</strong></div>) : <p className="progress-empty">No latest-result topic is below 70%, or no completed baseline assessment is available.</p>}</article>
    </div>
    <p className="progress-footnote">Score calculation: awarded marks ÷ available marks on questions served. Unreached questions are excluded; incomplete or expired attempts and mock practice results do not update career-readiness analysis.</p>
  </section>
}
