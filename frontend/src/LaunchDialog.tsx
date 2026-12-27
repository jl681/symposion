import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowRight, GitFork, MessagesSquare, Network, Scale, X } from 'lucide-react'
import { launch, title, type MemoryMode, type Session, type Workspace } from './model'
import { initialLimits, memoryHint, memoryLabels, memoryModes, memoryOptions } from './memory'
import { Portrait } from './Portrait'

const formats = [
  ['hybrid', Network, 'Speakers read each other and receive a question from the chair.'],
  ['decentralized', MessagesSquare, 'Speakers exchange arguments directly, without a chair.'],
  ['centralized', Scale, 'The chair selects a challenge for each speaker.'],
  ['independent', GitFork, 'Speakers answer separately without exchanging messages.'],
] as const

export function LaunchDialog({ options, sessions, resume, close, started }: {
  options: Workspace; sessions: Session[]; resume?: Session; close: () => void; started: (id: string) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const memoryLimits = useRef<HTMLDivElement>(null)
  const [name, setName] = useState('')
  const [live, setLive] = useState(resume?.live ?? false)
  const [question, setQuestion] = useState(options.question)
  const [topology, setTopology] = useState<Session['topology']>('hybrid')
  const [agents, setAgents] = useState(['epictetus', 'epicurus'])
  const [provider, setProvider] = useState('deepseek')
  const [model, setModel] = useState('')
  const [revision, setRevision] = useState(false)
  const [dynamic, setDynamic] = useState(false)
  const [memory, setMemory] = useState<MemoryMode>('full')
  const [limits, setLimits] = useState(initialLimits)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const disabled = live && !options.allow_live
  const direct = topology === 'decentralized'

  function limit(field: keyof typeof initialLimits, label: string) {
    return <label>{label}<input type="number" min={1} step={1} max={Number.MAX_SAFE_INTEGER}
      inputMode="numeric" required value={limits[field]}
      onChange={e => setLimits({...limits, [field]: e.target.value})}/></label>
  }

  useEffect(() => {
    const element = dialog.current!
    element.showModal()
    element.querySelector('input')?.focus()
    return () => element.close()
  }, [])

  useEffect(() => {
    memoryLimits.current?.scrollIntoView({block: 'nearest'})
  }, [memory])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || disabled) return
    if (!resume && sessions.some(s => s.name === name.trim())) {
      setError('Session name already in use. Choose another name.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const result = await launch(resume ? { live: resume.live } : {
        name: name.trim(), topology, live, agents,
        ...memoryOptions(memory, limits),
        ...(live && { question: question.trim(), provider, model: model.trim() || null }),
        ...(direct && { structured_arguments: true, belief_revision: revision, dynamic_termination: dynamic }),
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
          <label>Session name<input required maxLength={120} placeholder="e.g. The nature of happiness"
            value={name} onChange={e => setName(e.target.value)}/></label>
          <div className="mode">
            <button type="button" aria-pressed={!live} onClick={() => {setLive(false); setAgents(['epictetus','epicurus'])}}>Scripted preview</button>
            <button type="button" aria-pressed={live} onClick={() => setLive(true)}>Live model</button>
          </div>
          <label>Question<textarea required readOnly={!live} rows={2} maxLength={8000}
            value={live ? question : options.question} onChange={e => setQuestion(e.target.value)}/></label>
          {!live && <small>Fixed question and scripted answers. No API calls.</small>}
          {live && <div className="pair">
            <label>Provider<select value={provider} onChange={e => {setProvider(e.target.value); setModel('')}}>
              {options.providers.map(p => <option key={p} value={p}>{p}</option>)}</select></label>
            <label>Model<input value={model} maxLength={128} onChange={e => setModel(e.target.value)} placeholder="Server default"/></label>
          </div>}
          <div className="pair">{agents.map((agent, i) =>
            <label key={i}>Speaker {i + 1}<span className="speaker"><Portrait id={agent} size={26}/>
              <select value={agent} onChange={e => setAgents(agents.map((a,j) =>
                i === j ? e.target.value : a === e.target.value ? agent : a))}>
                {options.agents.filter(a => live || a !== 'mill').map(a => <option key={a} value={a}>{title(a)}</option>)}
              </select></span></label>)}</div>
          <strong>Topology</strong>
          <div className="formats">{formats.map(([key, Icon]) =>
            <button type="button" key={key} aria-pressed={key === topology} onClick={() => setTopology(key)}>
              <Icon size={17}/>{title(key)}
            </button>)}</div>
          <small>{formats.find(([key]) => key === topology)?.[2]}</small>
          {direct && <div className="pair">
            <label className="check"><input type="checkbox" checked={revision} onChange={e => setRevision(e.target.checked)}/>Belief revision</label>
            <label className="check"><input type="checkbox" checked={dynamic} onChange={e => setDynamic(e.target.checked)}/>Dynamic termination</label>
          </div>}
          <div className="memory-mode">
            <strong id="memory-label">Memory</strong>
            <div className="mode" role="group" aria-labelledby="memory-label" aria-describedby="memory-hint">
              {memoryModes.map(mode => <button key={mode} type="button" aria-pressed={memory === mode}
                onClick={() => setMemory(mode)}>{memoryLabels[mode]}</button>)}
            </div>
          </div>
          <small id="memory-hint" aria-live="polite">{memoryHint(memory, topology, dynamic, limits.window_size)}</small>
          {memory !== 'full' && <div className="memory-limits" ref={memoryLimits}>
            {limit('window_size', 'Recent rounds')}
            {memory === 'recall' && <>
              {limit('memory_top_k', 'History items')}
              {limit('max_memory_chars', 'Character limit')}
            </>}
          </div>}
        </>}
        {disabled ? <div className="warning">Live requests are disabled. Restart the server with <code>symposion serve --allow-live</code></div>
          : live && <label className="check warning" key={provider + "/" + model}><input type="checkbox" required/>
            I agree to paid API requests using {resume?.provider ?? provider} ({resume?.model || model.trim() || 'server default'}).</label>}
      </fieldset></div>
      {error && <div role="alert">{error}</div>}
      <footer><button type="button" disabled={busy} onClick={close}>Cancel</button>
        <button className="primary" disabled={busy || disabled || (!resume && (!name.trim() || (live && !question.trim())))}>
          {busy ? 'Starting…' : resume ? 'Resume debate' : 'Start debate'}<ArrowRight size={16}/>
        </button>
      </footer>
    </form>
  </dialog>
}
