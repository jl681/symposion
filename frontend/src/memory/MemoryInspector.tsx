import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, LockKeyhole } from 'lucide-react'
import { locateMemorySource, type MemorySource } from './sources'
import type { ClaimLocation, Debate } from '../shared/model'
import { title } from '../shared/labels'
import { RetrievalTrace } from './RetrievalTrace'
import type { RetrievalReport } from './retrieval'

type Memory = MemorySource & (
  | { kind: 'belief'; role: string; claim: string }
  | { kind: 'peer_reading'; thesis: string; qualifications: string; uncertainty: string }
)

interface Snapshot { owner_id: string; through_round: number; records: Memory[] }

export function MemoryInspector({ path, debate, agent, through, retrieval, showSource }: {
  path: string; debate: Debate; agent: string; through: number; retrieval: boolean
  showSource: (location: ClaimLocation) => void
}) {
  // The parent keys this component by debate, committed round, speaker and view.
  const [data, setData] = useState<Snapshot | RetrievalReport>()
  const records = data && 'records' in data ? data.records : undefined
  const [status, setStatus] = useState<'ready' | 'loading' | 'error'>('ready')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  async function reveal() {
    const controller = new AbortController()
    request.current = controller
    setStatus('loading')
    try {
      const response = await fetch('/api/debates' + path + (retrieval ? '/retrieval-trace' : '/memory'), {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({confirm: true}), signal: controller.signal,
      })
      if (!response.ok) throw new Error()
      const result: Snapshot | RetrievalReport = await response.json()
      if (controller.signal.aborted) return
      if (retrieval) {
        if (!('status' in result) || result.agent_id !== agent || result.round_id !== through) throw new Error()
      } else if (!('records' in result) || result.owner_id !== agent || result.through_round !== through) throw new Error()
      setData(result)
      setStatus('ready')
    } catch {
      if (!controller.signal.aborted) setStatus('error')
    }
  }

  function entry(record: Memory) {
    const source = locateMemorySource(debate.rounds, record, through)
    const reading = record.kind === 'peer_reading'
    return <div className="memory-entry" key={[record.kind, record.round_id, record.source_message, record.source_ref].join('/')}>
      <h5>{reading ? 'On ' + title(record.subject_id) : title(record.role)}<span>Saved R{record.round_id}</span></h5>
      <p>{reading ? record.thesis : record.claim}</p>
      {reading && record.qualifications && <p><b>Qualifications</b> {record.qualifications}</p>}
      {reading && record.uncertainty && <p><b>Uncertainty</b> {record.uncertainty}</p>}
      {source ? <button onClick={() => showSource(source)}>
            {reading ? 'Focus' : 'Source'} · {title(source.agent)} · R{source.round} · {source.ref}<ArrowUpRight size={14}/>
          </button>
        : <small>Source unavailable</small>}
    </div>
  }

  const beliefs = records?.filter(r => r.kind === 'belief') ?? []
  const readings = records?.filter(r => r.kind === 'peer_reading').reverse() ?? []
  return <section className="memory-view">
    <div className="memory-heading">
      <h4><LockKeyhole size={13}/>{retrieval ? 'Retrieval trace' : 'Private memory'}</h4>
      {data && <button onClick={() => setData(undefined)}>Hide</button>}
    </div>
    {!data ? <>
      {retrieval ? <p>Inspect the history, private candidates and budget used to prepare {title(agent)}’s round {through} answer.</p>
        : <p>View {title(agent)}’s active beliefs and readings of other speakers through round {through}.</p>}
      <button className="memory-reveal" onClick={reveal} disabled={status === 'loading'}>
        {status === 'loading' ? 'Loading…' : retrieval ? 'Reveal retrieval trace' : 'Reveal private memory'}
      </button>
      {status === 'error' && <p role="alert">Memory unavailable. Check the saved session and diagnostics permissions.</p>}
    </> : 'status' in data ? <RetrievalTrace trace={data} debate={debate} showSource={showSource}/>
    : !data.records.length ? <p>No active beliefs or peer readings through round {through}.
      {debate.topology !== 'decentralized' || !debate.tracks_beliefs
        ? ' To track beliefs, choose Decentralized and enable Belief revision.' : ''}</p>
    : <>
      <p>Saved through round {through}. Select a source to inspect the public argument.</p>
      {!!beliefs.length && <><h4>Active beliefs · {beliefs.length}</h4>{beliefs.map(entry)}</>}
      {!!readings.length && <><h4>Peer readings · {readings.length}</h4>{readings.map(entry)}</>}
    </>}
  </section>
}
