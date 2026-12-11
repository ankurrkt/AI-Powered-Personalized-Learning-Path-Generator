import { ArrowLeft, ArrowRight, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'

type Props = { title: string; eyebrow: string; description: string }

export default function PlaceholderPage({ title, eyebrow, description }: Props) {
  return <section className="placeholder-page"><Link to="/" className="back-link"><ArrowLeft size={15} /> Overview</Link><div className="placeholder-mark"><Sparkles size={22} /></div><div className="section-eyebrow">{eyebrow}</div><h1>{title}<span>.</span></h1><p>{description}</p><div className="placeholder-status"><span className="status-dot" /> Planned for Phase 2</div><Link className="button button-secondary" to="/">Back to overview <ArrowRight size={15} /></Link></section>
}
