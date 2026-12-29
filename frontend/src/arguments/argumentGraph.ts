import type { Answer } from '../shared/model'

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
