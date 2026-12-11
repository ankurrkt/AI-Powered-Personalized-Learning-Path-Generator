import { useEffect, useState, type CSSProperties } from 'react'
import { ArrowDownToLine, ArrowRight, BookOpen, Check, Clock3, ExternalLink, LoaderCircle, LockKeyhole, RotateCw, Sparkles, Target } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { api } from '../services/api'
import type { CourseEnrollment, CourseStage } from '../types/api'
import '../course-learning.css'

const errorText = (error: unknown) => error instanceof Error ? error.message : 'Your learning map could not be loaded.'

export default function RoadmapPage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const [enrollment, setEnrollment] = useState<CourseEnrollment | null>(null)
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const current = await api.currentCourse()
      setEnrollment(current.enrollment)
      setSelectedIndex(current.enrollment?.current_stage ?? 0)
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  async function startAssessment(stage: CourseStage) {
    if (!enrollment || auth.status !== 'authenticated' || busy) return
    setBusy(true)
    setError('')
    try {
      const result = await api.startStageAssessment(enrollment.enrollment_id, stage.index, auth.csrf)
      navigate(`/course-assessment/${result.attempt.attempt_id}`)
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <div className="course-state"><LoaderCircle className="spin" size={22} /> Loading your course map…</div>
  if (error && !enrollment) return <div className="course-state course-state-error" role="alert">{error}<button className="button button-secondary" onClick={() => void load()}>Try again</button></div>
  if (!enrollment) return <section className="course-empty panel">
    <div className="course-chat-icon"><Target size={23} /></div>
    <div className="section-eyebrow">YOUR MAP STARTS HERE</div>
    <h1>No learning path yet<span>.</span></h1>
    <p>Tell the planner what you want to learn. It will prepare the syllabus, resource links, and stage exams.</p>
    <Link className="button button-primary" to="/"><Sparkles size={15} /> Create my learning map <ArrowRight size={15} /></Link>
  </section>

  const course = enrollment.course
  const completed = course.stages.filter(stage => stage.status === 'completed').length
  const progress = Math.round(completed / Math.max(course.stages.length, 1) * 100)

  return <div className="course-map-page">
    <header className="course-map-header">
      <div>
        <div className="section-eyebrow">YOUR STAGE-BY-STAGE COURSE</div>
        <h1>{course.title}<span>.</span></h1>
        <p>{course.summary}</p>
      </div>
      <div className="course-map-header-actions">
        <a className="button button-secondary" href={course.syllabus_url} download><ArrowDownToLine size={15} /> Download syllabus PDF</a>
        <Link className="button button-quiet" to="/"><RotateCw size={14} /> New goal</Link>
      </div>
    </header>

    {error && <div className="course-error" role="alert">{error}</div>}
    {course.resource_warnings.map(warning => <div className="course-warning" role="status" key={warning}>{warning}</div>)}

    <section className="course-destination panel">
      <div className="course-destination-icon"><Target size={18} /></div>
      <div><div className="section-eyebrow">YOUR DESTINATION</div><h2>{course.destination}</h2><p>{completed} of {course.stages.length} stages complete · {progress}% of the map</p></div>
      <div className="course-progress-track" aria-label={`${progress}% complete`}><span style={{ width: `${progress}%` }} /></div>
    </section>

    <section className="panel course-ladder-panel">
      <div className="course-ladder-heading">
        <div>
          <div className="section-eyebrow">INTERACTIVE COURSE MAP</div>
          <h2>Follow the learning ladder</h2>
          <p>Use each stage's syllabus and links, then pass its exam to unlock the next step.</p>
        </div>
        <span>{completed} / {course.stages.length} steps complete</span>
      </div>
      <div className="course-map-legend">
        <span><i className="legend-done" />Complete</span>
        <span><i className="legend-current" />Ready now</span>
        <span><i className="legend-locked" />Locked until pass</span>
      </div>
      <p className="course-ranking-note">{course.ranking_note}</p>
      <div className="course-ladder-scroll" role="region" aria-label="Scrollable course stages" tabIndex={0}>
        <ol
          className="course-ladder-track"
          style={{ '--course-progress': `${progress}%` } as CSSProperties}
        >
          {course.stages.map((stage, index) => {
            const selectedStage = selectedIndex === index
            const statusLabel = stage.status === 'completed'
              ? 'Passed'
              : stage.status === 'available' ? 'Ready now' : 'Locked'
            return <li
              id={`course-stage-${stage.index}`}
              key={`${stage.index}-${stage.title}`}
              className={`course-ladder-step course-node-${stage.status} ${selectedStage ? 'is-selected' : ''}`}
              aria-current={stage.status === 'available' ? 'step' : undefined}
            >
              <span className="course-ladder-marker" aria-hidden="true">
                <span>{String(index + 1).padStart(2, '0')}</span>
                {stage.status === 'completed'
                  ? <Check size={16} />
                  : stage.status === 'locked'
                    ? <LockKeyhole size={15} />
                    : <Sparkles size={15} />}
              </span>
              <article className="course-ladder-card">
                <div className="course-ladder-card-top">
                  <span className={`course-ladder-status course-ladder-status-${stage.status}`}>{statusLabel}</span>
                  {stage.latest_score !== null && <span className="course-ladder-score">{stage.latest_score}% {stage.latest_passed ? 'passed' : 'retry needed'}</span>}
                </div>
                <h3>
                  <a
                    className="course-ladder-title"
                    href={`#course-stage-${stage.index}`}
                    onClick={() => setSelectedIndex(index)}
                    aria-current={selectedStage ? 'location' : undefined}
                  >
                    {stage.title}
                  </a>
                </h3>
                <p className="course-ladder-summary">{stage.summary}</p>
                <div className="course-ladder-meta">
                  <span><Clock3 size={13} /> {stage.estimated_hours} hours</span>
                  <span><BookOpen size={13} /> {stage.exam_question_count} MCQs + {stage.coding_question_count} coding question</span>
                  <span>Pass {stage.pass_percent}%</span>
                </div>
                <div className="course-ladder-outcome">
                  <Target size={14} />
                  <span><b>You'll be able to</b>{stage.outcome}</span>
                </div>

                <section className="course-ladder-syllabus">
                  <h4><BookOpen size={14} /> Stage syllabus</h4>
                  <ul>{stage.objectives.map(objective => <li key={objective}>{objective}</li>)}</ul>
                  <div className="course-topic-tags">{stage.topics.map(topic => <span key={topic}>{topic}</span>)}</div>
                </section>
                <a className="button button-secondary course-stage-pdf" href={stage.syllabus_url} download>
                  <ArrowDownToLine size={14} /> Download this stage's syllabus PDF
                </a>

                <div className="course-ladder-resources">
                  <section className="course-ladder-resource-group">
                    <h4>Website links</h4>
                    {stage.sources.length
                      ? <div className="course-resource-list">{stage.sources.map(source => <a key={source.url} href={source.url} target="_blank" rel="noreferrer"><span><b>{source.title}</b><small>{source.license}</small></span><ExternalLink size={13} /></a>)}</div>
                      : <p className="course-muted">No approved website links for this stage.</p>}
                  </section>
                  <section className="course-ladder-resource-group">
                    <h4>YouTube lessons</h4>
                    {stage.youtube_videos.length
                      ? <div className="course-video-list">{stage.youtube_videos.map(video => <a href={video.url} target="_blank" rel="noreferrer" key={video.video_id}><img src={video.thumbnail_url} alt="" loading="lazy" /><span><b>{video.title}</b><small>{video.channel} {video.duration && `· ${video.duration}`} {video.view_count !== null && `· ${video.view_count.toLocaleString()} views`}</small></span><ExternalLink size={12} /></a>)}</div>
                      : <p className="course-muted">No matching video lessons were found for this stage.</p>}
                  </section>
                </div>
                {stage.status === 'locked'
                  ? <button className="button button-secondary course-exam-button" disabled><LockKeyhole size={15} /> Pass Stage {index} exam to unlock</button>
                  : stage.status === 'completed'
                    ? <div className="course-stage-passed"><Check size={15} /> Stage exam passed{stage.latest_score !== null ? ` · ${stage.latest_score}%` : ''}</div>
                    : <button className="button button-primary course-exam-button" disabled={busy} onClick={() => void startAssessment(stage)}>{busy ? <LoaderCircle className="spin" size={15} /> : <BookOpen size={15} />}{stage.latest_score !== null ? 'Retry stage exam' : 'Start stage exam'}<ArrowRight size={15} /></button>}
              </article>
            </li>
          })}
        </ol>
      </div>
    </section>
  </div>
}
