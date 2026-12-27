import { useEffect, useState } from 'react'
import { request, type Debate } from './model'

export interface Progress {
  event: string
  round_id?: number
  agent_id?: string
  tool?: string
  step?: number
  stage?: string
  reason?: string
  code?: string
  active?: boolean
  debate_id?: string
  run_id?: string
  sequence?: number
  elapsed_ms?: number
  llm_calls?: number
  input_tokens?: number
  output_tokens?: number
}

interface View {
  snapshot?: Debate
  events: Progress[]
  error: boolean
  reconnecting: boolean
}

const empty: View = { events: [], error: false, reconnecting: false }

// One subscription per selected debate. A later snapshot supersedes any pending read.
export function useDebate(id: string, revision: number, onFinish: () => void): View {
  const [state, setState] = useState({ id, view: empty })

  useEffect(() => {
    if (!id) return
    const path = '/' + encodeURIComponent(id)
    let disposed = false
    let read: AbortController | undefined
    let source: EventSource | undefined
    let retry: number | undefined
    let lastRun = ''
    let sequence = 0

    function update(change: Partial<View>) {
      if (!disposed) setState(old => ({ id, view: { ...(old.id === id ? old.view : empty), ...change } }))
    }

    async function sync(final = false) {
      read?.abort()
      const controller = read = new AbortController()
      try {
        const snapshot = await request<Debate>(path, controller.signal)
        if (disposed || controller.signal.aborted) return
        update({ snapshot, error: false })
        // The terminal event can precede the worker's final cleanup.
        if (final && snapshot.active) retry = window.setTimeout(async () => {
          const latest = await sync()
          if (latest?.active) watch()
          else if (latest) onFinish()
        }, 500)
        else if (final) onFinish()
        return snapshot
      } catch {
        if (!controller.signal.aborted) update({ error: true })
      }
    }

    function watch() {
      if (disposed) return
      const stream = source = new EventSource('/api/debates' + path + '/events')
      stream.onopen = () => update({ reconnecting: false })
      stream.onerror = () => {
        if (stream.readyState === EventSource.CLOSED) {
          update({ reconnecting: false })
          void sync(true)
        } else update({ reconnecting: true }) // EventSource supplies Last-Event-ID on retry.
      }
      stream.onmessage = ({ data }) => {
        if (disposed || stream !== source) return
        const event: Progress = JSON.parse(data)
        if (event.event === 'stream.reset') {
          update({ events: [] })
          if (event.active) void sync()
          else {
            stream.close()
            void sync().then(snapshot => {
              if (snapshot?.active) retry = window.setTimeout(watch, 500)
            })
          }
          return
        }
        if (event.debate_id && event.debate_id !== id) return
        if (event.run_id && event.run_id !== lastRun) {
          lastRun = event.run_id
          sequence = 0
          update({ events: [] })
        }
        if (event.sequence !== undefined) {
          if (event.sequence <= sequence) return
          sequence = event.sequence
        }
        setState(old => ({ id, view: { ...old.view, events: [event, ...old.view.events].slice(0, 512) } }))
        if (event.event === 'round.committed') void sync()
        if (['debate.completed', 'debate.failed', 'stream.failed'].includes(event.event)) {
          stream.close()
          void sync(true)
        }
      }
    }

    setState({ id, view: empty })
    void sync()
    // Even a quick scripted run may have completed by the first GET.
    watch()
    return () => {
      disposed = true
      read?.abort()
      source?.close()
      window.clearTimeout(retry)
    }
  }, [id, revision, onFinish])

  return id && state.id === id ? state.view : empty
}
