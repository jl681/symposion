import type { MemoryMode } from '../shared/model'

export interface Candidate {
  kind: 'belief' | 'peer_reading' | 'issue' | 'agreement'
  recorded_round: number
  sources: { message_id: string; ref_id: string }[]
  text: string
  outcome: 'included' | 'window' | 'revision' | 'budget' | 'top_k' | 'duplicate' | 'no_match'
  chars: number
  rank: number | null
  match: 'focus' | 'message' | 'topic' | null
  focus_overlap: number
  question_overlap: number
}

export type RetrievalReport = { agent_id: string; round_id: number } & (
  | { status: 'missing' }
  | { status: 'recorded'; scripted: boolean; memory: MemoryMode; window_size: number | null
      memory_top_k: number | null; max_memory_chars: number | null; memory_chars: number
      recall_ran: boolean; candidates: Candidate[] }
)

function rounds(first: number, last: number) {
  return first === last ? 'R' + first : 'R' + first + '–' + last
}

// Show the saved decisions in packing order. Never re-rank a turn in the browser.
export function traceSummary(trace: RetrievalReport) {
  if (trace.status === 'missing') return {note: 'No trace was saved for this answer. Its selection is unknown.'}
  const last = trace.round_id - 1
  const first = Math.max(1, trace.round_id - (trace.window_size ?? last))
  if (!last) return {note: 'Opening round. There was no earlier history to retrieve.'}
  if (trace.memory === 'full') return {note: 'The speaker had their turns and inbox from ' +
    rounds(1, last) + '. No separate retrieval ran.'}
  const window = rounds(first, last) + ' in the window'
  if (trace.memory === 'window') return {note: window + '. Window mode skips retrieval.'}
  if (!trace.recall_ran) return {note: window + '. All earlier rounds fit, so recall did not run.'}
  const included = trace.candidates.filter(item => item.outcome === 'included')
  return {
    note: window + ' · ' + rounds(1, first - 1) + ' eligible for recall',
    included,
    excluded: trace.candidates.filter(item => item.outcome !== 'included'),
    history: included.filter(item => item.kind !== 'belief').length,
  }
}
