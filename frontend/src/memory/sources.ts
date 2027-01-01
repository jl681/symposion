import type { ClaimLocation, Round, RoutedMessage } from '../shared/model'

function findClaim(rounds: Round[], messageId: string, ref: string) {
  for (const round of rounds) {
    const message = round.messages.find(m => m.id === messageId)
    if (!message) continue
    const agent = message.sender_id
    const graph = round.answers.find(a => a.agent_id === agent)?.argument
    const claim = graph && [...graph.nodes, ...graph.inferences].find(n => n.id === ref)
    if (claim) return {location: {round: round.round_id, agent, ref}, message, claim}
  }
}

export function locateClaim(rounds: Round[], messageId: string, ref: string) {
  return findClaim(rounds, messageId, ref)?.location
}

export function responseTargets(rounds: Round[], round: Round, speaker: string) {
  const reply = round.messages.find(m => m.sender_id === speaker)
  const target = reply?.target_message_id
  if (!target || !reply.target_refs?.length) return []
  return reply.target_refs.map(ref => {
    const source = findClaim(rounds, target, ref)
    if (!source || source.location.round >= round.round_id || source.location.agent === speaker ||
        !source.message.recipient_ids.includes(speaker)) return undefined
    const {claim, location} = source
    if ('warrant' in claim) return {location, role: 'inference', text: claim.warrant}
    if (claim.role === 'question' && claim.addressed_to !== 'all' && claim.addressed_to !== speaker) return undefined
    return {location, role: claim.role, text: claim.text}
  })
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
  thread?: QuestionThread
  parent?: ClaimLocation
}

interface ArgumentRef {message_id: string; ref_id: string}

export interface Disagreement {
  focus: ArgumentRef
  objection_ids: string[]
  persistent: boolean
}

export interface QuestionThread {
  ref: ArgumentRef
  sender_id: string
  round_id: number
  addressed_to: string
  text: string
  status: 'unanswered' | 'responded' | 'answered'
  resolution: 'open' | 'disputed' | 'resolved'
  clarifies: ArgumentRef | null
  reviews: {
    message_id: string
    round_id: number
    answer_id: string
    focus_ref: string
    act: 'accept_answer' | 'object' | 'agree'
  }[]
  responses: {
    message_id: string
    sender_id: string
    round_id: number
    act: 'answer_question' | 'clarify' | 'defer' | null
  }[]
}

function visible(message: RoutedMessage, reader: string) {
  return message.sender_id === reader || message.recipient_ids.includes(reader)
}

// The server computes status. Check that each jump opens the cited publication in this snapshot.
function verifyReplies(rounds: Round[], through: number, reader: string, thread: QuestionThread) {
  const {message_id, ref_id} = thread.ref
  for (const reply of thread.responses) {
    const round = rounds.find(r => r.round_id === reply.round_id)
    const message = round?.messages.find(m => m.id === reply.message_id)
    if (!round || !message || reply.round_id <= thread.round_id || reply.round_id > through ||
        message.sender_id !== reply.sender_id || !visible(message, reader) ||
        message.target_message_id !== message_id || message.target_refs?.length !== 1 ||
        message.target_refs[0] !== ref_id || (message.act ?? null) !== reply.act ||
        !round.answers.find(a => a.agent_id === reply.sender_id)?.argument) {
      throw new Error('Question response differs from the public argument')
    }
  }
  for (const review of thread.reviews ?? []) {
    const answer = thread.responses.find(r => r.message_id === review.answer_id && r.act === 'answer_question')
    const round = rounds.find(r => r.round_id === review.round_id)
    const message = round?.messages.find(m => m.id === review.message_id)
    if (!answer || !message || review.round_id <= answer.round_id || review.round_id > through ||
        message.sender_id !== thread.sender_id || !visible(message, reader) || message.act !== review.act ||
        message.target_message_id !== answer.message_id || message.target_refs?.length !== 1 ||
        message.target_refs[0] !== review.focus_ref || !round?.answers.find(a => a.agent_id === thread.sender_id)?.argument) {
      throw new Error('Answer review differs from the public argument')
    }
  }
  if (thread.resolution === 'resolved' && !thread.reviews?.some(r => r.act === 'accept_answer')) {
    throw new Error('Missing acceptance evidence')
  }
}

function objectionLinks(rounds: Round[], through: number, reader: string, dispute: Disagreement) {
  const {message_id, ref_id} = dispute.focus
  const source = findClaim(rounds, message_id, ref_id)
  if (!source || !visible(source.message, reader) || source.location.round >= through || !dispute.objection_ids.length) {
    throw new Error('Missing objection source')
  }
  const seen = new Set<string>()
  const links = dispute.objection_ids.map(id => {
    const round = rounds.find(r => r.messages.some(m => m.id === id))
    const message = round?.messages.find(m => m.id === id)
    if (!message || !round || round.round_id > through || message.act !== 'object' || !visible(message, reader) ||
        !message.target_message_id || seen.has(id) || !round.answers.find(a => a.agent_id === message.sender_id)?.argument ||
        (message.target_message_id === message_id ? message.target_refs?.[0] !== ref_id : !seen.has(message.target_message_id)) ||
        !responseTargets(rounds, round, message.sender_id)[0]) {
      throw new Error('Invalid objection link')
    }
    seen.add(id)
    return {agent: message.sender_id, round: round.round_id}
  })
  const text = 'warrant' in source.claim ? source.claim.warrant : source.claim.text
  return {source: source.location, text, links, persistent: dispute.persistent}
}

export function sharedEntries(rounds: Round[], agents: string[], through: number, records: SharedRecord[],
                              reader: string, questions: QuestionThread[], disputes: Disagreement[] = []) {
  const agreements: SharedEntry[] = []
  const issues = new Map<string, SharedEntry>()
  const threads = new Map(questions.map(q => [q.ref.message_id + '/' + q.ref.ref_id, q]))
  if (threads.size !== questions.length) throw new Error('Duplicate question')
  for (const record of records) {
    const {round_id: round, text, sources} = record
    const publication = rounds.find(r => r.round_id === round)
    if (!publication || round > through) throw new Error('Unexpected memory round')
    const resolved = sources.map(({message_id, ref_id}) => {
      const message = publication.messages.find(m => m.id === message_id)
      const node = publication.answers.find(a => a.agent_id === message?.sender_id)?.argument?.nodes.find(n => n.id === ref_id)
      if (!message || !node || node.text !== text || (node.role === 'question') !== (record.kind === 'issue')) {
        throw new Error('Shared memory source differs from the public argument')
      }
      return {message, node}
    })
    const links = resolved.map(({message, node}) => ({round, agent: message.sender_id, ref: node.id}))
    if (record.kind === 'agreement') {
      if (links.length !== agents.length || !agents.every(id => links.some(link => link.agent === id))) {
        throw new Error('Missing agreement source')
      }
      agreements.push({round, text, links})
    } else if (record.kind === 'issue' && links.length === 1) {
      const {message, node} = resolved[0]
      if (node.addressed_to) {
        const key = message.id + '/' + node.id
        const thread = threads.get(key)
        if (!thread || thread.round_id !== round || thread.sender_id !== message.sender_id ||
            thread.text !== text || thread.addressed_to !== node.addressed_to || !visible(message, reader)) {
          throw new Error('Question differs from the public argument')
        }
        verifyReplies(rounds, through, reader, thread)
        threads.delete(key)
        const item: SharedEntry = {round, text, links, thread}
        if (thread.clarifies) {
          const parent = questions.find(q => q.ref.message_id === thread.clarifies?.message_id &&
            q.ref.ref_id === thread.clarifies.ref_id)
          if (!parent || parent.sender_id !== thread.addressed_to ||
              !parent.responses.some(r => r.message_id === message.id && r.act === 'clarify')) {
            throw new Error('Invalid clarification link')
          }
          item.parent = {agent: parent.sender_id, round: parent.round_id, ref: parent.ref.ref_id}
        }
        issues.set('question/' + key, item)
        continue
      }
      // Only legacy questions without an address can share an entry by wording.
      const key = round + '/' + text
      const existing = issues.get(key)
      if (existing) existing.links.push(...links)
      else issues.set(key, {round, text, links})
    } else throw new Error('Invalid shared memory')
  }
  if (threads.size) throw new Error('Question missing from shared memory')
  const newest = (a: SharedEntry, b: SharedEntry) => b.round - a.round
  const disagreements = disputes.map(d => objectionLinks(rounds, through, reader, d))
  return {agreements: agreements.sort(newest), issues: [...issues.values()].sort(newest), disagreements}
}
