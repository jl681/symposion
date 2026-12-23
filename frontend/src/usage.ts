import type { StageMetrics } from './model'
import type { Progress } from './useDebate'

type Counter = 'llm_ms' | 'llm_calls' | 'input_tokens' | 'output_tokens'

export function sum(stages: StageMetrics[], key: Counter) {
  if (!stages.length) return null
  let total = 0
  for (const stage of stages) {
    const n = stage[key]
    if (n == null) return null
    total += n
  }
  return total
}

export function duration(ms?: number | null) {
  if (ms == null) return '—'
  if (ms >= 1000) return (ms / 1000).toFixed(2) + ' s'
  if (ms > 0 && ms < 0.01) return '<0.01 ms'
  return Number(ms.toFixed(2)) + ' ms'
}

export function issue(event: Progress) {
  return event.event.endsWith('.failed') || ['answer.retry', 'decision.rejected'].includes(event.event)
}

// The stream is newest first. A truncated or resumed run may lack a matching start.
export function timeline(events: Progress[]) {
  const starts = new Map<string, number>()
  return events.slice().reverse().map(event => {
    const [group, action] = event.event.split('.')
    const key = [event.run_id, group, event.agent_id, event.step].join('/')
    let span: number | undefined
    const time = event.elapsed_ms
    if (time != null) {
      if (action === 'started' || action === 'resumed') starts.set(key, time)
      if (['completed', 'committed', 'failed'].includes(action)) {
        const start = starts.get(key)
        if (start != null) span = time - start
        starts.delete(key)
      }
    }
    return {event, span}
  })
}
