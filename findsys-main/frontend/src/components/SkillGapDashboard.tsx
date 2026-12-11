import { useEffect, useState } from 'react'
import { ArrowRight, BrainCircuit, CircleHelp, RefreshCw, Target } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { api } from '../services/api'
import type { SkillGapAnalysis, SkillGapHistoryItem } from '../types/api'

export default function SkillGapDashboard() {
  const [analysis, setAnalysis] = useState<SkillGapAnalysis | null>(null)
  const [history, setHistory] = useState<SkillGapHistoryItem[]>([])
  const [selectedCareerId, setSelectedCareerId] = useState<string | null>(null)
  const [selectedCareerTitle, setSelectedCareerTitle] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const auth = useAuth(); const navigate = useNavigate()

  useEffect(() => {
    Promise.all([api.latestSkillGap(), api.skillGapHistory()])
      .then(([latest, historyResult]) => { setAnalysis(latest.analysis); setSelectedCareerId(latest.selected_career_id); setSelectedCareerTitle(latest.selected_career_title); setHistory(historyResult.history) })
      .catch(e => setError(e instanceof Error ? e.message : 'Career analysis unavailable.'))
      .finally(() => setLoading(false))
  }, [])

  async function refresh() {
    if (!selectedCareerId || auth.status !== 'authenticated') return navigate('/skill-gap')
    try { const response = await api.analyzeSkillGap(selectedCareerId, auth.csrf); navigate(`/skill-gap/analysis/${response.analysis.analysis_id}`) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not refresh the analysis.') }
  }

  return <section className="panel gap-dashboard"><div className="panel-heading"><div><div className="section-eyebrow">CAREER SKILL FIT</div><h3>Skill-gap overview</h3></div><Link className="text-link" to="/skill-gap">Career analysis <ArrowRight size={14} /></Link></div>
    {error ? <div className="gap-dashboard-empty" role="alert"><p>{error}</p><Link to="/skill-gap">Open career analysis <ArrowRight size={13} /></Link></div> : loading ? <div className="gap-dashboard-empty">Loading career analysis…</div> : analysis ? <><div className="gap-dashboard-top"><div className="gap-dash-score"><span>{analysis.coverage_score === null ? '—' : `${analysis.coverage_score}%`}</span><small>measured coverage</small></div><div className="gap-dash-role"><small>SELECTED CAREER</small><b>{analysis.career_title}</b><span>{analysis.assessment_coverage}% of role requirement weight assessed · {analysis.assessed_requirement_count}/{analysis.total_requirement_count} skills</span></div><button className="icon-button small-icon" title="Refresh analysis using current student data" onClick={() => void refresh()}><RefreshCw size={15} /></button></div><div className="gap-dashboard-lists"><div><b><Target size={14} /> Highest priorities</b>{analysis.recommended_priorities.slice(0, 3).map(row => <span key={row.skill_key}>{row.skill_name}<em>{row.priority_class}</em></span>)}</div><div><b><CircleHelp size={14} /> Need assessment</b>{analysis.assessment_required.slice(0, 3).map(row => <span key={row.skill_key}>{row.skill_name}<em>{row.assessment_status.replaceAll('_', ' ')}</em></span>)}{analysis.assessment_required.length === 0 && <span className="gap-dash-muted">All requirements have current evidence.</span>}</div></div><div className="gap-dash-footer"><span><BrainCircuit size={13} /> Not a hiring probability; based on curated role requirements.</span><Link to={`/skill-gap/analysis/${analysis.analysis_id}`}>View detailed analysis <ArrowRight size={12} /></Link></div></> : <div className="gap-dashboard-empty"><div className="gap-dash-empty-icon"><Target size={19} /></div><div><b>{selectedCareerTitle ? `Ready to analyze ${selectedCareerTitle}` : 'Select a career to establish a baseline'}</b><p>{history.length ? `${history.length} saved analysis${history.length === 1 ? '' : 'es'} in your history.` : 'Your measured assessments and profile skills will be compared with curated career requirements.'}</p></div><Link className="button button-primary" to="/skill-gap">Choose a career <ArrowRight size={13} /></Link></div>}
  </section>
}
