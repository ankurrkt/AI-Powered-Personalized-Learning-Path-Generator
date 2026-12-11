import { useEffect, useState } from 'react'
import { ArrowRight, BriefcaseBusiness, CalendarDays, Clock3, GraduationCap, MapPin, Pencil, Sparkles, UserRound } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../services/api'
import type { StudentProfile } from '../types/api'

const educationLabels: Record<string, string> = { high_school: 'High school', diploma: 'Diploma', undergraduate: 'Undergraduate', postgraduate: 'Postgraduate', doctorate: 'Doctorate', other: 'Other' }
const skillLabels: Record<string, string> = { programming_language: 'Programming', technical: 'Technical', non_technical: 'Non-technical' }

export default function ProfilePage() {
  const [profile, setProfile] = useState<StudentProfile | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  async function load() {
    setLoading(true)
    setError('')
    try { setProfile((await api.profile()).profile) }
    catch (requestError) { setError(requestError instanceof Error ? requestError.message : 'Could not load your profile.') }
    finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [])

  if (loading) return <div className="profile-loading"><div className="loading-orbit" /><p>Loading your profile…</p></div>
  if (error) return <section className="profile-state"><div className="section-eyebrow">YOUR LEARNING SPACE</div><h1>Your profile<span>.</span></h1><div className="form-alert">{error}</div><button className="button button-secondary" onClick={() => void load()}>Try again</button></section>
  if (!profile) return null

  const complete = Boolean(profile.country && profile.degree && profile.branch && profile.desired_career_role && profile.skills.length)
  return <section className="profile-page">
    <div className="profile-heading"><div><div className="section-eyebrow">YOUR LEARNING SPACE</div><h1>{profile.full_name}<span>’s profile.</span></h1><p>Keep your background and preferences up to date as your goals evolve.</p></div><Link className="button button-secondary" to="/profile/edit"><Pencil size={14} /> Edit profile</Link></div>
    {!complete && <div className="profile-completion"><div className="completion-icon"><Sparkles size={18} /></div><div><b>Finish setting up your profile</b><p>A few more details will help us understand your background, direction, and study preferences.</p></div><Link to="/profile/setup" className="text-link">Continue setup <ArrowRight size={14} /></Link></div>}
    <div className="profile-grid">
      <article className="panel profile-section"><div className="profile-section-heading"><span className="profile-section-icon"><UserRound size={17} /></span><div><small>ABOUT YOU</small><h2>Personal details</h2></div></div><div className="profile-facts"><div><small>Email</small><b>{profile.email}</b></div><div><small>Age</small><b>{profile.age ?? 'Not added'}</b></div><div><small>Country</small><b className="fact-with-icon"><MapPin size={13} /> {profile.country || 'Not added'}</b></div></div></article>
      <article className="panel profile-section"><div className="profile-section-heading"><span className="profile-section-icon blue"><GraduationCap size={17} /></span><div><small>YOUR BACKGROUND</small><h2>Education</h2></div></div><div className="profile-facts"><div><small>Level and year</small><b>{[educationLabels[profile.education_level] || profile.education_level, profile.current_academic_year].filter(Boolean).join(' · ') || 'Not added'}</b></div><div><small>Degree and branch</small><b>{[profile.degree, profile.branch].filter(Boolean).join(' · ') || 'Not added'}</b></div><div><small>Institution</small><b>{profile.college || 'Not added'}{profile.graduation_year ? ` · Class of ${profile.graduation_year}` : ''}</b></div></div></article>
      <article className="panel profile-section"><div className="profile-section-heading"><span className="profile-section-icon mint"><Sparkles size={17} /></span><div><small>YOUR STARTING POINT</small><h2>Skills</h2></div></div>{profile.skills.length ? <div className="profile-skills">{profile.skills.map((skill) => <div className="profile-skill" key={skill.name}><span><b>{skill.name}</b><small>{skillLabels[skill.category] || skill.category}</small></span><em>{skill.proficiency}</em></div>)}</div> : <p className="profile-empty-text">Add the skills you’re bringing to your learning journey.</p>}</article>
      <article className="panel profile-section"><div className="profile-section-heading"><span className="profile-section-icon violet"><BriefcaseBusiness size={17} /></span><div><small>WHERE YOU’RE HEADED</small><h2>Career direction</h2></div></div><div className="profile-facts"><div><small>Desired role</small><b>{profile.desired_career_role || 'Not added'}</b></div><div><small>Interests</small><div className="profile-tags">{profile.career_interests.length ? profile.career_interests.map((item) => <span key={item}>{item}</span>) : <b>Not added</b>}</div></div><div><small>Long-term goal</small><b>{profile.long_term_career_goal || 'Not added'}</b></div>{profile.target_companies.length > 0 && <div><small>Target companies</small><div className="profile-tags">{profile.target_companies.map((item) => <span key={item}>{item}</span>)}</div></div>}</div></article>
      <article className="panel profile-section preferences-section"><div className="profile-section-heading"><span className="profile-section-icon orange"><Clock3 size={17} /></span><div><small>HOW YOU LEARN</small><h2>Learning preferences</h2></div></div><div className="preference-tiles"><div><small>Study time</small><b>{profile.available_study_hours_per_day ?? '—'}{profile.available_study_hours_per_day ? ' hrs / day' : 'Not added'}</b></div><div><small>Preferred duration</small><b>{profile.preferred_learning_duration || 'Not added'}</b></div><div><small>Learning style</small><b>{profile.preferred_learning_style?.replaceAll('_', ' ') || 'Not added'}</b></div><div><small>Available days</small><b className="fact-with-icon"><CalendarDays size={13} /> {profile.weekly_availability.length ? profile.weekly_availability.map((day) => day.slice(0, 3)).join(', ') : 'Not added'}</b></div></div></article>
    </div>
    <div className="profile-save-note">Your profile is saved to your account and will be here when you sign in again.</div>
  </section>
}
