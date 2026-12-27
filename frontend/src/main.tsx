import { StrictMode, useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BookOpen, ChevronRight, Database, LibraryBig, MessagesSquare, PanelLeft, PanelRight, Plus, RefreshCw, Search, X } from 'lucide-react'
import type { Selection } from './AgentInspector'
import type { ClaimLocation } from './argumentGraph'
import { Discussion, Inspector } from './Discussion'
import { type Workspace, type Session, type Round, request, status } from './model'
import { examples } from './examples'
import column from './column.svg'
import { LaunchDialog } from './LaunchDialog'
import { Activity } from './Activity'
import { useDebate } from './useDebate'
import './style.css'
import './live.css'

function useWide(minWidth: number) {
  const query = '(min-width: ' + minWidth + 'px)'
  const [wide, setWide] = useState(() => matchMedia(query).matches)
  useEffect(() => {
    const media = matchMedia(query)
    const change = () => setWide(media.matches)
    media.addEventListener('change', change)
    return () => media.removeEventListener('change', change)
  }, [query])
  return wide
}

function App() {
  const desktop = useWide(1100)
  const tablet = useWide(800)
  const [library, setLibrary] = useState(tablet)
  const [inspector, setInspector] = useState(desktop)
  const [selection, setSelection] = useState<Selection>()
  const [claim, setClaim] = useState<ClaimLocation>()
  const [query, setQuery] = useState('')
  const [sessions, setSessions] = useState<Session[]>([])
  const [connected, setConnected] = useState<boolean | null>(null)
  const [revision, setRevision] = useState(0)
  const [id, setId] = useState('')
  const [options, setOptions] = useState<Workspace>()
  const [dialog, setDialog] = useState<'new' | Session>()
  const [catalog, setCatalog] = useState(0)
  const updateCatalog = useCallback(() => setCatalog(v => v + 1), [])
  const [tab, setTab] = useState<'discussion' | 'sources' | 'arguments' | 'metrics'>('discussion')
  const example = examples.find(d => d.debate_id === id)
  const { snapshot, events, reconnecting, error } = useDebate(example ? '' : id, revision, updateCatalog)
  const debate = example ?? snapshot
  const inspecting = inspector && !!debate
  const overlay = (library && !tablet) || (inspecting && !desktop)

  useEffect(() => { setLibrary(tablet); setInspector(desktop) }, [desktop, tablet])
  useEffect(() => {
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !document.querySelector('dialog[open]')) {
        if (!tablet) setLibrary(false)
        if (!desktop) setInspector(false)
      }
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [desktop, tablet])

  useEffect(() => {
    const c = new AbortController()
    request<Session[]>('', c.signal).then(rows => {
      if (c.signal.aborted) return
      rows.sort((a, b) => b.created_at.localeCompare(a.created_at))
      setSessions(rows)
      setConnected(true)
      setId(old => {
        const hash = location.hash.slice(1)
        const preferred = [...rows, ...examples].find(row => row.debate_id === hash)
        return old || preferred?.debate_id || rows[0]?.debate_id || examples[0].debate_id
      })
    }).catch(() => {
      if (c.signal.aborted) return
      setConnected(false)
      setId(old => old || examples[0].debate_id)
    })
    return () => c.abort()
  }, [revision, catalog])

  useEffect(() => {
    const c = new AbortController()
    fetch('/api/workspace', { signal: c.signal }).then(r => {
      if (!r.ok) throw new Error()
      return r.json()
    }).then(data => { if (!c.signal.aborted) setOptions(data) })
      .catch(() => { if (!c.signal.aborted) setOptions(undefined) })
    return () => c.abort()
  }, [revision])

  useEffect(() => {
    if (sessions.some(row => row.active && row.debate_id !== id)) {
      const timer = window.setTimeout(updateCatalog, 5000)
      return () => window.clearTimeout(timer)
    }
  }, [sessions, id, updateCatalog])

  function select(key: string) {
    setSelection(undefined)
    setClaim(undefined)
    setId(key)
    history.replaceState(null, '', '#' + key)
    setTab('discussion')
    if (!tablet) setLibrary(false)
  }

  function started(key: string) {
    setDialog(undefined)
    setQuery('')
    select(key)
    refresh()
  }

  function refresh() {
    setConnected(null)
    setRevision(v => v + 1)
  }

  function go(r: Round, agent?: string) {
    setClaim(undefined)
    setTab('discussion')
    if (!desktop) setInspector(false)
    requestAnimationFrame(() => {
      const target = document.getElementById('round-' + r.round_id + (agent ? '-' + agent : ''))
      target?.scrollIntoView()
      if (agent) target?.focus({preventScroll: true})
    })
  }

  function showSource(location: ClaimLocation) {
    setClaim(location)
    setTab('arguments')
    if (!desktop) setInspector(false)
    requestAnimationFrame(() => document.querySelector('.argument-view .claim')?.scrollIntoView({block: 'center'}))
  }

  const search = query.toLowerCase().trim()
  const matches = (row: Session) => (row.name + ' ' + row.question).toLowerCase().includes(search)
  const saved = sessions.filter(matches)
  const samples = examples.filter(matches)

  function sessionList(items: Session[], sample: boolean) {
    return items.map(row =>
      <button key={row.debate_id} title={row.question} aria-current={id === row.debate_id}
        onClick={() => select(row.debate_id)}>
        {sample ? <BookOpen size={16}/> : <MessagesSquare size={16}/>}<span>{row.name}</span>{row.active && <i className="running" aria-label="Running"/>}
      </button>)
  }

  return <div className="workspace">
    {dialog && options && <LaunchDialog options={options} sessions={sessions}
      resume={dialog === 'new' ? undefined : dialog} close={() => setDialog(undefined)} started={started}/>}
    {overlay && <button tabIndex={-1} aria-label="Dismiss panel" className="shade" onClick={() => {
      if (!tablet) setLibrary(false)
      if (!desktop) setInspector(false)
    }}/>}
    {library && <nav inert={inspecting && !desktop} aria-label="Session library">
      <div className="brand"><img src={column} alt=""/>Symposion
        {!tablet && <button aria-label="Close library" onClick={() => setLibrary(false)}><X size={20}/></button>}
      </div>
      <button className="new" disabled={!options} onClick={() => setDialog('new')}><Plus size={18}/>New debate</button>
      {!options && connected && <p>Restart the updated server to enable sessions.</p>}
      <label><Search size={16}/><input aria-label="Search sessions" placeholder="Search sessions" type="search"
        value={query} onChange={e => setQuery(e.target.value)}/></label>
      <div className="lists">
        <h4>Saved sessions</h4>
        {sessionList(saved, false)}
        {!sessions.length && <p>{connected === null ? 'Loading…' : connected ? 'No saved sessions yet.' : 'Library unavailable.'}</p>}
        <h4>Examples</h4>
        {sessionList(samples, true)}
        {!saved.length && !samples.length && <p>No matches.</p>}
      </div>
      <div className="connection"><Database size={16}/>Local workspace<i className={connected ? 'ok' : ''}/>
        {connected === null ? 'Checking' : connected ? 'Online' : 'Offline'}</div>
    </nav>}
    <main inert={overlay}>
      <div className="bar">
        <button aria-label="Toggle library" aria-expanded={library} onClick={() => setLibrary(!library)}><PanelLeft size={18}/></button>
        <span className="crumb"><LibraryBig size={16}/>Workspace<ChevronRight size={14}/></span>
        <strong>{debate?.name || 'Sessions'}</strong>
        {debate && <span className={'status ' + status(debate)}><i/>{example ? 'Example' : status(debate)}</span>}
        <button aria-label="Refresh sessions" title="Refresh sessions" onClick={refresh}><RefreshCw size={16}/></button>
        {!inspector && <button aria-label="Open inspector" disabled={!debate} onClick={() => setInspector(true)}><PanelRight size={18}/></button>}
      </div>
      <div className="scroll" key={id}>
        <div className="paper">
          {(error || connected === false) && <div role="alert">
            {error ? 'Could not refresh this session.' : 'Session server unavailable. Examples are still accessible.'}
            <button onClick={refresh}>Retry</button>
          </div>}
          {debate ? <Discussion debate={debate} sample={!!example} go={go}
            inspect={example ? undefined : (agent, round) => {
              setSelection({agent, round})
              setInspector(true)
            }}
            activity={!example && options && <Activity debate={debate} events={events}
              reconnecting={reconnecting} resume={() => setDialog(debate)}/>}
            events={events} tab={tab} setTab={next => { if (next !== tab) setClaim(undefined); setTab(next) }}
            claim={claim} setClaim={setClaim} diagnostics={!!options?.allow_diagnostics}/>
            : !error && <p role="status">Loading workspace…</p>}
        </div>
      </div>
    </main>
    {inspector && debate && <aside aria-label="Inspector">
      <Inspector debate={debate} close={() => setInspector(false)} go={go} showSource={showSource}
        selection={selection} select={setSelection} events={events} enabled={!!options?.allow_diagnostics}/>
    </aside>}
  </div>
}

createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>)
