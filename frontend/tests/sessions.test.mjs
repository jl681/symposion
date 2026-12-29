import assert from 'node:assert/strict'
import test from 'node:test'
import { newestFirst, resolveSessionId } from '../src/app/sessions.ts'

const rows = [
  { debate_id: 'archived', created_at: '2026-12-01', live: false },
  { debate_id: 'recent', created_at: '2026-12-03', live: true },
  { debate_id: 'selected', created_at: '2026-12-02', live: true },
].sort(newestFirst)

test('refresh preserves the selected session over a link or a newer debate', () => {
  assert.equal(resolveSessionId(rows, 'selected', '#archived'), 'selected')
})

test('a valid link opens an archived session on initial load or after selection disappears', () => {
  assert.equal(resolveSessionId(rows, '', '#archived'), 'archived')
  assert.equal(resolveSessionId(rows, 'removed', '#archived'), 'archived')
})

test('missing sessions fall back to the newest debate or the empty library', () => {
  assert.deepEqual(rows.map(row => row.debate_id), ['recent', 'selected', 'archived'])
  assert.equal(resolveSessionId(rows, 'removed', '#unknown'), 'recent')
  assert.equal(resolveSessionId([], 'removed', '#archived'), '')
})
