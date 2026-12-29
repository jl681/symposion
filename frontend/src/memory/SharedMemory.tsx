import { useEffect, useState } from 'react'
import { ArrowUpRight, CircleHelp, Handshake } from 'lucide-react'
import { sharedEntries, type SharedEntry, type SharedRecord } from './sources'
import type { ClaimLocation, Debate } from '../shared/model'
import { request } from '../shared/api'
import { title } from '../shared/labels'

interface Snapshot { reader_id: string; through_round: number; records: SharedRecord[] }

export function SharedMemory({ path, debate, reader, through, showSource }: {
  path: string; debate: Debate; reader: string; through: number; showSource: (location: ClaimLocation) => void
}) {
  const [data, setData] = useState<ReturnType<typeof sharedEntries>>()
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setFailed(false)
    request<Snapshot>(path + '/shared-memory', controller.signal).then(snapshot => {
      if (controller.signal.aborted) return
      if (snapshot.reader_id !== reader || snapshot.through_round !== through) throw new Error()
      setData(sharedEntries(debate.rounds, debate.agents, through, snapshot.records))
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [path, reader, through, debate.rounds, debate.agents, attempt])

  function entry(item: SharedEntry) {
    return <div className="memory-entry" key={item.round + '/' + item.text}>
      <span>Round {item.round}</span>
      <p>{item.text}</p>
      <div className="memory-links">{item.links.map(link =>
        <button key={link.agent + '/' + link.ref} onClick={() => showSource(link)}
          aria-label={'Open ' + title(link.agent) + ' · R' + link.round + ' · ' + link.ref}>
          {title(link.agent)} · {link.ref}<ArrowUpRight size={13}/>
        </button>)}</div>
    </div>
  }

  if (failed) return <div role="alert">Could not verify shared memory.
    <button onClick={() => setAttempt(attempt + 1)}>Retry</button></div>
  if (!data) return <p role="status">Loading shared memory…</p>
  if (debate.topology === 'independent') return <p className="memory-note">
    Independent speakers publish no messages to each other. There is no shared memory.</p>
  const {agreements, issues} = data
  return <section className="memory-view shared-view">
    {debate.topology === 'centralized' && <p className="memory-note">{reader === 'chair'
      ? 'The Chair sees both openings.' : title(reader) + ' sees only their own opening. Choose Chair to see both.'}</p>}
    <h4><Handshake size={15}/>Agreements · {agreements.length}</h4>
    <p>Every speaker must explicitly endorse the same wording in one round.</p>
    {agreements.length ? agreements.map(entry) : <p className="memory-empty">No visible agreement through round {through}.</p>}
    <h4><CircleHelp size={15}/>Open issues · {issues.length}</h4>
    <p>Published questions, grouped by round and wording. Resolution is not tracked.</p>
    {issues.length ? issues.map(entry) : <p className="memory-empty">No visible questions through round {through}.</p>}
  </section>
}
