import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Check, Plus, Trash2 } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { ApiError, api } from '../services/api'
import type { ProfileInput, StudentProfile, StudentSkill } from '../types/api'

type Mode = 'setup' | 'edit'
type Draft = Omit<ProfileInput, 'age' | 'graduation_year' | 'available_study_hours_per_day' | 'career_interests' | 'target_companies' | 'skills'> & {
  age: string; graduation_year: string; available_study_hours_per_day: string
  career_interests_text: string; target_companies_text: string; skills: StudentSkill[]
}
const emptySkill: StudentSkill = { name: '', category: 'technical', proficiency: 'beginner' }
const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const steps = ['Personal', 'Education', 'Skills & career', 'Learning preferences']

function makeDraft(user: { full_name: string; email: string }, profile?: StudentProfile): Draft {
  return {
    full_name: profile?.full_name || user.full_name,
    age: profile?.age == null ? '' : String(profile.age),
    country: profile?.country ?? '',
    education_level: profile?.education_level ?? '',
    college: profile?.college ?? '',
    degree: profile?.degree ?? '',
    branch: profile?.branch ?? '',
    current_academic_year: profile?.current_academic_year ?? '',
    graduation_year: profile?.graduation_year == null ? '' : String(profile.graduation_year),
    skills: profile?.skills.length ? profile.skills : [{ ...emptySkill }],
    desired_career_role: profile?.desired_career_role ?? '',
    career_interests_text: profile?.career_interests.join(', ') ?? '',
    target_companies_text: profile?.target_companies.join(', ') ?? '',
    long_term_career_goal: profile?.long_term_career_goal ?? '',
    available_study_hours_per_day: profile?.available_study_hours_per_day == null ? '' : String(profile.available_study_hours_per_day),
    preferred_learning_style: profile?.preferred_learning_style ?? '',
    preferred_learning_duration: profile?.preferred_learning_duration ?? '',
    weekly_availability: profile?.weekly_availability ?? [],
  }
}

function csvValues(value: string) {
  return [...new Set(value.split(',').map((item) => item.trim()).filter(Boolean))]
}

function validateStep(step: number, draft: Draft) {
  const errors: Record<string, string> = {}
  if (step === 0) {
    if (!draft.full_name.trim()) errors.full_name = 'Add your full name.'
    if (!draft.country.trim()) errors.country = 'Choose your country.'
    if (draft.age && (!/^\d+$/.test(draft.age) || Number(draft.age) < 13 || Number(draft.age) > 100)) errors.age = 'Enter a whole number from 13 to 100.'
  }
  if (step === 1) {
    if (!draft.education_level) errors.education_level = 'Choose your education level.'
    if (!draft.degree.trim()) errors.degree = 'Add your degree.'
    if (!draft.branch.trim()) errors.branch = 'Add your branch or stream.'
    if (!draft.current_academic_year) errors.current_academic_year = 'Choose your current academic year.'
    const graduation = Number(draft.graduation_year)
    const earliestGraduation = draft.current_academic_year === 'completed' ? new Date().getFullYear() - 60 : new Date().getFullYear()
    if (!draft.graduation_year || !Number.isInteger(graduation) || graduation < earliestGraduation || graduation > new Date().getFullYear() + 15) errors.graduation_year = draft.current_academic_year === 'completed' ? 'Enter a valid graduation year.' : 'Enter a graduation year within the next 15 years.'
  }
  if (step === 2) {
    const enteredSkills = draft.skills.filter((skill) => skill.name.trim())
    if (!enteredSkills.length) errors.skills = 'Add at least one skill.'
    if (new Set(enteredSkills.map((skill) => skill.name.trim().toLocaleLowerCase())).size !== enteredSkills.length) errors.skills = 'Skill names must be unique.'
    if (!draft.desired_career_role.trim()) errors.desired_career_role = 'Add a role you are working toward.'
    if (!csvValues(draft.career_interests_text).length) errors.career_interests_text = 'Add at least one career interest.'
    if (!draft.long_term_career_goal.trim()) errors.long_term_career_goal = 'Describe a long-term goal.'
  }
  if (step === 3) {
    const hours = Number(draft.available_study_hours_per_day)
    if (!draft.available_study_hours_per_day || !Number.isFinite(hours) || hours < 0.25 || hours > 16) errors.available_study_hours_per_day = 'Enter between 0.25 and 16 hours.'
    if (!draft.preferred_learning_style) errors.preferred_learning_style = 'Choose a learning style.'
    if (!draft.preferred_learning_duration) errors.preferred_learning_duration = 'Choose a duration.'
    if (!draft.weekly_availability.length) errors.weekly_availability = 'Choose at least one day.'
  }
  return errors
}

function toPayload(draft: Draft): ProfileInput {
  return {
    full_name: draft.full_name.trim(),
    age: draft.age ? Number(draft.age) : null,
    country: draft.country.trim(),
    education_level: draft.education_level,
    college: draft.college.trim(),
    degree: draft.degree.trim(),
    branch: draft.branch.trim(),
    current_academic_year: draft.current_academic_year,
    graduation_year: Number(draft.graduation_year),
    skills: draft.skills.filter((skill) => skill.name.trim()).map((skill) => ({ ...skill, name: skill.name.trim() })),
    desired_career_role: draft.desired_career_role.trim(),
    career_interests: csvValues(draft.career_interests_text),
    target_companies: csvValues(draft.target_companies_text),
    long_term_career_goal: draft.long_term_career_goal.trim(),
    available_study_hours_per_day: Number(draft.available_study_hours_per_day),
    preferred_learning_style: draft.preferred_learning_style,
    preferred_learning_duration: draft.preferred_learning_duration,
    weekly_availability: draft.weekly_availability,
  }
}

export default function ProfileWizardPage({ mode }: { mode: Mode }) {
  const auth = useAuth()
  const navigate = useNavigate()
  const user = auth.status === 'authenticated' ? auth.user : null
  const [draft, setDraft] = useState<Draft>(() => makeDraft(user ?? { full_name: '', email: '' }))
  const [step, setStep] = useState(0)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [alert, setAlert] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!user) return
    let active = true
    api.profile().then(({ profile }) => { if (active) setDraft(makeDraft(user, profile)) })
      .catch((error: unknown) => { if (active) setAlert(error instanceof Error ? error.message : 'Could not load your profile.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [mode, user?.id])

  function setField<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((previous) => ({ ...previous, [key]: value }))
    setErrors((previous) => { const next = { ...previous }; delete next[key as string]; return next })
  }
  function inputHandler(key: keyof Draft) {
    return (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setField(key, event.target.value as never)
  }
  function goNext() {
    const found = validateStep(step, draft)
    setErrors(found)
    if (Object.keys(found).length) return
    setAlert('')
    setStep((value) => Math.min(value + 1, steps.length - 1))
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (step < steps.length - 1) { goNext(); return }
    const allErrors = steps.flatMap((_, index) => Object.entries(validateStep(index, draft))).reduce<Record<string, string>>((result, [key, message]) => ({ ...result, [key]: message }), {})
    if (Object.keys(allErrors).length) {
      setErrors(allErrors)
      const firstStep = steps.findIndex((_, index) => Object.keys(validateStep(index, draft)).length > 0)
      setStep(firstStep < 0 ? 0 : firstStep)
      setAlert('A few details need your attention before we can save.')
      return
    }
    if (auth.status !== 'authenticated') return
    setSaving(true)
    setAlert('')
    try {
      await api.updateProfile(toPayload(draft), auth.csrf)
      navigate('/profile', { replace: true })
    } catch (error) {
      if (error instanceof ApiError && error.fields) setErrors(error.fields)
      setAlert(error instanceof Error ? error.message : 'Your profile could not be saved. Try again.')
    } finally { setSaving(false) }
  }

  function toggleDay(day: string) {
    setField('weekly_availability', draft.weekly_availability.includes(day)
      ? draft.weekly_availability.filter((value) => value !== day)
      : [...draft.weekly_availability, day])
  }
  function updateSkill(index: number, key: keyof StudentSkill, value: string) {
    const updated = draft.skills.map((skill, current) => current === index ? { ...skill, [key]: value } as StudentSkill : skill)
    setField('skills', updated)
  }
  function renderFieldError(key: string) { return errors[key] ? <small className="validation-error">{errors[key]}</small> : null }

  if (loading) return <div className="profile-loading"><div className="loading-orbit" /><p>Loading your profile…</p></div>

  return <section className="profile-wizard-page">
    <Link to={mode === 'edit' ? '/profile' : '/'} className="back-link"><ArrowLeft size={15} /> {mode === 'edit' ? 'Back to profile' : 'Overview'}</Link>
    <div className="wizard-heading"><div><div className="section-eyebrow">{mode === 'edit' ? 'YOUR LEARNING SPACE' : 'LET’S MAKE THIS YOURS'}</div><h1>{mode === 'edit' ? 'Edit your profile' : 'Build your learning profile'}<span>.</span></h1><p>These details help shape a learning plan that fits your goals, background, and time.</p></div><div className="wizard-counter">STEP <b>{step + 1}</b> / {steps.length}</div></div>
    <div className="wizard-progress" aria-label={`Step ${step + 1} of ${steps.length}`}>{steps.map((label, index) => <button key={label} type="button" className={`wizard-step ${index === step ? 'current' : ''} ${index < step ? 'complete' : ''}`} onClick={() => index < step ? setStep(index) : index === step + 1 && goNext()}><span className="step-marker">{index < step ? <Check size={14} /> : `0${index + 1}`}</span><span>{label}</span></button>)}</div>
    <form className="wizard-card" onSubmit={submit} noValidate>
      {alert && <div className="form-alert" role="alert">{alert}</div>}
      {step === 0 && <div className="wizard-section"><div className="wizard-section-title"><div className="step-icon">01</div><div><h2>Let’s start with you</h2><p>Your basic details help personalize your learning space.</p></div></div><div className="form-grid two-col">
        <label className="field-label">Full name <span className="required-mark">*</span><input className="form-input" value={draft.full_name} onChange={inputHandler('full_name')} maxLength={120} autoComplete="name" />{renderFieldError('full_name')}</label>
        <label className="field-label">Email address<input className="form-input" value={user?.email ?? ''} readOnly disabled /><small className="field-help">This is the email on your account.</small></label>
        <label className="field-label">Age <span className="optional-mark">OPTIONAL</span><input className="form-input" type="number" min={13} max={100} value={draft.age} onChange={inputHandler('age')} placeholder="Your age" />{renderFieldError('age')}</label>
        <label className="field-label">Country <span className="required-mark">*</span><input className="form-input" autoComplete="country-name" value={draft.country} onChange={inputHandler('country')} placeholder="e.g. India" maxLength={100} />{renderFieldError('country')}</label>
      </div></div>}

      {step === 1 && <div className="wizard-section"><div className="wizard-section-title"><div className="step-icon">02</div><div><h2>Your academic journey</h2><p>We’ll use your current stage to keep goals relevant.</p></div></div><div className="form-grid two-col">
        <label className="field-label">Education level <span className="required-mark">*</span><select className="form-input" value={draft.education_level} onChange={inputHandler('education_level')}><option value="">Select a level</option><option value="high_school">High school</option><option value="diploma">Diploma</option><option value="undergraduate">Undergraduate</option><option value="postgraduate">Postgraduate</option><option value="doctorate">Doctorate</option><option value="other">Other</option></select>{renderFieldError('education_level')}</label>
        <label className="field-label">College / university <span className="optional-mark">OPTIONAL</span><input className="form-input" value={draft.college} onChange={inputHandler('college')} placeholder="Institution name" maxLength={160} /></label>
        <label className="field-label">Degree <span className="required-mark">*</span><input className="form-input" value={draft.degree} onChange={inputHandler('degree')} placeholder="e.g. B.Tech, B.Sc" maxLength={120} />{renderFieldError('degree')}</label>
        <label className="field-label">Branch / stream <span className="required-mark">*</span><input className="form-input" value={draft.branch} onChange={inputHandler('branch')} placeholder="e.g. Computer Science" maxLength={160} />{renderFieldError('branch')}</label>
        <label className="field-label">Current academic year <span className="required-mark">*</span><select className="form-input" value={draft.current_academic_year} onChange={inputHandler('current_academic_year')}><option value="">Select your year</option>{['1st year', '2nd year', '3rd year', '4th year', '5th year', 'final year', 'completed', 'other'].map((year) => <option key={year}>{year}</option>)}</select>{renderFieldError('current_academic_year')}</label>
        <label className="field-label">Graduation year <span className="required-mark">*</span><input className="form-input" type="number" min={draft.current_academic_year === 'completed' ? new Date().getFullYear() - 60 : new Date().getFullYear()} max={new Date().getFullYear() + 15} value={draft.graduation_year} onChange={inputHandler('graduation_year')} placeholder={String(new Date().getFullYear() + 4)} />{renderFieldError('graduation_year')}</label>
      </div></div>}

      {step === 2 && <div className="wizard-section"><div className="wizard-section-title"><div className="step-icon">03</div><div><h2>Your skills and direction</h2><p>There’s no wrong starting point. Add what you know today.</p></div></div>
        <div className="skill-editor-heading"><div><b>Skills</b><small>Add programming, technical, and non-technical skills.</small></div><button type="button" className="button button-secondary compact-button" onClick={() => setField('skills', [...draft.skills, { ...emptySkill }])}><Plus size={14} /> Add skill</button></div>
        <div className="skill-editor">{draft.skills.map((skill, index) => <div className="skill-edit-row" key={index}><label className="field-label skill-name-field">Skill name<input className="form-input" value={skill.name} onChange={(event) => updateSkill(index, 'name', event.target.value)} placeholder="e.g. Python" maxLength={120} /></label><label className="field-label">Type<select className="form-input" value={skill.category} onChange={(event) => updateSkill(index, 'category', event.target.value)}><option value="programming_language">Programming language</option><option value="technical">Technical skill</option><option value="non_technical">Non-technical skill</option></select></label><label className="field-label">Proficiency<select className="form-input" value={skill.proficiency} onChange={(event) => updateSkill(index, 'proficiency', event.target.value)}><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></label><button type="button" className="remove-skill" aria-label={`Remove skill ${index + 1}`} disabled={draft.skills.length === 1} onClick={() => setField('skills', draft.skills.filter((_, current) => current !== index))}><Trash2 size={15} /></button></div>)}</div>{renderFieldError('skills')}
        <div className="form-grid two-col career-grid"><label className="field-label">Desired career role <span className="required-mark">*</span><input className="form-input" value={draft.desired_career_role} onChange={inputHandler('desired_career_role')} placeholder="e.g. Data engineer" maxLength={160} />{renderFieldError('desired_career_role')}</label><label className="field-label">Career interests <span className="required-mark">*</span><input className="form-input" value={draft.career_interests_text} onChange={inputHandler('career_interests_text')} placeholder="Data, cloud, design" />{renderFieldError('career_interests_text')}<small className="field-help">Separate interests with commas.</small></label><label className="field-label">Target companies <span className="optional-mark">OPTIONAL</span><input className="form-input" value={draft.target_companies_text} onChange={inputHandler('target_companies_text')} placeholder="Companies you admire" /><small className="field-help">You can add several, separated by commas.</small></label><label className="field-label full-span">Long-term career goal <span className="required-mark">*</span><textarea className="form-input form-textarea" value={draft.long_term_career_goal} onChange={inputHandler('long_term_career_goal')} placeholder="What would you like your work and growth to look like in a few years?" maxLength={1200} />{renderFieldError('long_term_career_goal')}</label></div>
      </div>}

      {step === 3 && <div className="wizard-section"><div className="wizard-section-title"><div className="step-icon">04</div><div><h2>Make learning fit your life</h2><p>Your preferences will help make a plan feel manageable.</p></div></div><div className="form-grid two-col">
        <label className="field-label">Study hours per day <span className="required-mark">*</span><div className="input-suffix"><input className="form-input" type="number" min="0.25" max="16" step="0.25" value={draft.available_study_hours_per_day} onChange={inputHandler('available_study_hours_per_day')} placeholder="e.g. 1.5" /><span>hours</span></div>{renderFieldError('available_study_hours_per_day')}<small className="field-help">A realistic estimate works best.</small></label>
        <label className="field-label">Preferred learning duration <span className="required-mark">*</span><select className="form-input" value={draft.preferred_learning_duration} onChange={inputHandler('preferred_learning_duration')}><option value="">Choose a duration</option>{['4 weeks', '8 weeks', '12 weeks', '6 months', '1 year'].map((duration) => <option key={duration}>{duration}</option>)}</select>{renderFieldError('preferred_learning_duration')}</label>
        <label className="field-label full-span">Preferred learning style <span className="required-mark">*</span><select className="form-input" value={draft.preferred_learning_style} onChange={inputHandler('preferred_learning_style')}><option value="">Choose what works for you</option><option value="visual">Visual — diagrams and videos</option><option value="auditory">Auditory — talks and discussion</option><option value="reading_writing">Reading and writing — notes and text</option><option value="hands_on">Hands-on — building and practice</option><option value="mixed">A mix of formats</option></select>{renderFieldError('preferred_learning_style')}</label>
        <fieldset className="availability-field full-span"><legend>Days you’re usually available <span className="required-mark">*</span></legend><p>Select all the days that could work for study time.</p><div className="day-options">{days.map((day) => <label key={day} className={`day-option ${draft.weekly_availability.includes(day) ? 'selected' : ''}`}><input type="checkbox" checked={draft.weekly_availability.includes(day)} onChange={() => toggleDay(day)} /><span>{day.slice(0, 3)}</span></label>)}</div>{renderFieldError('weekly_availability')}</fieldset>
      </div></div>}
      <div className="wizard-actions"><div className="wizard-save-note">Your profile is saved to your account.</div><div className="wizard-buttons">{step > 0 && <button type="button" className="button button-secondary" onClick={() => setStep((value) => value - 1)}><ArrowLeft size={14} /> Back</button>}{step < steps.length - 1 ? <button type="submit" className="button button-primary">Continue <ArrowRight size={15} /></button> : <button type="submit" className="button button-primary" disabled={saving}>{saving ? 'Saving profile…' : mode === 'edit' ? 'Save changes' : 'Finish profile setup'} <Check size={15} /></button>}</div></div>
    </form>
  </section>
}
