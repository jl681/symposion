import { ArrowUpRight, ChevronDown } from 'lucide-react'
import { locateClaim } from './sources'
import type { ClaimLocation, Debate } from '../shared/model'
import { memoryLabels } from './memory'
import { title } from '../shared/labels'
import { traceSummary, type Candidate, type RetrievalReport } from './retrieval'

const outcomes = {
  included: 'Included', window: 'In window', revision: 'In revision', budget: 'Over budget',
  top_k: 'History limit', duplicate: 'Duplicate', no_match: 'No match',
}
const matches = {focus: 'Exact focus', message: 'Same message', topic: 'Topic match'}

export function RetrievalTrace({ trace, debate, showSource }: {
  trace: RetrievalReport; debate: Debate; showSource: (location: ClaimLocation) => void
}) {
  const summary = traceSummary(trace)
  if (trace.status === 'missing') return <p role="status">{summary.note}</p>

  function entry(item: Candidate) {
    const included = item.outcome === 'included'
    return <details className="trace-entry" key={item.kind + '/' + item.sources[0].message_id + '/' + item.sources[0].ref_id}
      open={included}>
      <summary>
        <span>{item.rank && '#' + item.rank + ' '}{title(item.kind)}</span>
        <small>{included ? item.chars + ' chars' : outcomes[item.outcome]}</small>
        <ChevronDown size={14}/>
      </summary>
      <p className="trace-text">{item.text}</p>
      <p>Saved R{item.recorded_round}{item.match && ' · ' + matches[item.match]}</p>
      {item.match && <p>Overlap · Focus {item.focus_overlap} · Question {item.question_overlap}</p>}
      {item.outcome === 'revision' && <p>The current revision already carries this belief.</p>}
      {item.outcome === 'budget' && <p>Needed {item.chars} characters. Only complete records fit.</p>}
      {item.outcome === 'window' && <p>The source is already in the recent rounds.</p>}
      {item.outcome === 'top_k' && <p>Earlier selections filled all history slots.</p>}
      {item.outcome === 'duplicate' && <p>{item.rank != null
        ? 'The selected peer message already contains this question.'
        : 'A higher match has the same kind, speakers and wording.'}</p>}
      {item.outcome === 'no_match' && <p>No exact focus or matching terms in the focus or question.</p>}
      <div className="memory-links">{item.sources.map(({message_id, ref_id}) => {
        const source = locateClaim(debate.rounds, message_id, ref_id)
        return source && source.round <= item.recorded_round && item.recorded_round < trace.round_id
          ? <button key={message_id} onClick={() => showSource(source)}>
              {title(source.agent)} · R{source.round} · {ref_id}<ArrowUpRight size={13}/>
            </button>
          : <small key={message_id}>Source unavailable</small>
      })}</div>
    </details>
  }

  return <div className="retrieval">
    <p><b>{memoryLabels[trace.memory]}</b> · {trace.scripted ? 'Preview only. No model call.' : 'Answer request'}</p>
    <p>{summary.note}</p>
    {trace.memory === 'recall' && !trace.recall_ran &&
      <p>Recall starts at round {trace.window_size! + 2} with a limit of {trace.memory_top_k} history items
        and {trace.max_memory_chars?.toLocaleString()} characters.</p>}
    {summary.included && <>
      <h5>{summary.included.length} of {trace.candidates.length} candidates {trace.scripted ? 'packed' : 'injected'}</h5>
      <div className="trace-budget">
        <span>{trace.memory_chars.toLocaleString()} / {trace.max_memory_chars?.toLocaleString()} chars</span>
        <span>{summary.history} / {trace.memory_top_k} history items</span>
      </div>
      <progress aria-label="Memory characters used" value={trace.memory_chars} max={trace.max_memory_chars!}/>
      {!trace.candidates.length ? <p>No visible records to rank.</p> : <>
        {summary.included.length ? summary.included.map(entry) : <p>No optional memory fit the selection rules.</p>}
        {!!summary.excluded.length && <>
          <h4>Excluded · {summary.excluded.length}</h4>
          {summary.excluded.map(entry)}
        </>}
        <p>History ranks by focus, message, then topic. Ties use term overlap and source recency.
          Beliefs use characters only. Counts include sources and formatting.
          Peer readings show only the thesis here.</p>
      </>}
    </>}
  </div>
}
