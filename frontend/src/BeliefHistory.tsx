import { useState } from 'react'
import { LockKeyhole } from 'lucide-react'
import { title } from './model'

interface Entry {
  id: string
  role: string
  round_id: number
  operation: 'opening' | 'retain' | 'clarify' | 'narrow' | 'replace' | 'retract'
  claim: string
  active: boolean
  previous?: string
  withdrawal?: string
  source_message: string
  source_ref: string
  trigger_message?: string
  trigger_ref?: string
}

export function BeliefHistory({ path, enabled, agent, round, jump }: {
  path: string; enabled: boolean; agent: string; round: number
  jump: (message: string, ref: string) => void
}) {
  const [entries, setEntries] = useState<Entry[]>()
  const [status, setStatus] = useState<'ready'|'loading'|'error'>('ready')
  async function reveal() {
    setStatus('loading')
    try {
      const result = await fetch('/api/debates' + path + '/beliefs', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({confirm: true}),
      })
      if (!result.ok) throw new Error()
      setEntries(await result.json())
      setStatus('ready')
    } catch { setStatus('error') }
  }

  return <section className="beliefs">
    <h2>Belief evolution <LockKeyhole size={15}/></h2>
    {!enabled ? <p>Private history is disabled. Start the server with <code>--allow-diagnostics</code> to enable access.</p>
      : entries ? <>
        <button onClick={() => setEntries(undefined)}>Hide private history</button>
        {!entries.length && <p>No tracked claims through round {round}.</p>}
        {entries.filter(e => e.operation === 'opening').map(opening =>
          <div key={opening.id}>
            <h4>{title(opening.role)} · {opening.id}</h4>
            <ol>{entries.filter(e => e.id === opening.id).map(e =>
              <li key={e.round_id}>
                <strong>Round {e.round_id} · {title(e.operation)}</strong>
                {!e.active && <small>Inactive</small>}
                {e.previous && e.operation !== 'retain' && <p className="prior">Previously · {e.previous}</p>}
                <p>{e.active ? e.claim : e.withdrawal}</p>
                <div className="claim-links">
                  <button onClick={() => jump(e.source_message, e.source_ref)}>Source · {e.source_message}/{e.source_ref}</button>
                  {e.trigger_message && e.trigger_ref &&
                    <button onClick={() => jump(e.trigger_message!, e.trigger_ref!)}>Trigger · {e.trigger_message}/{e.trigger_ref}</button>}
                </div>
              </li>)}</ol>
          </div>)}
      </> : <>
        <button disabled={status === 'loading'} onClick={reveal}>
          {status === 'loading' ? 'Loading…' : 'Reveal private history for ' + title(agent) + ' through round ' + round}
        </button>
        {status === 'error' && <p role="alert">History unavailable. Check diagnostics permissions and retry.</p>}
      </>}
  </section>
}
