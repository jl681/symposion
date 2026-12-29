import { useEffect, useState } from 'react'
import { ChevronRight, Database, LibraryBig, MessagesSquare, PanelLeft, PanelRight, Plus, RefreshCw, Search, X } from 'lucide-react'
import type { Selection } from '../inspector/AgentInspector'
import type { ClaimLocation, Session, Round } from '../shared/model'
import { Discussion } from '../debate/Discussion'
import { Inspector } from '../inspector/Inspector'
import { useSessions } from './useSessions'
import { status } from '../shared/labels'
import column from './column.svg'
import { LaunchDialog } from '../debate/LaunchDialog'
import { Activity } from '../debate/Activity'
import { useDebate } from '../debate/useDebate'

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

export function App() {
  const desktop = useWide(1100)
  const tablet = useWide(800)
  const [library, setLibrary] = useState(tablet)
  const [inspector, setInspector] = useState(desktop)
  const [selection, setSelection] = useState<Selection>()
  const [claim, setClaim] = useState<ClaimLocation>()
  const [query, setQuery] = useState('')
  const [dialog, setDialog] = useState<'new' | Session>()
  const { id, selectSession, sessions, connected, options, revision, refresh, updateCatalog } = useSessions()
  const [tab, setTab] = useState<'discussion' | 'sources' | 'arguments' | 'metrics'>('discussion')
  const { snapshot: debate, events, reconnecting, error } = useDebate(id, revision, updateCatalog)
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

  function select(key: string) {
    setSelection(undefined)
    setClaim(undefined)
    selectSession(key)
    setTab('discussion')
    if (!tablet) setLibrary(false)
  }

  function started(key: string) {
    setDialog(undefined)
    setQuery('')
    select(key)
    refresh()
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

  function sessionList(items: Session[]) {
    return items.map(row =>
      <button key={row.debate_id} title={row.question} aria-current={id === row.debate_id}
        onClick={() => select(row.debate_id)}>
        <MessagesSquare size={16}/><span>{row.name}</span>{row.active && <i className="running" aria-label="Running"/>}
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
        {sessionList(saved)}
        {!sessions.length && <p>{connected === null ? 'Loading…' : connected ? 'No saved sessions yet.' : 'Library unavailable.'}</p>}
        {!!sessions.length && !saved.length && <p>No matches.</p>}
      </div>
      <div className="connection"><Database size={16}/>Local workspace<i className={connected ? 'ok' : ''}/>
        {connected === null ? 'Checking' : connected ? 'Online' : 'Offline'}</div>
    </nav>}
    <main inert={overlay}>
      <div className="bar">
        <button aria-label="Toggle library" aria-expanded={library} onClick={() => setLibrary(!library)}><PanelLeft size={18}/></button>
        <span className="crumb"><LibraryBig size={16}/>Workspace<ChevronRight size={14}/></span>
        <strong>{debate?.name || 'Sessions'}</strong>
        {debate && <span className={'status ' + status(debate)}><i/>{status(debate)}</span>}
        <button aria-label="Refresh sessions" title="Refresh sessions" onClick={refresh}><RefreshCw size={16}/></button>
        {!inspector && <button aria-label="Open inspector" disabled={!debate} onClick={() => setInspector(true)}><PanelRight size={18}/></button>}
      </div>
      <div className="scroll" key={id}>
        <div className="paper">
          {(error || connected === false) && <div role="alert">
            {error ? 'Could not refresh this session.' : 'The session server is unavailable.'}
            <button onClick={refresh}>Retry</button>
          </div>}
          {debate ? <Discussion debate={debate} go={go}
            inspect={(agent, round) => {
              setSelection({agent, round})
              setInspector(true)
            }}
            activity={options && <Activity debate={debate} events={events}
              reconnecting={reconnecting} resume={() => setDialog(debate)}/>}
            events={events} tab={tab} setTab={next => { if (next !== tab) setClaim(undefined); setTab(next) }}
            claim={claim} setClaim={setClaim} diagnostics={!!options?.allow_diagnostics}/>
            : !error && connected !== false && (connected && !id
              ? <section className="empty-library">
                  <div className="kicker"><span/>Saved sessions</div>
                  <h1>No debates yet</h1>
                  {options?.allow_live ? <>
                    <p>Choose a question and two speakers. Each round is saved here for review.</p>
                    <button className="primary" onClick={() => setDialog('new')}><Plus size={16}/>New debate</button>
                  </> : options && <p>This workspace is read-only. Start the server with <code>symposion serve --allow-live</code> to run a debate.</p>}
                </section>
              : <p role="status">Loading workspace…</p>)}
        </div>
      </div>
    </main>
    {inspector && debate && <aside aria-label="Inspector">
      <Inspector debate={debate} close={() => setInspector(false)} go={go} showSource={showSource}
        selection={selection} select={setSelection} events={events} enabled={!!options?.allow_diagnostics}/>
    </aside>}
  </div>
}
