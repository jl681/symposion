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

export interface BeliefEvent {
  id: string
  role: string
  round_id: number
  version: number
  operation: 'opening' | 'retain' | 'clarify' | 'narrow' | 'replace' | 'retract'
  claim: string
  active: boolean
  withdrawal?: string
  source_message: string
  source_ref: string
  trigger_message?: string
  trigger_ref?: string
}

type BeliefStep = BeliefEvent & { source: ClaimLocation; trigger?: ClaimLocation }

// Group by the opening ID. Later versions may be published under a different local node.
export function beliefTimelines(rounds: Round[], agent: string, through: number, events: BeliefEvent[]) {
  const groups = new Map<string, BeliefStep[]>()
  for (const event of events) {
    const source = locateMemorySource(rounds, {...event, subject_id: agent}, through)
    if (!source) throw new Error('Invalid belief source')
    let trigger
    if (event.operation !== 'opening') {
      const response = rounds.find(r => r.round_id === event.round_id)?.messages.find(m => m.sender_id === agent)
      trigger = locateClaim(rounds, event.trigger_message ?? '', event.trigger_ref ?? '')
      if (!trigger || trigger.agent === agent || trigger.round >= event.round_id ||
          response?.target_message_id !== event.trigger_message || !response?.target_refs?.includes(trigger.ref)) {
        throw new Error('Invalid peer trigger')
      }
    }
    const steps = groups.get(event.id) ?? []
    steps.push({...event, source, trigger})
    groups.set(event.id, steps)
  }
  return [...groups.values()]
}

export interface SharedRecord {
  kind: 'agreement' | 'issue'
  round_id: number
  text: string
  sources: {message_id: string; ref_id: string}[]
}

export interface SharedEntry {
  round: number
  text: string
  links: ClaimLocation[]
}

// The server validates endorsements. Verify that each link opens the same public wording
// in the loaded debate. Group repeated questions only within their publication round.
export function sharedEntries(rounds: Round[], agents: string[], through: number, records: SharedRecord[]) {
  const agreements: SharedEntry[] = []
  const issues = new Map<string, SharedEntry>()
  for (const record of records) {
    const {round_id: round, text, sources} = record
    const publication = rounds.find(r => r.round_id === round)
    if (!publication || round > through) throw new Error('Unexpected memory round')
    const links = sources.map(({message_id, ref_id}) => {
      const agent = publication.messages.find(m => m.id === message_id)?.sender_id
      const node = publication.answers.find(a => a.agent_id === agent)?.argument?.nodes.find(n => n.id === ref_id)
      if (!agent || !node || node.text !== text || (node.role === 'question') !== (record.kind === 'issue')) {
        throw new Error('Shared memory source differs from the public argument')
      }
      return {round, agent, ref: ref_id}
    })
    if (record.kind === 'agreement') {
      if (links.length !== agents.length || !agents.every(id => links.some(link => link.agent === id))) {
        throw new Error('Missing agreement source')
      }
      agreements.push({round, text, links})
    } else if (record.kind === 'issue' && links.length === 1) {
      const key = round + '/' + text
      const existing = issues.get(key)
      if (existing) existing.links.push(...links)
      else issues.set(key, {round, text, links})
    } else throw new Error('Invalid shared memory')
  }
  const newest = (a: SharedEntry, b: SharedEntry) => b.round - a.round
  return {agreements: agreements.sort(newest), issues: [...issues.values()].sort(newest)}
}
