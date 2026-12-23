import { useState } from 'react'
import { ArrowUpRight, ChevronDown, Clock3, ListFilter } from 'lucide-react'
import { description } from './Activity'
import { duration, issue, sum, timeline } from './usage'
import { title, type Debate, type Round, type StageMetrics } from './model'
import { Portrait } from './Portrait'
import type { Progress } from './useDebate'
import './metrics.css'

const count = (n?: number | null) => n == null ? '—' : n.toLocaleString('en-US')

function Stage({ row, peak }: { row: StageMetrics; peak: number }) {
  const assessment = row.actor === 'orchestrator'
  const speaker = !assessment && row.actor !== 'chair'
  const ms = speaker ? row.turn_ms : row.llm_ms
  const warning = row.failed || row.request_errors || row.correction_count || row.rejection_count
  return <details className="stage">
    <summary>
      {assessment ? <Clock3 size={22}/> : <Portrait id={row.actor} size={26}/>}
      <span>{assessment ? 'Assessment' : title(row.actor)}
        {!!warning && <em>{row.failed || row.request_errors ? 'Error' : 'Recovery'}</em>}
      </span>
      <span className="track"><i style={{width: ((ms ?? 0) / peak * 100) + '%'}}/></span>
      <span>{duration(ms)}</span><ChevronDown size={14}/>
    </summary>
    <dl>
      <dt>LLM calls</dt><dd>{count(row.llm_calls)}</dd>
      <dt>LLM time</dt><dd>{duration(row.llm_ms)}</dd>
      <dt>Input / output tokens</dt><dd>{count(row.input_tokens)} / {count(row.output_tokens)}</dd>
      <dt>Cache hit / miss tokens</dt><dd>{count(row.cache_hits)} / {count(row.cache_misses)}</dd>
      <dt>Request errors</dt><dd>{count(row.request_errors)}</dd>
      {speaker && <>
        <dt>Answer retries</dt><dd>{count(row.correction_count)}</dd>
        <dt>Rejected decisions</dt><dd>{count(row.rejection_count)}</dd>
      </>}
    </dl>
  </details>
}

function Timeline({ events }: { events: Progress[] }) {
  const [issuesOnly, setIssuesOnly] = useState(false)
  const [newest, setNewest] = useState(true)
  const rows = timeline(events)
  const issues = rows.filter(row => issue(row.event))
  const visible = issuesOnly ? issues : rows
  if (newest) visible.reverse()
  const last = events[0]
  const truncated = (events.at(-1)?.sequence ?? 1) > 1
  return <section>
    <h2>Execution timeline</h2>
    {!last ? <p>No buffered events. Committed metrics remain available after a server restart.</p> : <>
      <p>Latest run · {events.length} events · Last event at {duration(last.elapsed_ms)}
        {truncated && ' · Earlier events unavailable'}</p>
      <div className="timeline-controls">
        <button aria-pressed={issuesOnly} onClick={() => setIssuesOnly(!issuesOnly)}>
          <ListFilter size={14}/>Retries &amp; issues ({issues.length})
        </button>
        <select aria-label="Event order" value={newest ? 'new' : 'old'} onChange={e => setNewest(e.target.value === 'new')}>
          <option value="new">Newest first</option><option value="old">Oldest first</option>
        </select>
      </div>
      {!visible.length && <p>No retries or failures in the buffered events.</p>}
      <ol aria-label="Execution events">
        {visible.map(({event, span}) =>
          <li key={event.sequence ?? event.event} className={issue(event) ? 'issue' : ''}>
            <time>{duration(event.elapsed_ms)}</time>
            <div>{description(event)}
              {event.llm_calls != null && <small>{count(event.llm_calls)} calls · {count(event.input_tokens)} in · {count(event.output_tokens)} out</small>}
            </div>
            {span != null && <span title="Duration">{duration(span)}</span>}
          </li>)}
      </ol>
    </>}
  </section>
}

export function Metrics({ debate, events, go }: {
  debate: Debate; events: Progress[]; go: (round: Round) => void
}) {
  const stages = debate.rounds.flatMap(r => r.metrics ?? [])
  const peak = Math.max(.01, ...stages.map(s => s.turn_ms ?? s.llm_ms ?? 0))
  return <div className="metrics">
    <h2>Committed usage</h2>
    {stages.length ? <>
      <div className="totals">
        <div>LLM calls<strong>{count(sum(stages, 'llm_calls'))}</strong></div>
        <div>LLM time<strong>{duration(sum(stages, 'llm_ms'))}</strong></div>
        <div>Input tokens<strong>{count(sum(stages, 'input_tokens'))}</strong></div>
        <div>Output tokens<strong>{count(sum(stages, 'output_tokens'))}</strong></div>
      </div>
      <p>All saved rounds, including earlier runs. Uncommitted attempts are excluded. A dash means unavailable.</p>
    </> : <p>Usage appears after a round commits.</p>}
    <Timeline events={events}/>
    {!!stages.length && <section>
      <h2>Round breakdown</h2>
      <p>Bars show speaker turn time and coordination LLM time. Expand a row for details.</p>
      {debate.rounds.map(round => <div className="round-usage" key={round.round_id}>
        <button onClick={() => go(round)}>Round {round.round_id} · {title(round.stage)} <ArrowUpRight size={14}/></button>
        {round.metrics?.map(row => <Stage key={row.actor} row={row} peak={peak}/>)}
      </div>)}
    </section>}
  </div>
}
