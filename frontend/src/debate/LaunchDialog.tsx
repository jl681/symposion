import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowRight, ChevronDown, SlidersHorizontal, X } from 'lucide-react'
import { launch } from '../shared/api'
import { suggestSessionName, title } from '../shared/labels'
import type { Session, Workspace } from '../shared/model'
import { initialLimits, memoryHint, memoryLabels, memoryModes, memoryOptions } from '../memory/memory'
import { Portrait } from '../shared/Portrait'

export function LaunchDialog({ options, sessions, resume, close, started }: {
  options: Workspace; sessions: Session[]; resume?: Session; close: () => void; started: (id: string) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const settings = useRef<HTMLDetailsElement>(null)
  const nameInput = useRef<HTMLInputElement>(null)
  const memoryLimits = useRef<HTMLDivElement>(null)
  const [name, setName] = useState('')
  const [question, setQuestion] = useState(options.question)
  const [agents, setAgents] = useState(['epictetus', 'epicurus'])
  const [provider, setProvider] = useState('deepseek')
  const [model, setModel] = useState('')
  const [revision, setRevision] = useState(options.defaults.belief_revision)
  const [dynamic, setDynamic] = useState(options.defaults.dynamic_termination)
  const [memory, setMemory] = useState(options.defaults.memory)
  const [limits, setLimits] = useState(initialLimits)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const disabled = !options.allow_live || resume?.live === false
  const suggestedName = resume ? '' : suggestSessionName(question, sessions)
  const canStart = !busy && !disabled && confirmed && (!!resume || !!question.trim())

  function limit(field: keyof typeof initialLimits, label: string) {
    return <label>{label}<input type="number" min={1} step={1} max={Number.MAX_SAFE_INTEGER}
      inputMode="numeric" required value={limits[field]}
      onChange={e => setLimits({...limits, [field]: e.target.value})}/></label>
  }

  useEffect(() => {
    const element = dialog.current!
    element.showModal()
    element.querySelector('textarea')?.focus()
    return () => element.close()
  }, [])

  useEffect(() => {
    memoryLimits.current?.scrollIntoView({block: 'nearest'})
  }, [memory])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!canStart) return
    if (!resume && name.trim() && sessions.some(s => s.name === name.trim())) {
      settings.current!.open = true
      nameInput.current?.focus()
      setError('Session name already in use. Choose another name.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await launch(resume ? { live: true } : {
        name: name.trim() || suggestedName, live: true, agents,
        ...memoryOptions(memory, limits),
        question: question.trim(), provider, model: model.trim() || null,
        belief_revision: revision, dynamic_termination: dynamic,
      }, resume?.debate_id)
      started(result.debate_id)
    } catch (e) {
      setError(e instanceof TypeError ? 'Connection lost. Refresh sessions before retrying.' : (e as Error).message)
      setBusy(false)
    }
  }

  return <dialog ref={dialog} aria-labelledby="form-title" onCancel={e => { e.preventDefault(); if (!busy) close() }}>
    <form onSubmit={submit}>
      <header><h2 id="form-title">{resume ? 'Resume debate' : 'New debate'}</h2>
        <button type="button" aria-label="Close" disabled={busy} onClick={close}><X size={19}/></button>
      </header>
      <div className="launch-options"><fieldset disabled={busy}>
        {resume ? <div className="recap">
          <strong>{resume.name}</strong><p>{resume.question}</p>
          {title(resume.topology)} · {resume.agents.map(title).join(' & ')}
          {resume.memory && <p>Memory · {memoryLabels[resume.memory]} (saved settings)</p>}
          {resume.live && <p>{resume.provider} · {resume.model}</p>}
          <p>Continue from the last committed round. Any unfinished round will start over.</p>
        </div> : <>
          <label>Question<textarea required rows={2} maxLength={8000} placeholder="What should the speakers debate?"
            value={question} onChange={e => setQuestion(e.target.value)}/></label>
          <div className="pair">{agents.map((agent, i) =>
            <label key={i}>Speaker {i + 1}<span className="speaker"><Portrait id={agent} size={26}/>
              <select value={agent} onChange={e => setAgents(agents.map((a,j) =>
                i === j ? e.target.value : a === e.target.value ? agent : a))}>
                {options.agents.map(a => <option key={a} value={a}>{title(a)}</option>)}
              </select></span></label>)}</div>
          <details className="launch-settings" ref={settings}
            onInvalidCapture={e => {e.currentTarget.open = true}}
            onToggle={e => {
              if (e.currentTarget.open) e.currentTarget.scrollIntoView({block: 'nearest'})
            }}>
            <summary><SlidersHorizontal size={16}/>Debate settings
              <span>{dynamic ? '2–5' : '3'} rounds · {memoryLabels[memory]}{!revision && ' · Revision off'}</span>
              <ChevronDown size={16}/>
            </summary>
            <div className="settings-fields">
              <label>Session name<input ref={nameInput} maxLength={120} placeholder={suggestedName || 'Use the question'}
                value={name} onChange={e => {setName(e.target.value); setError('')}}/></label>
              <small>Leave blank to use the question with a number if needed.</small>
              <div className="pair">
                <label>Provider<select value={provider} onChange={e => {
                  setProvider(e.target.value); setModel(''); setConfirmed(false)
                }}>
                  {options.providers.map(p => <option key={p} value={p}>{p}</option>)}</select></label>
                <label>Model<input value={model} maxLength={128} placeholder="Server default"
                  onChange={e => {setModel(e.target.value); setConfirmed(false)}}/></label>
              </div>
              <div className="pair">
                <label className="check"><input type="checkbox" checked={revision} onChange={e => setRevision(e.target.checked)}/>Belief revision</label>
                <label className="check"><input type="checkbox" checked={dynamic} onChange={e => setDynamic(e.target.checked)}/>Dynamic termination</label>
              </div>
              <div className="memory-mode">
                <strong id="memory-label">Memory</strong>
                <div className="mode" role="group" aria-labelledby="memory-label" aria-describedby="memory-hint">
                  {memoryModes.map(mode => <button key={mode} type="button" aria-pressed={memory === mode}
                    onClick={() => setMemory(mode)}>{memoryLabels[mode]}</button>)}
                </div>
              </div>
              <small id="memory-hint" aria-live="polite">{memoryHint(memory, dynamic, limits.window_size)}</small>
              {memory !== 'full' && <div className="memory-limits" ref={memoryLimits}>
                {limit('window_size', 'Recent rounds')}
                {memory === 'recall' && <>
                  {limit('memory_top_k', 'History items')}
                  {limit('max_memory_chars', 'Character limit')}
                </>}
              </div>}
            </div>
          </details>
        </>}
      </fieldset></div>
      <div className="launch-confirm">
        {disabled ? <div className="warning">Live requests are disabled. Restart the server with <code>symposion serve --allow-live</code></div>
          : <label className="check warning"><input type="checkbox" required checked={confirmed} disabled={busy}
            onChange={e => setConfirmed(e.target.checked)}/>
            I agree to paid API requests using {resume?.provider ?? provider} ({resume?.model || model.trim() || 'server default'}).</label>}
      </div>
      {error && <div role="alert">{error}</div>}
      <footer><button type="button" disabled={busy} onClick={close}>Cancel</button>
        <button className="primary" disabled={!canStart}>
          {busy ? 'Starting…' : resume ? 'Resume debate' : 'Start debate'}<ArrowRight size={16}/>
        </button>
      </footer>
    </form>
  </dialog>
}
