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

export interface ArgumentNode {
  id: string
  role: string
  basis: string
  text: string
  citations: string[]
  addressed_to?: string
}

export interface Answer {
  agent_id: string
  interpretation: string
  application: string
  clarification: string
  citations: string[]
  argument?: {
    nodes: ArgumentNode[]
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

export interface Workspace {
  allow_live: boolean
  allow_diagnostics: boolean
  defaults: {
    topology: 'decentralized'
    belief_revision: boolean
    dynamic_termination: boolean
    memory: MemoryMode
  }
  question: string
  agents: string[]
  providers: string[]
}

export interface ClaimLocation { round: number; agent: string; ref?: string }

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
