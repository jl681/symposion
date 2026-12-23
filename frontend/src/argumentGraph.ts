import type { Answer, Round } from './model'

export type Argument = NonNullable<Answer['argument']>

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
