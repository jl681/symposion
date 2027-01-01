import { useState, type ReactNode } from 'react'
import { Metrics } from '../metrics/Metrics'
import { Arguments } from '../arguments/Arguments'
import type { ClaimLocation, Progress, Answer, Debate, Round } from '../shared/model'
import { ChartNoAxesColumn, Workflow, ScanEye, BookOpen, ChevronDown, ChevronRight, MessagesSquare, Network, Users } from 'lucide-react'
import { nodeLabel, sourceLabel, title } from '../shared/labels'
import { Portrait } from '../shared/Portrait'

const schools: Record<string, string> = {
  epictetus: 'Stoicism', epicurus: 'Epicureanism', mill: 'Utilitarianism',
}

function Speech({ answer, inspect, round, act }: { round: number; answer: Answer; act?: string | null; inspect?: () => void }) {
  const [expanded, setExpanded] = useState(false)
  const { agent_id: id, argument, citations, interpretation, application, clarification } = answer
  const thesis = argument?.nodes.find(n => n.role === 'thesis')
  const dialogue = thesis?.basis === 'dialogue'
  const question = dialogue && argument?.nodes.find(n => n.role === 'question')
  const details = argument?.nodes.filter(n => n !== thesis && n !== question)
  const extra = !!details?.length || !!application || !!clarification
  return <article tabIndex={-1} id={'round-' + round + '-' + id}>
    <Portrait id={id} />
    <div className="speech">
      <header><h3>{title(id)}</h3><span className={'school ' + id}>{schools[id]}</span>
        {inspect && <button className="inspect-action" aria-label={'Inspect ' + title(id)} onClick={inspect}>
          <ScanEye size={16}/><span>Inspect</span>
        </button>}
      </header>
      <p>{thesis?.text || interpretation}</p>
      {dialogue && <p>{argument?.inferences[0]?.warrant}</p>}
      {question && <div className="arguments"><p><b>{nodeLabel(question)}</b>{question.text}</p></div>}
      {expanded && <div className="arguments">
        {details?.map(n => <p key={n.id}><b>{nodeLabel(n)} · {n.id}</b>{n.text}</p>)}
        {!dialogue && argument?.inferences.map(i => <p key={i.id}><b>Inference · {i.id}</b>{i.warrant}</p>)}
        {application && <p>{application}</p>}{clarification && <p>{clarification}</p>}
      </div>}
      <footer>
        {dialogue ? <span>{title(act || 'dialogue')}</span> : <details><summary><BookOpen size={15} />{citations.length} source{citations.length !== 1 && 's'}<ChevronDown size={13} /></summary>
          {citations.map(c => <code key={c}>{c}</code>)}
        </details>}
        {extra && <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? 'Show less' : dialogue ? 'Peer point' : 'Full argument'} <ChevronDown size={14} />
        </button>}
      </footer>
    </div>
  </article>
}

export function Discussion({ debate, go, events, tab, setTab, diagnostics, activity, inspect, claim, setClaim }: {
  claim?: ClaimLocation; setClaim: (location: ClaimLocation) => void
  inspect?: (agent: string, round: number) => void
  tab: 'discussion' | 'sources' | 'arguments' | 'metrics'
  setTab: (tab: 'discussion' | 'sources' | 'arguments' | 'metrics') => void
  diagnostics: boolean
  events: Progress[]
  debate: Debate; activity: ReactNode; go: (round: Round, agent?: string) => void
}) {
  const citations = [...new Set(debate.rounds.flatMap(r => r.answers.flatMap(a => a.citations)))]
  return <>
    <div className="hero">
      <div className="kicker"><span />Debate question</div>
      <h1>{debate.question}</h1>
      <div className="meta"><Network size={16} />{title(debate.topology)}<i /><Users size={16} />{debate.agents.length} speakers</div>
    </div>
    {activity}
    <div className="tabs">
      <button aria-pressed={tab === 'discussion'} onClick={() => setTab('discussion')}><MessagesSquare size={17} />Discussion</button>
      {debate.rounds.some(r => r.answers.some(a => a.argument)) &&
        <button aria-pressed={tab === 'arguments'} onClick={() => setTab('arguments')}><Workflow size={17}/>Arguments</button>}
      <button aria-pressed={tab === 'sources'} onClick={() => setTab('sources')}><BookOpen size={17} />Sources <small>{citations.length}</small></button>
      <button aria-pressed={tab === 'metrics'} onClick={() => setTab('metrics')}><ChartNoAxesColumn size={17}/>Metrics</button>
    </div>
    {tab === 'metrics' ? <Metrics debate={debate} events={events} go={go}/>
      : tab === 'arguments' ? <Arguments debate={debate} diagnostics={diagnostics} location={claim} setLocation={setClaim}/>
      : tab === 'sources' ? <div className="references">
      {!citations.length && <p>No sources cited yet.</p>}
      {citations.map(c => <div key={c}>
        <h3>{sourceLabel(c)}</h3><code>{c}</code>
        {debate.rounds.map(r => r.answers.filter(a => a.citations.includes(c)).map(a =>
          <button key={r.round_id + a.agent_id} onClick={() => { go(r) }}>
            Round {r.round_id} · {title(a.agent_id)} <ChevronRight size={14}/></button>))}
      </div>)}
    </div> : debate.rounds.map(r =>
      <section id={'round-' + r.round_id} key={r.round_id}>
        <h2><span>Round {String(r.round_id).padStart(2, '0')}</span>{title(r.stage)}</h2>
        {r.answers.map(a => <Speech round={r.round_id} key={a.agent_id} answer={a}
          act={r.messages.find(m => m.sender_id === a.agent_id)?.act}
          inspect={inspect && (() => inspect(a.agent_id, r.round_id))}/>)}
      </section>)}
    {tab === 'discussion' && !debate.rounds.length && <p>{debate.active ? "Answers will appear when the round commits." : "No rounds committed yet."}</p>}
  </>
}
