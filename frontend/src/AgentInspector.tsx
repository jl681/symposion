import { useEffect, useState } from 'react'
import { BookOpen, ChevronDown, History, ListFilter, LockKeyhole, Search, Send, Users, Wrench } from 'lucide-react'
import { request, sourceLabel, title, type Answer, type Debate } from './model'
import type { Progress } from './useDebate'
import { Portrait } from './Portrait'
import { MemoryInspector } from './MemoryInspector'
import { SharedMemory } from './SharedMemory'
import { BeliefHistory } from './BeliefHistory'
import type { ClaimLocation } from './argumentGraph'
import './inspector.css'

export interface Selection { agent: string; round?: number; memory?: 'shared' | 'private' | 'retrieval' | 'evolution' }
type Diagnostics = Record<string, Record<string, string>>
export interface Trace {
  tools: string[]
  passages: {id: string; title: string; chapter: string; text: string}[]
}

function PrivateDetails({ path, enabled }: { path: string; enabled: boolean }) {
  const [data, setData] = useState<Diagnostics>()
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  async function reveal() {
    setLoading(true)
    setFailed(false)
    try {
      const result = await fetch('/api/debates' + path + '/diagnostics', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm: true }),
      })
      if (!result.ok) throw new Error()
      setData(await result.json())
    } catch { setFailed(true) }
    finally { setLoading(false) }
  }
  return <div className="private">
    <h4><LockKeyhole size={13}/>Private diagnostics</h4>
    {!enabled ? <p>Disabled. Start the local server with <code>--allow-diagnostics</code> to enable access.</p>
      : data ? <>
        <button onClick={() => setData(undefined)}>Hide diagnostics</button>
        {!Object.keys(data).length && <p>No private diagnostics recorded for this turn.</p>}
        {Object.entries(data).map(([group, fields]) => <div key={group}>
          <h5>{title(group)}</h5>
          {Object.entries(fields).map(([field, text]) => <p key={field}><b>{title(field)}</b> {text}</p>)}
        </div>)}
      </> : <>
        <p>Reveal this speaker’s saved peer reading, dialogue decision and revision for this round.</p>
        <button disabled={loading} onClick={reveal}>{loading ? 'Loading…' : 'Reveal private diagnostics'}</button>
        {failed && <p role="alert">Diagnostics unavailable. Check server permissions.</p>}
      </>}
  </div>
}

function Tool({ name, step, state }: { name: string; step: number; state?: string }) {
  const Icon = name === 'search' ? Search : name === 'read' ? BookOpen : name === 'answer' ? Send : Wrench
  return <li><span>{String(step).padStart(2, '0')}</span><Icon size={15}/>{title(name)}
    {state && <em>{state}</em>}</li>
}

export function Passages({ ids, trace, failed }: { ids: string[]; trace?: Trace; failed: boolean }) {
  return <>
    {ids.map(id => {
      const passage = trace?.passages.find(p => p.id === id)
      return <details key={id}>
        <summary><BookOpen size={15}/><span>{sourceLabel(id)}</span><ChevronDown size={14}/></summary>
        <code>{id}</code>
        {passage ? <>
          <h5>{passage.title} · {passage.chapter}</h5>
          <blockquote>{passage.text}</blockquote>
        </> : <p>{trace || failed ? 'Matching source text unavailable.' : 'Loading…'}</p>}
      </details>
    })}
  </>
}

function Contribution({ path, answer, enabled }: { path: string; answer: Answer; enabled: boolean }) {
  const [trace, setTrace] = useState<Trace>()
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const c = new AbortController()
    setFailed(false)
    request<Trace>(path, c.signal).then(setTrace).catch(() => { if (!c.signal.aborted) setFailed(true) })
    return () => c.abort()
  }, [path, attempt])

  return <>
    <h4>Executed tools</h4>
    {failed ? <div role="alert">Could not load tools.<button onClick={() => setAttempt(attempt + 1)}>Retry</button></div>
      : !trace ? <p role="status">Loading tools…</p>
      : trace.tools.length ? <ol>{trace.tools.map((name, i) => <Tool key={i} step={i+1} name={name}/>)}</ol>
      : <p>No tool actions recorded.</p>}
    <h4>Cited evidence · {answer.citations.length}</h4>
    {!answer.citations.length && <p>No citations in this answer.</p>}
    <Passages ids={answer.citations} trace={trace} failed={failed}/>
    <PrivateDetails path={path} enabled={enabled}/>
  </>
}

export function AgentInspector({ debate, selection, select, events, enabled, showSource }: {
  showSource: (location: ClaimLocation) => void
  debate: Debate; selection: Selection; select: (s: Selection) => void; events: Progress[]; enabled: boolean
}) {
  const { agent, round, memory } = selection
  const shared = memory === 'shared'
  const speaker = agent === 'chair' ? debate.agents[0] : agent
  const readers = shared && (debate.topology === 'centralized' || debate.topology === 'hybrid')
    ? [...debate.agents, 'chair'] : debate.agents
  const latest = memory ? debate.rounds.length : Math.max(debate.rounds.length, events[0]?.round_id ?? 0, 1)
  const number = round ?? latest
  const record = debate.rounds.find(r => r.round_id === number)
  const answer = record?.answers.find(a => a.agent_id === agent)
  const path = '/' + encodeURIComponent(debate.debate_id) + '/rounds/' + number + '/agents/' + encodeURIComponent(agent)
  const controls = <>
    {memory && <div className="memory-scope" role="group" aria-label="Memory scope">
      <button aria-pressed={shared} onClick={() => select({...selection, memory: 'shared'})}>
        <Users size={14}/>Shared
      </button>
      <button aria-pressed={memory === 'private'} onClick={() => select({agent: speaker, round, memory: 'private'})}>
        <LockKeyhole size={13}/>Private
      </button>
      <button aria-pressed={memory === 'retrieval'} onClick={() => select({agent: speaker, round, memory: 'retrieval'})}>
        <ListFilter size={14}/>Retrieval
      </button>
      <button aria-pressed={memory === 'evolution'} onClick={() => select({agent: speaker, round, memory: 'evolution'})}>
        <History size={14}/>Evolution
      </button>
    </div>}
    <h4>{shared ? 'Visible to' : memory === 'private' ? 'Memory owner' : 'Speaker'}</h4>
    <div className="speakers">{readers.map(id =>
      <button key={id} aria-pressed={id === agent} onClick={() => select({...selection, agent: id})}>
        <Portrait id={id} size={32}/>{title(id)}
      </button>)}</div>
    <select aria-label="Inspect round" disabled={!latest} value={round ?? ''}
      onChange={e => select({...selection, round: Number(e.target.value) || undefined})}>
      <option value="">{latest ? 'Follow latest · Round ' + latest : 'No committed rounds'}</option>
      {debate.rounds.map(r => <option key={r.round_id} value={r.round_id}>Round {r.round_id} · {title(r.stage)}</option>)}
    </select>
  </>
  if (memory) return <div className="agent-view">
    {controls}
    {!record ? <p role="status">Memory appears after the round commits.</p>
      : shared ? <SharedMemory key={path} path={path} debate={debate} reader={agent} through={number} showSource={showSource}/>
      : memory === 'evolution' ? debate.tracks_beliefs
        ? <BeliefHistory key={path} path={path} enabled={enabled} agent={agent} round={number}
            rounds={debate.rounds} showSource={showSource} compact/>
        : <p className="memory-note">This debate did not track beliefs. Choose Decentralized and enable Belief revision
            when starting a debate to follow changes to each speaker’s claims.</p>
      : !enabled ? <div className="private"><h4><LockKeyhole size={13}/>{memory === 'retrieval' ? 'Retrieval trace' : 'Private memory'}</h4>
          <p>Start the local server with <code>--allow-diagnostics</code> to inspect private records.</p>
        </div>
      : <MemoryInspector key={path + memory} path={path} retrieval={memory === 'retrieval'}
          debate={debate} agent={agent} through={number} showSource={showSource}/>}
  </div>

  const progress = events.filter(e => e.agent_id === agent && e.round_id === number)
  const steps = new Map<number, Progress>()
  for (const e of progress) {
    if (e.step && e.tool && !steps.has(e.step)) steps.set(e.step, e)
  }
  return <div className="agent-view">
    {controls}
    {answer ? <Contribution key={path} path={path} answer={answer} enabled={enabled}/> : <>
      <h4>{debate.active ? 'Live tools' : 'Uncommitted round'}</h4>
      <ol>{Array.from(steps.values()).reverse().map(e =>
        <Tool key={e.step} step={e.step!} name={e.tool!} state={title(e.event.split('.')[1])}/>)}</ol>
      <p role="status">{!debate.active ? 'No saved contribution for this round.'
        : steps.size ? 'Evidence appears once the full round commits.' : 'Waiting for tool events…'}</p>
    </>}
  </div>
}
