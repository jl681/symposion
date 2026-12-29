import type { MemoryMode, Session } from '../shared/model'

export const memoryModes = ['full', 'window', 'recall'] as const
export const memoryLabels = {full: 'Full history', window: 'Window', recall: 'Recall'}
export const initialLimits = {window_size: '1', memory_top_k: '3', max_memory_chars: '2048'}

function positive(value: string) {
  const n = Number(value)
  if (!Number.isSafeInteger(n) || n < 1) throw new Error('Memory limits must be positive whole numbers.')
  return n
}

export function memoryOptions(memory: MemoryMode, limits: typeof initialLimits) {
  if (memory === 'full') return {memory}
  const window_size = positive(limits.window_size)
  if (memory === 'window') return {memory, window_size}
  return {memory, window_size, memory_top_k: positive(limits.memory_top_k),
    max_memory_chars: positive(limits.max_memory_chars)}
}

export function memoryHint(mode: MemoryMode, topology: Session['topology'], dynamic: boolean, window: string) {
  if (topology === 'independent') return 'This debate has only one round. There is no earlier history to use.'
  if (mode === 'full') return 'Speakers see all their previous turns and the messages sent to them.'
  const size = Number(window)
  if (!Number.isSafeInteger(size) || size < 1) return 'Enter a positive number of recent rounds.'
  if (topology !== 'decentralized') {
    return 'Only one round precedes the reply. Try Decentralized with one recent round to reach older history.'
  }
  // Browser launches use the default round limits, including the opening.
  if (size + 2 > (dynamic ? 5 : 3)) return 'This window covers all prior rounds. Reduce it to limit history.'
  const start = 'From round ' + (size + 2)
  return mode === 'recall'
    ? start + ', speakers can also use relevant older records within the character limit.'
    : start + ', speakers see only recent turns and messages.'
}
