import assert from 'node:assert/strict'
import test from 'node:test'
import { newestFirst, resolveSessionId } from '../src/app/sessions.ts'
import { suggestSessionName } from '../src/shared/labels.ts'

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

test('the question becomes a single-line name without changing the question', () => {
  assert.equal(suggestSessionName('  Is\n virtue\t enough?  ', []), 'Is virtue enough?')
  assert.equal(suggestSessionName('  \n ', []), '')
})

test('a repeated question gets the first available suffix across saved debates', () => {
  const used = ['Why?', 'Why? (2)', 'Why? (4)'].map(name => ({name}))
  assert.equal(suggestSessionName(' Why? ', used), 'Why? (3)')
  assert.equal(suggestSessionName('why?', used), 'why?')
})

test('long questions with a shared prefix leave room for a suffix and preserve Unicode code points', () => {
  const prefix = '哲'.repeat(78) + '💭'
  const name = suggestSessionName(prefix + 'a'.repeat(800), [])
  assert.equal(name, prefix + '…')
  assert.equal(suggestSessionName(prefix + 'bb', [{name}]), name + ' (2)')
})
