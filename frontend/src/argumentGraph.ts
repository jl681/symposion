import type { Answer, Round } from './model'

export type Argument = NonNullable<Answer['argument']>
export interface ClaimLocation { round: number; agent: string; ref?: string }

// Keep joint premises together. An inference is selectable in its own right.
export function supportRows(argument: Argument) {
  const nodes = new Map(argument.nodes.map(n => [n.id, n]))
  return argument.inferences.map(step => ({
    step,
    premises: step.premises.map(id => nodes.get(id)!),
    conclusion: nodes.get(step.conclusion)!,
  }))
}

export function locateClaim(rounds: Round[], messageId: string, ref: string) {
  for (const round of rounds) {
    const message = round.messages.find(m => m.id === messageId)
    if (!message) continue
    const agent = message.sender_id
    const graph = round.answers.find(a => a.agent_id === agent)?.argument
    if (graph && [...graph.nodes, ...graph.inferences].some(n => n.id === ref)) {
      return { round: round.round_id, agent, ref }
    }
  }
}

export interface MemorySource {
  subject_id: string
  round_id: number
  source_message: string
  source_ref: string
}

export function locateMemorySource(rounds: Round[], record: MemorySource, through: number) {
  const source = locateClaim(rounds, record.source_message, record.source_ref)
  if (source?.agent === record.subject_id && source.round <= record.round_id && record.round_id <= through) {
    return source
  }
}
