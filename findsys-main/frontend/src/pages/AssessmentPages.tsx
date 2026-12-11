import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Award, BookOpenCheck, BrainCircuit, Check, Clock3, History, LoaderCircle, RotateCcw, Send, ShieldCheck, Target, TriangleAlert } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useAuth } from '../contexts/AuthContext'
import { ApiError, api } from '../services/api'
import type { AssessmentAttempt, AssessmentHistoryItem, AssessmentResult, AssessmentSkill, SkillAnalysis } from '../types/api'
import '../assessment-mode.css'

function PageState({ message, error, retry }: { message: string; error?: boolean; retry?: () => void }) {
  return <div className="assessment-state">{error ? <TriangleAlert size={22} /> : <LoaderCircle className="spin" size={22} />}<p>{message}</p>{retry && <button className="button button-secondary" onClick={retry}>Try again</button>}</div>
}

function AssessmentHeader({ eyebrow, title, copy }: { eyebrow: string; title: string; copy: string }) {
  return <header className="assessment-header"><div className="section-eyebrow">{eyebrow}</div><h1>{title}<span>.</span></h1><p>{copy}</p></header>
}

export function AssessmentSkillsPage() {
  const [skills, setSkills] = useState<AssessmentSkill[]>([])
  const [analysis, setAnalysis] = useState<SkillAnalysis | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  async function load() {
    setLoading(true); setError('')
    try { const [catalog, summary] = await Promise.all([api.assessmentSkills(), api.skillAnalysis()]); setSkills(catalog.skills); setAnalysis(summary) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load assessments.') }
    finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])
  const groups = useMemo(() => skills.reduce<Record<string, AssessmentSkill[]>>((acc, skill) => { (acc[skill.category] ??= []).push(skill); return acc }, {}), [skills])
  if (loading) return <PageState message="Loading your assessment catalog…" />
  if (error) return <PageState message={error} error retry={() => void load()} />
  return <section className="assessment-page">
    <AssessmentHeader eyebrow="KNOW YOUR STARTING POINT" title="Skill assessments" copy="Check your current understanding with a short, adaptive quiz. Your answers stay private until you submit." />
    <div className="assessment-summary-strip"><div><BrainCircuit size={19} /><span><b>{analysis?.skills_assessed_count ?? 0}</b><small>skills assessed</small></span></div><div><Target size={19} /><span><b>{analysis?.overall_accuracy == null ? '—' : `${analysis.overall_accuracy}%`}</b><small>average accuracy</small></span></div><div><BookOpenCheck size={19} /><span><b>18</b><small>curated skill banks</small></span></div><Link className="text-link" to="/assessments/history">View history <ArrowRight size={14} /></Link></div>
    {Object.entries(groups).map(([category, entries]) => <div className="assessment-group" key={category}><div className="assessment-group-title"><div><div className="section-eyebrow">CURATED QUESTION BANK</div><h2>{category}</h2></div><span>{entries.length} skills</span></div><div className="assessment-skill-grid">{entries.map(skill => <article className="assessment-skill-card" key={skill.skill_key}><div className="assessment-skill-top"><span className="assessment-skill-icon"><BrainCircuit size={17} /></span><span className={`assessment-level ${skill.last_proficiency ? 'assessed' : ''}`}>{skill.last_proficiency ?? 'Not assessed'}</span></div><h3>{skill.name}</h3><p>{skill.description}</p><div className="assessment-card-meta"><span><BookOpenCheck size={13} /> {skill.question_count} curated questions</span>{skill.last_accuracy !== null && <span>{skill.last_accuracy}% last score</span>}</div><Link className="button button-secondary assessment-start" to={`/assessments/${skill.skill_key}/start`}>{skill.last_accuracy === null ? 'Start assessment' : 'Assess again'} <ArrowRight size={14} /></Link></article>)}</div></div>)}
  </section>
}

export function AssessmentInstructionsPage() {
  const { skillKey = '' } = useParams()
  const [skill, setSkill] = useState<AssessmentSkill | null>(null)
  const [duration, setDuration] = useState(20)
  const [mode, setMode] = useState<'baseline' | 'practice'>('baseline')
  const [loading, setLoading] = useState(true)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const auth = useAuth(); const navigate = useNavigate()
  useEffect(() => { api.assessmentSkills().then(result => setSkill(result.skills.find(row => row.skill_key === skillKey) ?? null)).catch(e => setError(e.message)).finally(() => setLoading(false)) }, [skillKey])
  async function start() {
    if (auth.status !== 'authenticated') return
    setStarting(true); setError('')
    try { const response = await api.startAssessment(skillKey, duration, auth.csrf, mode); navigate(`/assessments/attempt/${response.attempt.attempt_id}`) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not start this assessment.') }
    finally { setStarting(false) }
  }
  if (loading) return <PageState message="Preparing assessment details…" />
  if (!skill) return <PageState message={error || 'Assessment skill was not found.'} error />
  return <section className="assessment-page assessment-instructions"><Link className="back-link" to="/assessments"><ArrowLeft size={15} /> All assessments</Link><div className="assessment-instruction-card"><div className="assessment-instruction-icon"><BrainCircuit size={24} /></div><div className="section-eyebrow">ASSESSMENT BRIEF</div><h1>{skill.name}<span>.</span></h1><p>{skill.description}</p><div className="assessment-facts"><div><BookOpenCheck size={16} /><span><b>15 questions</b><small>balanced across three difficulty levels</small></span></div><div><Clock3 size={16} /><span><b>Adaptive quiz</b><small>difficulty responds to answer streaks</small></span></div><div><ShieldCheck size={16} /><span><b>Private until submit</b><small>correct answers and explanations are withheld</small></span></div></div><fieldset className="assessment-mode-choice"><legend>Assessment mode</legend><label><input type="radio" name="assessment-mode" value="baseline" checked={mode === 'baseline'} onChange={() => setMode('baseline')} /><span><b>Baseline assessment</b><small>Eligible results update your career skill-gap analysis.</small></span></label><label><input type="radio" name="assessment-mode" value="practice" checked={mode === 'practice'} onChange={() => setMode('practice')} /><span><b>Mock practice test</b><small>Get a score and answer review; practice is excluded from readiness stats.</small></span></label></fieldset><label className="duration-label" htmlFor="duration">Time limit</label><select id="duration" className="assessment-select" value={duration} onChange={e => setDuration(Number(e.target.value))}><option value={15}>15 minutes</option><option value={20}>20 minutes</option><option value={30}>30 minutes</option></select>{error && <div className="form-alert" role="alert">{error}</div>}<button className="button button-primary assessment-begin" disabled={starting} onClick={() => void start()}>{starting ? <LoaderCircle className="spin" size={16} /> : <Check size={16} />} {starting ? 'Starting…' : mode === 'practice' ? 'Start mock test' : 'Begin assessment'} <ArrowRight size={15} /></button><small className="assessment-note">If you already have an active attempt in this mode for this skill, it will resume automatically.</small></div></section>
}

export function AssessmentQuizPage() {
  const { attemptId = '' } = useParams(); const id = Number(attemptId)
  const [attempt, setAttempt] = useState<AssessmentAttempt | null>(null)
  const [loading, setLoading] = useState(true); const [saving, setSaving] = useState(false); const [error, setError] = useState(''); const [confirm, setConfirm] = useState(false); const [seconds, setSeconds] = useState(0)
  const auth = useAuth(); const navigate = useNavigate()
  async function load() { setLoading(true); setError(''); try { const data = await api.assessmentQuestions(id); setAttempt(data.attempt); setSeconds(data.attempt.remaining_seconds) } catch (e) { if (e instanceof ApiError && e.message.includes('already been submitted')) { navigate(`/assessments/results/${id}`, { replace: true }); return } setError(e instanceof Error ? e.message : 'Could not load this assessment.') } finally { setLoading(false) } }
  useEffect(() => { if (Number.isInteger(id) && id > 0) void load(); else { setError('Invalid assessment attempt.'); setLoading(false) } }, [id])
  useEffect(() => { if (!attempt || attempt.status !== 'in_progress') return; const timer = window.setInterval(() => setSeconds(value => Math.max(0, value - 1)), 1000); return () => window.clearInterval(timer) }, [attempt?.attempt_id, attempt?.status])
  const [index, setIndex] = useState(0)
  const question = attempt?.questions[index]
  async function choose(option: string) {
    if (!attempt || !question || auth.status !== 'authenticated' || saving) return
    setSaving(true); setError('')
    try { const data = await api.answerAssessment(attempt.attempt_id, question.question_id, option, auth.csrf); setAttempt(data.attempt); if (index === attempt.questions.length - 1 && data.attempt.questions.length > attempt.questions.length) setIndex(index + 1) }
    catch (e) { setError(e instanceof Error ? e.message : 'Your answer could not be saved.') }
    finally { setSaving(false) }
  }
  async function submit() {
    if (!attempt || auth.status !== 'authenticated' || saving) return
    setSaving(true); setError('')
    try { await api.submitAssessment(attempt.attempt_id, auth.csrf); navigate(`/assessments/results/${attempt.attempt_id}`, { replace: true }) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not submit your assessment.') }
    finally { setSaving(false); setConfirm(false) }
  }
  useEffect(() => { if (seconds === 0 && attempt?.status === 'in_progress' && !loading) void submit() }, [seconds, attempt?.status, loading])
  if (loading) return <PageState message="Loading your assessment…" />
  if (error && !attempt) return <PageState message={error} error retry={() => void load()} />
  if (!attempt || !question) return <PageState message="No questions are available for this attempt." error />
  const answered = attempt.questions.filter(row => row.selected_answer).length
  const minutes = Math.floor(seconds / 60).toString().padStart(2, '0'); const secs = (seconds % 60).toString().padStart(2, '0')
  return <section className="assessment-page quiz-page"><div className="quiz-topline"><div><div className="section-eyebrow">{attempt.is_practice ? 'MOCK PRACTICE' : 'SKILL CHECK'} · {attempt.skill_name.toUpperCase()}</div><h1>{attempt.is_practice ? 'Practice test' : 'Your assessment'}<span>.</span></h1></div><div className={`quiz-timer ${seconds < 120 ? 'timer-warning' : ''}`}><Clock3 size={17} /><span>{minutes}:{secs}<small>remaining</small></span></div></div><div className="quiz-progress-row"><span>Question {index + 1} of {attempt.target_question_count}</span><span>{answered} answered</span></div><div className="quiz-progress-track"><span style={{ width: `${Math.min(attempt.questions.length / attempt.target_question_count * 100, 100)}%` }} /></div><div className="quiz-layout"><aside className="quiz-question-nav"><h3>Questions</h3><div>{Array.from({ length: attempt.target_question_count }, (_, i) => { const q = attempt.questions[i]; return <button key={i} className={`${index === i ? 'current' : ''} ${q?.selected_answer ? 'answered' : ''}`} disabled={!q} onClick={() => setIndex(i)} aria-label={`Question ${i + 1}${q?.selected_answer ? ', answered' : ''}`}>{i + 1}</button> })}</div><p><span className="quiz-legend answered-legend" /> Answered <span className="quiz-legend current-legend" /> Current</p><small>Difficulty adapts as you answer. Correctness is not shown until submission.</small></aside><article className="panel quiz-question-card"><div className="quiz-question-meta"><span>QUESTION {question.order.toString().padStart(2, '0')}</span><span className={`difficulty-chip ${question.difficulty}`}>{question.difficulty}</span><span>{question.topic}</span></div><h2>{question.prompt}</h2><div className="quiz-options">{question.options.map((option, optionIndex) => { const key = String.fromCharCode(65 + optionIndex); return <button key={key} className={`quiz-option ${question.selected_answer === key ? 'selected' : ''}`} onClick={() => void choose(key)} disabled={saving}><span>{key}</span><b>{option}</b>{question.selected_answer === key && <Check size={17} />}</button> })}</div>{error && <div className="form-alert" role="alert">{error}</div>}<div className="quiz-controls"><button className="button button-secondary" disabled={index === 0 || saving} onClick={() => setIndex(index - 1)}><ArrowLeft size={15} /> Previous</button><button className="button button-secondary" disabled={index >= attempt.questions.length - 1 || saving} onClick={() => setIndex(index + 1)}>Next <ArrowRight size={15} /></button><button className="button button-primary" disabled={saving} onClick={() => setConfirm(true)}><Send size={14} /> Submit {attempt.is_practice ? 'practice' : 'assessment'}</button></div></article></div>{confirm && <div className="assessment-modal-backdrop"><div className="assessment-modal" role="dialog" aria-modal="true" aria-labelledby="submit-title"><div className="section-eyebrow">FINAL CHECK</div><h2 id="submit-title">Submit your {attempt.is_practice ? 'practice test' : 'assessment'}?</h2><p>You have answered {answered} of {attempt.questions.length} served question{attempt.questions.length === 1 ? '' : 's'}. Unanswered questions count as zero. Your score and explanations will be available after submission.{attempt.is_practice ? ' Practice results do not affect your career readiness statistics.' : ''}</p><div><button className="button button-secondary" onClick={() => setConfirm(false)}>Keep working</button><button className="button button-primary" disabled={saving} onClick={() => void submit()}>{saving ? 'Submitting…' : 'Submit now'}</button></div></div></div>}</section>
}

export function AssessmentResultPage() {
  const { attemptId = '' } = useParams(); const [result, setResult] = useState<AssessmentResult | null>(null); const [error, setError] = useState(''); const [loading, setLoading] = useState(true)
  async function load() { setLoading(true); setError(''); try { setResult((await api.assessmentResult(Number(attemptId))).result) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load results.') } finally { setLoading(false) } }
  useEffect(() => { void load() }, [attemptId])
  if (loading) return <PageState message="Calculating your result…" />
  if (error || !result) return <PageState message={error || 'Result not found.'} error retry={() => void load()} />
  const topics = result.topic_performance
  const band = result.proficiency[0].toUpperCase() + result.proficiency.slice(1)
  return (
    <section className="assessment-page">
      <div className="result-heading">
        <div>
          <div className="section-eyebrow">{result.is_practice ? 'MOCK PRACTICE COMPLETE' : 'ASSESSMENT COMPLETE'}</div>
          <h1>{result.skill_name}<span> results.</span></h1>
          <p>Your result is calculated from the questions served during this attempt.</p>
        </div>
        <Link className="button button-secondary" to="/assessments"><RotateCcw size={14} /> Assess another skill</Link>
      </div>
      <div className="result-hero-grid">
        <article className="panel result-score-card">
          <div className="result-score-ring" style={{ '--result-angle': `${result.accuracy * 3.6}deg` } as React.CSSProperties}>
            <div><b>{result.accuracy}<small>%</small></b><span>accuracy</span></div>
          </div>
          <div>
            <div className="section-eyebrow">CURRENT PROFICIENCY</div>
            <h2>{band}</h2>
            <p>{result.accuracy >= result.thresholds.advanced
              ? `Advanced: ${result.thresholds.advanced}% and above`
              : result.accuracy >= result.thresholds.intermediate
                ? `Intermediate: ${result.thresholds.intermediate}% to ${result.thresholds.advanced - 0.01}%`
                : result.accuracy >= result.thresholds.developing
                  ? `Developing: ${result.thresholds.developing}% to ${result.thresholds.intermediate - 0.01}%`
                  : `Beginner: below ${result.thresholds.developing}%`}</p>
          </div>
        </article>
        <div className="result-metrics">
          <article className="panel"><Award size={18} /><b>{result.awarded_marks}<small> / {result.total_marks}</small></b><span>marks awarded</span></article>
          <article className="panel"><Check size={18} /><b>{result.correct_count}</b><span>correct answers</span></article>
          <article className="panel"><History size={18} /><b>{result.question_count}</b><span>questions served</span></article>
          <article className="panel"><Clock3 size={18} /><b>{result.unanswered_count}</b><span>unanswered</span></article>
        </div>
      </div>
      <div className="result-content-grid">
        <article className="panel result-chart-panel">
          <div className="panel-heading"><div><div className="section-eyebrow">TOPIC BREAKDOWN</div><h3>Where you stand</h3></div></div>
          {topics.length ? <div className="result-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={topics} margin={{ top: 10, right: 10, left: -16, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
            <XAxis dataKey="topic" tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
            <YAxis domain={[0, 100]} tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
            <Tooltip contentStyle={{ background: 'var(--panel)', border: '1px solid var(--border)', borderRadius: 10, color: 'var(--text)' }} formatter={(value) => [`${value}%`, 'Accuracy']} />
            <Bar dataKey="accuracy" fill="var(--text)" radius={[5, 5, 0, 0]} maxBarSize={40} />
          </BarChart></ResponsiveContainer></div> : <p className="assessment-empty">Topic breakdown will appear after questions are served.</p>}
          <p className="assessment-note">Accuracy uses awarded marks divided by total marks on served questions. Questions not reached are excluded.</p>
        </article>
        <article className="panel result-guidance">
          <div className="section-eyebrow">WHAT THIS MEANS</div>
          <h3>{result.is_practice ? 'Practice, not baseline' : 'A useful starting point'}</h3>
          <p>{result.is_practice
            ? 'This score is for rehearsal. It does not update your career skill-gap analysis or readiness statistics.'
            : 'This is a baseline from a fixed curated question bank. If you have selected a career, the saved skill-gap analysis is recalculated when you submit.'}</p>
          {result.time_expired && <div className="form-alert">This attempt was submitted when its time limit expired.</div>}
          {result.is_practice
            ? <Link className="text-link" to="/assessments">Start a baseline assessment <ArrowRight size={14} /></Link>
            : <Link className="text-link" to="/skill-gap">View career skill gaps <ArrowRight size={14} /></Link>}
          <Link className="text-link" to="/assessments/history">Open assessment history <ArrowRight size={14} /></Link>
        </article>
      </div>
      <article className="panel result-review">
        <div className="panel-heading"><div><div className="section-eyebrow">ANSWER REVIEW</div><h3>Review the questions</h3></div></div>
        {(result.answers ?? []).map(row => <div className="review-question" key={row.question_id}>
          <div className="review-question-head"><span>Q{row.order.toString().padStart(2, '0')} · {row.topic}</span><b className={row.is_correct ? 'review-correct' : row.is_correct === false ? 'review-wrong' : 'review-unanswered'}>{row.is_correct ? 'Correct' : row.is_correct === false ? 'Incorrect' : 'Unanswered'}</b></div>
          <h4>{row.prompt}</h4>
          <p><b>Your answer:</b> {row.selected_answer ? `${row.selected_answer}. ${row.options[row.selected_answer.charCodeAt(0) - 65]}` : 'No answer selected'}</p>
          <p><b>Correct answer:</b> {row.correct_answer}. {row.options[row.correct_answer.charCodeAt(0) - 65]}</p>
          <p className="review-explanation">{row.explanation}</p>
        </div>)}
      </article>
    </section>
  )
}

export function AssessmentHistoryPage() {
  const [history, setHistory] = useState<AssessmentHistoryItem[]>([]); const [error, setError] = useState(''); const [loading, setLoading] = useState(true)
  async function load() { setLoading(true); setError(''); try { setHistory((await api.assessmentHistory()).history) } catch (e) { setError(e instanceof Error ? e.message : 'Could not load history.') } finally { setLoading(false) } }
  useEffect(() => { void load() }, [])
  if (loading) return <PageState message="Loading assessment history…" />
  if (error) return <PageState message={error} error retry={() => void load()} />
  return <section className="assessment-page"><div className="result-heading"><AssessmentHeader eyebrow="YOUR LEARNING RECORD" title="Assessment history" copy="Review baseline and practice results, or continue an assessment you left in progress." /><Link className="button button-secondary" to="/assessments"><ArrowLeft size={14} /> Assessment catalog</Link></div><article className="panel history-panel">{history.length ? history.map(row => <div className="history-row" key={row.attempt_id}><div className="history-icon"><BrainCircuit size={17} /></div><div className="history-main"><b>{row.skill_name}{row.is_practice && <small className="practice-tag">PRACTICE ONLY</small>}</b><small>{new Date(row.started_at).toLocaleString()}</small></div><div className="history-score">{row.accuracy === null ? <span>In progress</span> : <><b>{row.accuracy}%</b><small>{row.proficiency}</small></>}</div>{row.status === 'in_progress' ? <Link className="button button-secondary" to={`/assessments/attempt/${row.attempt_id}`}>Continue <ArrowRight size={14} /></Link> : <Link className="text-link" to={`/assessments/results/${row.attempt_id}`}>View result <ArrowRight size={14} /></Link>}</div>) : <div className="assessment-empty"><History size={23} /><b>No assessments yet</b><p>Your submitted results and active attempts will appear here.</p><Link className="button button-primary" to="/assessments">Explore assessments</Link></div>}</article></section>
}
