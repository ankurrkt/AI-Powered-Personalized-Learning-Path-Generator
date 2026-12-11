import { useEffect, useState } from 'react'
import { ArrowDownToLine, ArrowLeft, ArrowRight, Award, Check, CircleHelp, Code2, LoaderCircle, MessageSquareText, RotateCcw, Send, Target, X } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { api } from '../services/api'
import type { CourseCoachSource, CourseCoachTurn, CourseStageAttempt } from '../types/api'
import '../course-learning.css'

const errorText = (error: unknown) => error instanceof Error ? error.message : 'The stage assessment failed.'

export default function CourseAssessmentPage() {
  const { attemptId = '' } = useParams()
  const auth = useAuth()
  const [attempt, setAttempt] = useState<CourseStageAttempt | null>(null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [codingAnswer, setCodingAnswer] = useState('')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [coachMessages, setCoachMessages] = useState<Array<CourseCoachTurn & { sources?: CourseCoachSource[] }>>([])
  const [coachQuestion, setCoachQuestion] = useState('')
  const [coaching, setCoaching] = useState(false)
  const [coachError, setCoachError] = useState('')
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const response = await api.courseStageAttempt(Number(attemptId))
      setAttempt(response.attempt)
      setAnswers({})
      setCodingAnswer('')
      setCoachMessages([])
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!/^[1-9]\d*$/.test(attemptId)) {
      setError('Stage assessment not found.')
      setLoading(false)
      return
    }
    void load()
  }, [attemptId])

  async function submit() {
    if (!attempt || auth.status !== 'authenticated' || submitting) return
    setSubmitting(true)
    setError('')
    try {
      const response = await api.submitStageAssessment(attempt.attempt_id, answers, codingAnswer, auth.csrf)
      setAttempt(response.attempt)
    } catch (reason) {
      setError(errorText(reason))
    } finally {
      setSubmitting(false)
    }
  }

  async function askCoach(question = coachQuestion) {
    const text = question.trim()
    if (!attempt || auth.status !== 'authenticated' || !text || coaching) return
    setCoachError('')
    setCoaching(true)
    const history = coachMessages.map(({ role, content }) => ({ role, content }))
    setCoachMessages(messages => [...messages, { role: 'user', content: text }])
    setCoachQuestion('')
    try {
      const response = await api.coachOnStageResult(attempt.attempt_id, text, history, auth.csrf)
      setCoachMessages(messages => [...messages, {
        role: 'assistant',
        content: response.answer,
        sources: response.sources,
      }])
    } catch (reason) {
      setCoachError(errorText(reason))
    } finally {
      setCoaching(false)
    }
  }

  if (loading) return <div className="course-state"><LoaderCircle className="spin" size={22} /> Loading stage assessment…</div>
  if (error && !attempt) return <div className="course-state course-state-error" role="alert">{error}<Link className="button button-secondary" to="/path">Return to map</Link></div>
  if (!attempt) return null
  if (attempt.status === 'submitted' && attempt.result) {
    const result = attempt.result
    return <div className="course-assessment-page">
      <header className="course-assessment-header">
        <Link className="course-back-link" to="/path"><ArrowLeft size={14} /> Back to course map</Link>
        <div className="section-eyebrow">STAGE {attempt.stage_index + 1} EXAM REVIEW</div>
        <h1>{attempt.stage_title}<span> results.</span></h1>
      </header>
      <section className={`panel course-result-hero ${result.passed ? 'result-passed' : 'result-retry'}`}>
        <div className="course-result-score"><b>{result.score_percent}<small>%</small></b><span>score</span></div>
        <div className="course-result-message">
          <div className="section-eyebrow">{result.passed ? 'STAGE PASSED' : 'MORE PRACTICE NEEDED'}</div>
          <h2>{result.passed ? 'You unlocked the next stage.' : 'Review your weak topics and try again.'}</h2>
          <p>{result.correct_count} correct · {result.incorrect_count} incorrect · {result.unanswered_count} unanswered · {result.total_questions} questions</p>
        </div>
        <div className="course-pass-mark"><Target size={15} /> Pass mark {result.pass_percent}%</div>
      </section>

      <section className="course-result-grid">
        <article className="panel course-topic-results">
          <div className="section-eyebrow">TOPIC STATISTICS</div><h2>Where to focus next</h2>
          {result.topic_breakdown.map(topic => <div className="course-topic-result" key={topic.topic}>
            <div><b>{topic.topic}</b><span>{topic.correct_count}/{topic.question_count} correct · {topic.accuracy}%</span></div>
            <div className="course-result-track"><span style={{ width: `${topic.accuracy}%` }} /></div>
          </div>)}
          {result.weak_topics.length > 0
            ? <p className="course-weak-topics"><CircleHelp size={15} /> Review: {result.weak_topics.join(', ')}</p>
            : <p className="course-weak-topics course-strong-topics"><Check size={15} /> No topic fell below the pass mark.</p>}
        </article>
        <article className="panel course-next-step">
          <Award size={20} />
          <div className="section-eyebrow">YOUR NEXT STEP</div>
          <h2>{result.passed ? 'Keep your momentum.' : 'Use the feedback, then retry.'}</h2>
          <p>{result.passed ? 'Your next stage is now unlocked on the learning map.' : 'The stage stays open until you reach the pass mark. Your saved course and previous result are kept.'}</p>
          <Link className="button button-primary" to="/path">{result.passed ? 'Continue to next stage' : 'Return and retry'} <ArrowRight size={15} /></Link>
        </article>
      </section>

      <section className="panel course-coding-review">
        <div className="course-coding-review-heading">
          <Code2 size={18} />
          <div>
            <div className="section-eyebrow">CODING QUESTION · {result.coding_review.topic}</div>
            <h2>{result.coding_review.score === null
              ? 'Not included in this attempt'
              : `${result.coding_review.score}/${result.coding_review.max_score} points`}</h2>
          </div>
          <a className="button button-secondary" href={attempt.syllabus_url} download>
            <ArrowDownToLine size={14} /> Stage PDF
          </a>
        </div>
        <p>{result.coding_review.feedback}</p>
        <div className="course-coding-feedback-grid">
          <div><b>What went well</b>{result.coding_review.strengths.length
            ? <ul>{result.coding_review.strengths.map(item => <li key={item}>{item}</li>)}</ul>
            : <p>No specific strengths were identified in this submission.</p>}</div>
          <div><b>What to improve</b>{result.coding_review.improvements.length
            ? <ul>{result.coding_review.improvements.map(item => <li key={item}>{item}</li>)}</ul>
            : <p>No further improvements were suggested.</p>}</div>
        </div>
        {result.coding_review.answer && <details className="course-coding-submission">
          <summary>Your submitted {result.coding_review.language} response</summary>
          <pre><code>{result.coding_review.answer}</code></pre>
        </details>}
      </section>

      <section className="panel course-coach">
        <div className="section-eyebrow">RAG LEARNING ASSISTANT</div>
        <h2><MessageSquareText size={17} /> Understand your result</h2>
        <p className="course-coach-intro">Ask about your strongest and weakest topics. The assistant uses your stage results and approved documentation, with source links in its answers.</p>
        <div className="course-coach-prompts">
          <button type="button" disabled={coaching} onClick={() => void askCoach('Explain my strongest and weakest topics and suggest what I should review first.')}>Explain my strengths and gaps</button>
          <button type="button" disabled={coaching} onClick={() => void askCoach(`How can I improve in ${result.coding_review.topic}?`)}>How can I improve my coding?</button>
        </div>
        <div className="course-coach-messages" aria-live="polite">
          {coachMessages.length === 0 && <p className="course-coach-empty">Your assessment results are ready. Ask a question to get a source-grounded explanation.</p>}
          {coachMessages.map((message, index) => <article className={`course-coach-message course-coach-${message.role}`} key={`${message.role}-${index}`}>
            <p>{message.content}</p>
            {message.sources && message.sources.length > 0 && <ul className="course-coach-sources">
              {message.sources.map(source => <li key={source.citation}>
                <a href={source.url} target="_blank" rel="noreferrer">[{source.citation}] {source.title}</a>
                <small>{source.license}</small>
              </li>)}
            </ul>}
          </article>)}
          {coaching && <p className="course-coach-loading"><LoaderCircle className="spin" size={14} /> Checking your results against the approved references…</p>}
        </div>
        {coachError && <p className="course-error" role="alert">{coachError}</p>}
        <form className="course-coach-form" onSubmit={event => { event.preventDefault(); void askCoach() }}>
          <textarea
            aria-label="Ask about your assessment result"
            value={coachQuestion}
            onChange={event => setCoachQuestion(event.target.value)}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                event.currentTarget.form?.requestSubmit()
              }
            }}
            maxLength={1000}
            rows={2}
            placeholder="Ask why a topic was difficult or how to practise it…"
          />
          <button className="button button-primary" type="submit" disabled={coaching || !coachQuestion.trim()}>
            {coaching ? <LoaderCircle className="spin" size={14} /> : <Send size={14} />} Ask
          </button>
        </form>
      </section>

      <section className="panel course-answer-review">
        <div className="section-eyebrow">LINE-BY-LINE ANSWER REVIEW</div><h2>Every question, every answer</h2>
        {result.review.map(question => <article className={`course-review-question ${question.is_correct ? 'answer-correct' : question.is_correct === false ? 'answer-wrong' : 'answer-unanswered'}`} key={question.question_number}>
          <div className="course-review-head">
            <span>Q{String(question.question_number).padStart(2, '0')} · {question.topic} · {question.difficulty}</span>
            <b>{question.is_correct ? <><Check size={13} /> Correct</> : question.is_correct === false ? <><X size={13} /> Incorrect</> : 'Unanswered'}</b>
          </div>
          <h3>{question.prompt}</h3>
          <div className="course-review-options">{question.options.map((option, index) => {
            const letter = String.fromCharCode(65 + index)
            const isCorrect = question.correct_answer === letter
            const isSelected = question.selected_answer === letter
            return <div className={`${isCorrect ? 'option-answer-correct' : ''} ${isSelected && !isCorrect ? 'option-answer-wrong' : ''}`} key={letter}>
              <span>{letter}</span>{option}{isCorrect && <b>Correct answer</b>}{isSelected && !isCorrect && <small>Your answer</small>}
            </div>
          })}</div>
          <p className="course-answer-explanation"><b>Why:</b> {question.explanation}</p>
        </article>)}
      </section>
    </div>
  }

  return <section className="course-assessment-page">
    <header className="course-assessment-header">
      <Link className="course-back-link" to="/path"><ArrowLeft size={14} /> Back to course map</Link>
      <div className="section-eyebrow">STAGE {attempt.stage_index + 1} EXAM</div>
      <h1>{attempt.stage_title}<span>.</span></h1>
      <p>Complete 20 multiple-choice questions and one coding challenge. Each MCQ is worth one point; the coding answer is reviewed by AI against the rubric and is not executed. Pass mark: {attempt.pass_percent}%.</p>
    </header>
    <div className="course-exam-progress"><span>{Object.keys(answers).length} of {attempt.questions.length} MCQs answered</span><span>{attempt.questions.length} MCQs + 1 coding question</span></div>
    <div className="course-exam-list">{attempt.questions.map((question, index) => <article className="panel course-exam-question" key={question.index}>
      <div className="course-exam-question-top"><span>QUESTION {String(index + 1).padStart(2, '0')} · {question.topic}</span><span>{question.difficulty}</span></div>
      <h2>{question.prompt}</h2>
      <div className="course-exam-options">{question.options.map((option, optionIndex) => {
        const letter = String.fromCharCode(65 + optionIndex)
        const selected = answers[String(index)] === letter
        return <label className={selected ? 'is-selected' : ''} key={letter}>
          <input
            type="radio"
            name={`question-${index}`}
            value={letter}
            checked={selected}
            onChange={() => setAnswers(current => ({ ...current, [String(index)]: letter }))}
          />
          <span>{letter}</span><b>{option}</b>
        </label>
      })}</div>
    </article>)}</div>
    <section className="panel course-coding-question">
      <div className="course-coding-question-heading">
        <Code2 size={18} />
        <div><div className="section-eyebrow">CODING QUESTION · {attempt.coding_question.topic}</div><h2>{attempt.coding_question.language}</h2></div>
      </div>
      <p>{attempt.coding_question.prompt}</p>
      <h3>Requirements</h3>
      <ul>{attempt.coding_question.requirements.map(requirement => <li key={requirement}>{requirement}</li>)}</ul>
      <h3>Review rubric</h3>
      <ul>{attempt.coding_question.rubric.map(item => <li key={item}>{item}</li>)}</ul>
      <label htmlFor="course-coding-answer">Your code or solution</label>
      <textarea
        id="course-coding-answer"
        value={codingAnswer}
        onChange={event => setCodingAnswer(event.target.value)}
        maxLength={12000}
        rows={12}
        spellCheck={false}
        placeholder="Write your solution here. The reviewer checks your answer as text and will not run it."
        required
      />
      <small>Your answer is reviewed against the requirements and rubric. Code is not executed.</small>
    </section>
    {error && <div className="course-error" role="alert">{error}</div>}
    <div className="course-exam-submit">
      <p>Unanswered MCQs count as incorrect. Coding is worth 5 points, reviewed by AI, and never executed.</p>
      <button className="button button-primary" disabled={submitting || !codingAnswer.trim()} onClick={() => void submit()}>{submitting ? <LoaderCircle className="spin" size={15} /> : <Send size={15} />}{submitting ? 'Grading…' : 'Submit stage exam'} <ArrowRight size={15} /></button>
    </div>
    <Link className="course-restart-link" to="/path"><RotateCcw size={13} /> Leave and return to your course</Link>
  </section>
}
