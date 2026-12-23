import { useId, useState } from 'react'
import { ArrowRight, ChevronDown, CornerUpLeft, Network } from 'lucide-react'
import { type Debate, type Round, title } from './model'
import { deliveries, sourceOf, type Delivery } from './routing'
import { Portrait } from './Portrait'
import type { Progress } from './useDebate'
import './topology.css'

type Point = { x: number; y: number }

// Trim each end around its portrait. Opposite directions bend to opposite sides.
function curve(a: Point, b: Point) {
  const dx = b.x - a.x, dy = b.y - a.y
  const length = Math.hypot(dx, dy)
  const u = dx / length, v = dy / length
  // Both chair legs bow outward to clear the label below the chair.
  const side = dx * dy > 0 ? -1 : 1
  return `M ${a.x + 27*u - side*6*v} ${a.y + 27*v + side*6*u}
    Q ${(a.x+b.x)/2 - side*21*v} ${(a.y+b.y)/2 + side*21*u}
      ${b.x - 28*u - side*6*v} ${b.y - 28*v + side*6*u}`
}

function MessageDetail({ delivery, round, rounds, go }: {
  delivery: Delivery; round: Round; rounds: Round[]; go: (round: Round, agent?: string) => void
}) {
  const {message, to} = delivery
  const task = message.payload
  const origin = sourceOf(rounds, message)
  const answer = round.answers.find(a => a.agent_id === message.sender_id)
  const thesis = answer?.argument?.nodes.find(n => n.role === 'thesis')
  const refs = task ? [task.source_node] : message.target_refs
  return <div className="route-info">
    <b>{title(task?.challenge ?? message.act ?? message.kind ?? round.stage)}{task && ' challenge'}</b>
    <code>{message.id}</code>
    <p>{task?.excerpt ?? thesis?.text ?? answer?.interpretation}</p>
    {origin && <button onClick={() => go(origin.round, origin.source.sender_id)}>
      <CornerUpLeft size={13}/> {origin.source.id}{refs?.length ? ' · ' + refs.join(', ') : ''}
    </button>}
    <button onClick={() => go(round, task ? to : message.sender_id)}>
      {task ? title(to) + ' response' : 'View round ' + round.round_id} <ArrowRight size={13}/>
    </button>
  </div>
}

function RoundMap({ debate, round, active, go }: {
  debate: Debate; round?: Round; active?: string; go: (round: Round, agent?: string) => void
}) {
  const marker = useId()
  const [actor, setActor] = useState('')
  const [selected, setSelected] = useState<Delivery>()
  const chaired = ['hybrid', 'centralized'].includes(debate.topology)
  const height = chaired ? 184 : 94
  const points: Record<string, Point> = {}
  if (chaired) points.chair = {x: 120, y: 29}
  debate.agents.forEach((id, index) => {
    points[id] = {x: 43 + 154 * index / (debate.agents.length - 1), y: height - 55}
  })
  const routes = deliveries(round)
  const visible = routes.filter(({message, to}) => !actor || actor === message.sender_id || actor === to)
  const matches = (d: Delivery) => selected?.message.id === d.message.id && selected.to === d.to
  function toggle(d: Delivery) {
    setSelected(matches(d) ? undefined : d)
  }
  const count = new Set(visible.map(d => d.message.id)).size
  return <>
    <div className="network" style={{aspectRatio: '240 / ' + height}}>
      <svg viewBox={`0 0 240 ${height}`} aria-hidden="true">
        <defs><marker id={marker} orient="auto" markerWidth="6" markerHeight="6" refX="5" refY="3">
          <path d="M0 0L6 3L0 6Z" fill="currentColor"/>
        </marker></defs>
        {routes.map(d => <g key={d.message.id + ':' + d.to}
          opacity={selected ? matches(d) ? 1 : .19 : visible.includes(d) ? 1 : .19}
          onClick={() => { setActor(''); toggle(d) }}>
          <path d={curve(points[d.message.sender_id], points[d.to])} stroke="transparent" strokeWidth="16"/>
          <path d={curve(points[d.message.sender_id], points[d.to])} stroke="currentColor"
            strokeWidth={matches(d) ? 2.4 : 1.6} markerEnd={`url(#${marker})`}/>
        </g>)}
      </svg>
      {Object.entries(points).map(([id, p]) => <button key={id} aria-pressed={actor === id} disabled={!routes.length}
        className={active === id ? 'working' : ''} title={routes.length ? 'Filter routes for ' + title(id) : undefined}
        style={{left: p.x / 240 * 100 + '%', top: p.y / height * 100 + '%'}}
        onClick={() => { setSelected(undefined); setActor(id === actor ? '' : id) }}>
        <Portrait id={id} size={38}/><span>{title(id)}</span>
      </button>)}
    </div>
    {active && <div className="working-label" role="status">{title(active)} is working…</div>}
    {round && routes.length > 0 ? <>
      <div className="route-count">
        {count} {count === 1 ? 'message' : 'messages'} · {visible.length} {visible.length === 1 ? 'delivery' : 'deliveries'}
        {actor && <button onClick={() => { setActor(''); setSelected(undefined) }}>Clear</button>}
      </div>
      {visible.map(d => <div key={d.message.id + ':' + d.to}>
        <button className="route" aria-label={title(d.message.sender_id) + ' to ' + title(d.to)}
          aria-expanded={matches(d)} onClick={() => toggle(d)}>
          {title(d.message.sender_id)}<ArrowRight size={14}/>{title(d.to)}<ChevronDown size={13}/>
        </button>
        {matches(d) && <MessageDetail delivery={d} round={round} rounds={debate.rounds} go={go}/>}
      </div>)}
    </> : <p className="no-routes">{debate.topology === 'independent' ? 'Independent speakers exchange no messages.'
      : round ? 'No messages in this round.' : 'Routes appear after the first round commits.'}</p>}
  </>
}

export function Topology({ debate, events, go }: {
  debate: Debate; events: Progress[]; go: (round: Round, agent?: string) => void
}) {
  const [pinned, setPinned] = useState(0)
  const round = pinned ? debate.rounds.find(r => r.round_id === pinned) : debate.rounds.at(-1)
  const last = events.find(e => e.event.startsWith('agent.') || e.event.startsWith('chair.'))
  const active = !pinned && debate.active && last?.event.endsWith('.started') ? last.agent_id : undefined
  return <div className="topology">
    <h4>Topology</h4>
    <div className="network-title"><Network size={15}/>{title(debate.topology)}</div>
    {!!debate.rounds.length && <select aria-label="Topology round" value={pinned} onChange={e => setPinned(Number(e.target.value))}>
      <option value={0}>Latest committed · Round {debate.rounds.at(-1)?.round_id}</option>
      {debate.rounds.map(r => <option key={r.round_id} value={r.round_id}>Round {r.round_id} · {title(r.stage)}</option>)}
    </select>}
    <RoundMap key={round?.round_id} debate={debate} round={round} go={go} active={active}/>
  </div>
}
