import { useEffect, useRef, useState } from 'react'
import { ChevronDown, LockKeyhole } from 'lucide-react'
import { beliefTimelines } from './sources'
import type { ClaimLocation, Round } from '../shared/model'
import { title } from '../shared/labels'

const labels = {
  opening: 'Opening', retain: 'Retained', clarify: 'Clarified',
  narrow: 'Narrowed', replace: 'Replaced', retract: 'Withdrawn',
}

export function BeliefHistory({ path, enabled, agent, round, rounds, showSource, compact }: {
  path: string; enabled: boolean; agent: string; round: number; rounds: Round[]; compact?: boolean
  showSource: (location: ClaimLocation) => void
}) {
  const [timelines, setTimelines] = useState<ReturnType<typeof beliefTimelines>>()
  const [status, setStatus] = useState<'ready' | 'loading' | 'error'>('ready')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  async function reveal() {
    const controller = new AbortController()
    request.current = controller
    setStatus('loading')
    try {
      const result = await fetch('/api/debates' + path + '/beliefs', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({confirm: true}), signal: controller.signal,
      })
      if (!result.ok) throw new Error()
      const events = await result.json()
      if (controller.signal.aborted) return
      setTimelines(beliefTimelines(rounds, agent, round, events))
      setStatus('ready')
    } catch {
      if (!controller.signal.aborted) setStatus('error')
    }
  }

  function link(label: string, location: ClaimLocation) {
    return <button onClick={() => showSource(location)}>
      {label} · {title(location.agent)} · R{location.round} · {location.ref}
    </button>
  }

  const scope = title(agent) + ' through round ' + round
  const hide = timelines && <button onClick={() => setTimelines(undefined)}>{compact ? 'Hide' : 'Hide private history'}</button>
  return <section className={compact ? 'beliefs memory-view' : 'beliefs'}>
    {compact ? <div className="memory-heading"><h4><LockKeyhole size={13}/>Memory evolution</h4>{hide}</div>
      : <><h2>Belief evolution <LockKeyhole size={15}/></h2>{hide}</>}
    {!enabled ? <p>Private history is disabled. Start the server with <code>--allow-diagnostics</code> to enable access.</p>
      : !timelines ? <>
        {compact && <p>Follow changes to claims by {scope}. Open the speaker’s source or the peer argument that triggered a decision.</p>}
        <button className={compact ? 'memory-reveal' : undefined} disabled={status === 'loading'} onClick={reveal}>
          {status === 'loading' ? 'Loading…' : compact ? 'Reveal memory evolution' : 'Reveal private history for ' + scope}
        </button>
        {status === 'error' && <p role="alert">History unavailable. Check the saved session and diagnostics permissions, then retry.</p>}
      </> : !timelines.length ? <p>No tracked claims through round {round}.</p>
      : <>
        <p className="belief-scope">{scope}</p>
        {timelines.map((steps, i) => {
          const opening = steps[0]
          const latest = steps.at(-1)!
          return <details key={opening.id} open={!compact || i === 0}>
            <summary>
              {title(opening.role)} · {opening.source.ref}
              <small className={latest.active ? '' : 'withdrawn'}>{latest.active ? 'Active' : 'Withdrawn'} · v{latest.version}</small>
              <ChevronDown size={15}/>
            </summary>
            <ol>{steps.map(step =>
              <li key={step.round_id} data-operation={step.operation}>
                <strong>R{step.round_id} · {labels[step.operation]}</strong>
                <span>v{step.version}</span>
                {step.operation === 'retain' ? <p className="retained">Kept the same wording.</p>
                  : <p>{step.active ? step.claim : step.withdrawal}</p>}
                <div className="claim-links">
                  {link('Source', step.source)}
                  {step.trigger && link('Trigger', step.trigger)}
                </div>
              </li>)}</ol>
          </details>
        })}
      </>}
  </section>
}
