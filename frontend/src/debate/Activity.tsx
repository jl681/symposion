import { Activity as Pulse, CheckCircle2, ChevronDown, CircleAlert, Play } from 'lucide-react'
import type { Debate, Progress } from '../shared/model'
import { description } from '../shared/labels'

export function Activity({ debate, events, reconnecting, resume }: {
  debate: Debate; events: Progress[]; reconnecting: boolean; resume: () => void
}) {
  const last = events[0]
  const paused = !debate.active && debate.status !== 'completed'
  const failed = last?.event.endsWith('.failed')
  if (!last && !paused && !debate.active && !reconnecting) return null
  const label = reconnecting ? 'Reconnecting to session…'
    : failed ? 'Run interrupted. Committed rounds are saved.'
    : paused && !debate.live ? 'Archived preview. Only saved rounds are available.'
    : paused ? 'Ready to resume from the last checkpoint'
    : last ? description(last) : 'Waiting for progress…'
  const Icon = failed ? CircleAlert : debate.active ? Pulse : CheckCircle2
  return <div className={'activity' + (paused ? ' paused' : '')}>
    <div className="run-state" role="status"><Icon size={16}/><span>{label}</span></div>
    {paused && debate.live && <button className="primary" onClick={resume}><Play size={14}/>Resume</button>}
    {last && <details>
      <summary>Recent activity <ChevronDown size={14}/></summary>
      <ol>{events.slice(0, 50).map(e => <li key={e.sequence ?? e.event}>{description(e)}</li>)}</ol>
    </details>}
  </div>
}
