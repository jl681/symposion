import type { Session } from '../shared/model'

export function newestFirst(a: Session, b: Session) {
  return b.created_at.localeCompare(a.created_at)
}

// Background refreshes should keep the current debate even if a newer one arrives.
export function resolveSessionId(rows: Session[], current: string, hash: string) {
  const linked = hash.slice(1)
  return rows.find(row => row.debate_id === current)?.debate_id
    ?? rows.find(row => row.debate_id === linked)?.debate_id
    ?? rows[0]?.debate_id ?? ''
}
