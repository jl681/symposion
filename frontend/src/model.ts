export type MemoryMode = 'full' | 'window' | 'recall'

export interface Session {
  debate_id: string
  name: string
  question: string
  status: 'running' | 'paused' | 'completed'
  topology: 'independent' | 'decentralized' | 'hybrid' | 'centralized'
  agents: string[]
  active: boolean
  live: boolean
  memory?: MemoryMode | null
  provider?: string
  model?: string
  created_at: string
}

export interface Answer {
  agent_id: string
  interpretation: string
  application: string
  clarification: string
  citations: string[]
  argument?: {
    nodes: {id: string; role: string; basis: string; text: string; citations: string[]}[]
    inferences: {id: string; premises: string[]; conclusion: string; warrant: string}[]
  }
}

export interface RoutedMessage {
  id: string
  sender_id: string
  recipient_ids: string[]
  kind?: string
  target_message_id?: string | null
  target_refs?: string[]
  act?: string | null
  payload?: {
    source_message: string
    source_node: string
    excerpt: string
    challenge: string
  }
}

export interface StageMetrics {
  actor: string
  failed: boolean
  llm_ms: number | null
  turn_ms: number | null
  llm_calls: number | null
  request_errors: number | null
  input_tokens: number | null
  output_tokens: number | null
  cache_hits: number | null
  cache_misses: number | null
  correction_count: number | null
  rejection_count: number | null
}

export interface Round {
  metrics?: StageMetrics[]
  round_id: number
  stage: string
  answers: Answer[]
  messages: RoutedMessage[]
}

export interface Debate extends Session {
  tracks_beliefs?: boolean
  rounds: Round[]
}

export function title(id: string) {
  return id.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase())
}

export function sourceLabel(id: string) {
  const match = id.match(/^\w+?_(epicench|princdoc)_s(\d+)(?:_excerpt)?$/)
  if (!match) return id
  return (match[1] === 'epicench' ? 'Enchiridion' : 'Principal Doctrines') + ' §' + match[2]
}

export function status(session: Session) {
  if (session.active) return 'Running'
  return session.status === 'completed' ? 'Completed' : 'Paused'
}

export async function request<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch('/api/debates' + path, { signal })
  if (!response.ok) throw new Error('Cannot load session data')
  return response.json()
}

export interface Workspace {
  allow_live: boolean
  allow_diagnostics: boolean
  question: string
  agents: string[]
  providers: string[]
}

export async function launch(body: object, resume?: string): Promise<{ debate_id: string }> {
  const url = '/api/debates' + (resume ? '/' + encodeURIComponent(resume) + '/resume' : '')
  const response = await fetch(url, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}))
    const message = Array.isArray(detail) ? detail[0]?.msg : detail
    throw new Error(typeof message === 'string' ? message : 'Could not start the debate. Refresh sessions to check its status.')
  }
  return response.json()
}
