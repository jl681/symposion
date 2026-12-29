import { useCallback, useEffect, useState } from 'react'
import { request } from '../shared/api'
import type { Session, Workspace } from '../shared/model'
import { newestFirst, resolveSessionId } from './sessions'

export function useSessions() {
  const [sessions, setSessions] = useState<Session[]>([])
  const [connected, setConnected] = useState<boolean | null>(null)
  const [revision, setRevision] = useState(0)
  const [id, setId] = useState('')
  const [options, setOptions] = useState<Workspace>()
  const [catalog, setCatalog] = useState(0)
  const updateCatalog = useCallback(() => setCatalog(v => v + 1), [])

  useEffect(() => {
    const c = new AbortController()
    request<Session[]>('', c.signal).then(rows => {
      if (c.signal.aborted) return
      rows.sort(newestFirst)
      setSessions(rows)
      setConnected(true)
      setId(old => resolveSessionId(rows, old, location.hash))
    }).catch(() => {
      if (c.signal.aborted) return
      setConnected(false)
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

  function selectSession(key: string) {
    setId(key)
    history.replaceState(null, '', '#' + key)
  }

  function refresh() {
    setConnected(null)
    setRevision(v => v + 1)
  }

  return { id, selectSession, sessions, connected, options, revision, refresh, updateCatalog }
}
