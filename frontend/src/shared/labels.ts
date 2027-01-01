import type { ArgumentNode, Progress, Session } from './model'

export function title(id: string) {
  return id.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase())
}

export function nodeLabel({role, addressed_to}: ArgumentNode) {
  if (role !== 'question' || !addressed_to) return title(role)
  if (addressed_to === 'user') return 'Question for you'
  if (addressed_to === 'all') return 'Question for all speakers'
  return 'Question for ' + title(addressed_to)
}

export function suggestSessionName(question: string, sessions: Session[]) {
  const text = Array.from(question.trim().replace(/\s+/g, ' '))
  const base = text.length > 80 ? text.slice(0, 79).join('').trimEnd() + '…' : text.join('')
  const used = new Set(sessions.map(session => session.name))
  let name = base
  for (let n = 2; used.has(name); n++) name = base + ' (' + n + ')'
  return name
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

export function description(item: Progress) {
  const parts = []
  if (item.round_id) parts.push('Round ' + item.round_id)
  if (item.agent_id) parts.push(title(item.agent_id))
  const action = item.event.replace('tool.', (item.tool ?? 'tool') + '.').replace('.', ' ')
  parts.push(title(action))
  if (item.stage) parts.push(title(item.stage))
  if (item.code) parts.push(title(item.code))
  if (item.reason) parts.push(item.reason)
  return parts.join(' · ')
}
