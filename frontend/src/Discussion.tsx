import { useState, type ReactNode } from 'react'
import { Metrics } from './Metrics'
import { Arguments } from './Arguments'
import type { ClaimLocation } from './argumentGraph'
import { Topology } from './Topology'
import { AgentInspector, type Selection } from './AgentInspector'
import type { Progress } from './useDebate'
import { ChartNoAxesColumn, Workflow, ScanEye, BookOpen, ChevronDown, ChevronRight, MessagesSquare, Network, PanelRightClose, Users } from 'lucide-react'
import { type Answer, type Debate, type Round, sourceLabel, title } from './model'
import { Portrait } from './Portrait'
import { memoryLabels } from './memory'

const schools: Record<string, string> = {
  epictetus: 'Stoicism', epicurus: 'Epicureanism', mill: 'Utilitarianism',
}

function Speech({ answer, inspect, round }: { round: number; answer: Answer; inspect?: () => void }) {
  const [expanded, setExpanded] = useState(false)
  const { agent_id: id, argument, citations, interpretation, application, clarification } = answer
  const thesis = argument?.nodes.find(n => n.role === 'thesis')
  const details = argument?.nodes.filter(n => n !== thesis)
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
      {expanded && <div className="arguments">
        {details?.map(n => <p key={n.id}><b>{title(n.role)} · {n.id}</b>{n.text}</p>)}
        {argument?.inferences.map(i => <p key={i.id}><b>Inference · {i.id}</b>{i.warrant}</p>)}
        {application && <p>{application}</p>}{clarification && <p>{clarification}</p>}
      </div>}
      <footer>
        <details><summary><BookOpen size={15} />{citations.length} source{citations.length !== 1 && 's'}<ChevronDown size={13} /></summary>
          {citations.map(c => <code key={c}>{c}</code>)}
        </details>
        {extra && <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? 'Show less' : 'Full argument'} <ChevronDown size={14} />
        </button>}
      </footer>
    </div>
  </article>
}

export function Discussion({ debate, sample, go, events, tab, setTab, diagnostics, activity, inspect, claim, setClaim }: {
  claim?: ClaimLocation; setClaim: (location: ClaimLocation) => void
  inspect?: (agent: string, round: number) => void
  tab: 'discussion' | 'sources' | 'arguments' | 'metrics'
  setTab: (tab: 'discussion' | 'sources' | 'arguments' | 'metrics') => void
  diagnostics: boolean
  events: Progress[]
  debate: Debate; activity: ReactNode; sample: boolean; go: (round: Round, agent?: string) => void
}) {
  const citations = [...new Set(debate.rounds.flatMap(r => r.answers.flatMap(a => a.citations)))]
  return <>
    <div className="hero">
      <div className="kicker"><span />{sample ? 'Example question' : 'Debate question'}</div>
      <h1>{debate.question}</h1>
      <div className="meta"><Network size={16} />{title(debate.topology)}<i /><Users size={16} />{debate.agents.length} speakers</div>
    </div>
    {activity}
    <div className="tabs">
      <button aria-pressed={tab === 'discussion'} onClick={() => setTab('discussion')}><MessagesSquare size={17} />Discussion</button>
      {debate.rounds.some(r => r.answers.some(a => a.argument)) &&
        <button aria-pressed={tab === 'arguments'} onClick={() => setTab('arguments')}><Workflow size={17}/>Arguments</button>}
      <button aria-pressed={tab === 'sources'} onClick={() => setTab('sources')}><BookOpen size={17} />Sources <small>{citations.length}</small></button>
      {!sample && <button aria-pressed={tab === 'metrics'} onClick={() => setTab('metrics')}><ChartNoAxesColumn size={17}/>Metrics</button>}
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
        {r.answers.map(a => <Speech round={r.round_id} key={a.agent_id} answer={a} inspect={inspect && (() => inspect(a.agent_id, r.round_id))}/>)}
      </section>)}
    {tab === 'discussion' && !debate.rounds.length && <p>{debate.active ? "Answers will appear when the round commits." : "No rounds committed yet."}</p>}
  </>
}

export function Inspector({ debate, close, go, selection, select, events, enabled, showSource }: {
  showSource: (location: ClaimLocation) => void
  selection?: Selection; select: (s?: Selection) => void; events: Progress[]; enabled: boolean
  debate: Debate; close: () => void; go: (round: Round, agent?: string) => void
}) {
  const speaker = selection ?? {agent: debate.agents[0]}
  return <>
    <div className="bar"><strong>Inspector</strong><button aria-label="Close inspector" onClick={close}><PanelRightClose size={18}/></button></div>
    {debate.created_at && <div className="inspect-tabs">
      <button aria-pressed={!selection} onClick={() => select()}>Overview</button>
      <button aria-pressed={!!selection && !selection.memory} onClick={() =>
        select({agent: speaker.agent === 'chair' ? debate.agents[0] : speaker.agent, round: speaker.round})}>Agent</button>
      <button aria-pressed={!!selection?.memory} onClick={() => select({...speaker, memory: selection?.memory ?? 'shared'})}>Memory</button>
    </div>}
    {selection ? <div className="inspect-content" key={[selection.agent, selection.round, selection.memory].join('-')}>
      <AgentInspector debate={debate} selection={selection} select={select} events={events} enabled={enabled} showSource={showSource}/>
    </div> : <div className="inspect-content">
      <Topology key={debate.debate_id} debate={debate} events={events} go={go}/>
      <h4>Session details</h4>
      <dl>
        <dt>Mode</dt><dd>{!debate.created_at ? 'Example' : debate.live ? 'Model' : 'Scripted'}</dd>
        {debate.memory && <><dt>Memory</dt><dd>{memoryLabels[debate.memory]}</dd></>}
        {debate.live && <><dt>Model</dt><dd>{debate.model || debate.provider}</dd></>}
        <dt>Rounds</dt><dd>{debate.rounds.length}</dd>
        <dt>Contributions</dt><dd>{debate.rounds.reduce((n, r) => n + r.answers.length, 0)}</dd>
        {debate.created_at && <><dt>Created</dt><dd>{debate.created_at.slice(0,10)}</dd></>}
      </dl>
      <h4>Round index</h4>
      {debate.rounds.map(r => <button className="jump" key={r.round_id} onClick={() => go(r)}>
        <span>{String(r.round_id).padStart(2, '0')}</span>{title(r.stage)}<ChevronRight size={15}/>
      </button>)}
      {!debate.rounds.length && <p>No rounds yet.</p>}
    </div>}
  </>
}
