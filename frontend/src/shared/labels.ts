import type { Progress, Session } from './model'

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
