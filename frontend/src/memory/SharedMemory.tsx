import { useEffect, useState } from 'react'
import { ArrowUpRight, CircleHelp, CornerDownRight, Handshake, MessagesSquare } from 'lucide-react'
import { sharedEntries, type Disagreement, type QuestionThread, type SharedEntry, type SharedRecord } from './sources'
import type { ClaimLocation, Debate } from '../shared/model'
import { request } from '../shared/api'
import { title } from '../shared/labels'

interface Snapshot { reader_id: string; through_round: number }

const responseLabel = { answer_question: 'answered', clarify: 'asked for clarification', defer: 'deferred' }
const reviewLabel = { accept_answer: 'accepted the answer', object: 'objected', agree: 'agreed on a point' }

function audience(id: string) {
  if (id === 'user') return 'you'
  return id === 'all' ? 'all speakers' : title(id)
}

export function SharedMemory({ path, debate, reader, through, showSource }: {
  path: string; debate: Debate; reader: string; through: number; showSource: (location: ClaimLocation) => void
}) {
  const [data, setData] = useState<ReturnType<typeof sharedEntries>>()
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setFailed(false)
    Promise.all([
      request<Snapshot & {records: SharedRecord[]}>(path + '/shared-memory', controller.signal),
      request<Snapshot & {questions: QuestionThread[]; disagreements: Disagreement[]}>(path + '/questions', controller.signal),
    ]).then(([snapshot, questions]) => {
      if (controller.signal.aborted) return
      if ([snapshot, questions].some(s => s.reader_id !== reader || s.through_round !== through)) throw new Error()
      setData(sharedEntries(debate.rounds, debate.agents, through, snapshot.records, reader,
        questions.questions, questions.disagreements))
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [path, reader, through, debate.rounds, debate.agents, attempt])

  function entry(item: SharedEntry) {
    const {thread, parent} = item
    const first = item.links[0]
    return <div className="memory-entry" key={[item.round, first.agent, first.ref].join('/')}>
      <div className="question-meta">
        <span>Round {item.round}{thread && ' · For ' + audience(thread.addressed_to)}</span>
        {thread && <strong data-status={thread.resolution}>
          {title(thread.status)}{thread.status === 'answered' && ' · ' + title(thread.resolution)}
        </strong>}
      </div>
      <p>{item.text}</p>
      <div className="memory-links">{item.links.map(link =>
        <button key={link.agent + '/' + link.ref} onClick={() => showSource(link)}
          aria-label={'Open ' + title(link.agent) + ' · R' + link.round + ' · ' + link.ref}>
          {title(link.agent)} · {link.ref}<ArrowUpRight size={13}/>
        </button>)}
        {parent && <button onClick={() => showSource(parent)}>
          Clarifies R{parent.round} · {title(parent.agent)} · {parent.ref}<ArrowUpRight size={13}/>
        </button>}
      </div>
      {thread?.responses.map(reply =>
        <div key={reply.message_id}>
          <button className="question-reply"
            onClick={() => showSource({round: reply.round_id, agent: reply.sender_id})}>
            <CornerDownRight size={13}/>
            R{reply.round_id} · {title(reply.sender_id)} {reply.act ? responseLabel[reply.act] : 'replied'}
            <ArrowUpRight size={13}/>
          </button>
          {thread.reviews?.filter(r => r.answer_id === reply.message_id).map(review =>
            <button className="question-reply answer-review" key={review.message_id}
              onClick={() => showSource({round: review.round_id, agent: thread.sender_id})}>
              <CornerDownRight size={13}/>
              R{review.round_id} · {title(thread.sender_id)} {reviewLabel[review.act]}
              <ArrowUpRight size={13}/>
            </button>)}
        </div>)}
    </div>
  }

  if (failed) return <div role="alert">Could not verify shared memory.
    <button onClick={() => setAttempt(attempt + 1)}>Retry</button></div>
  if (!data) return <p role="status">Loading shared memory…</p>
  if (debate.topology === 'independent') return <p className="memory-note">
    Independent speakers publish no messages to each other. There is no shared memory.</p>
  const {agreements, issues, disagreements} = data
  const tracked = issues.filter(i => i.thread)
  const resolved = tracked.filter(i => i.thread?.resolution === 'resolved').length
  return <section className="memory-view shared-view">
    {debate.topology === 'centralized' && <p className="memory-note">{reader === 'chair'
      ? 'The Chair sees both openings.' : title(reader) + ' sees only their own opening. Choose Chair to see both.'}</p>}
    {disagreements.length > 0 && <>
      <h4><MessagesSquare size={15}/>Open objections · {disagreements.length}</h4>
      {disagreements.map(({source, text, links, persistent}) =>
        <div className="memory-entry" key={[source.round, source.agent, source.ref].join('/')}>
          <span>{persistent ? 'Challenged across rounds' : 'Challenged point'}</span>
          <p>{text}</p>
          <div className="memory-links">
            <button onClick={() => showSource(source)}>
              R{source.round} · {title(source.agent)} · {source.ref}<ArrowUpRight size={13}/>
            </button>
            {links.map(link => <button key={link.agent + link.round} onClick={() => showSource(link)}>
              R{link.round} · {title(link.agent)} objected<ArrowUpRight size={13}/>
            </button>)}
          </div>
        </div>)}
    </>}
    <h4><CircleHelp size={15}/>Questions · {issues.length}</h4>
    {tracked.length > 0 && <p>{tracked.length - resolved} unresolved · {resolved} resolved.
      Only the person who asked can accept an answer.</p>}
    {issues.some(item => !item.thread) && <p>Older questions without an addressee have no response status.</p>}
    {issues.length ? issues.map(entry) : <p className="memory-empty">No visible questions through round {through}.</p>}
    <h4><Handshake size={15}/>Agreements · {agreements.length}</h4>
    <p>Every speaker must explicitly endorse the same wording in one round.</p>
    {agreements.length ? agreements.map(entry) : <p className="memory-empty">No visible agreement through round {through}.</p>}
  </section>
}
