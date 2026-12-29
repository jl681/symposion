import assert from 'node:assert/strict'
import test from 'node:test'
import { duration, issue, sum, timeline } from '../src/metrics/usage.ts'

test('usage counts only stage totals and preserves unknown counters independently', () => {
  const rows = [
    {llm_calls: 3, input_tokens: 21, output_tokens: 0, peer_understanding: {llm_calls: 1}},
    {llm_calls: 1, input_tokens: null, output_tokens: 5},
  ]
  assert.equal(sum(rows, 'llm_calls'), 4)
  assert.equal(sum(rows, 'input_tokens'), null)
  assert.equal(sum(rows, 'output_tokens'), 5)
  assert.equal(sum([], 'llm_calls'), null)
  assert.equal(duration(null), '—')
  assert.equal(duration(0), '0 ms')
})

test('timeline pairs nested spans without mutating the newest-first buffer', () => {
  const events = ['debate.resumed','round.started','tool.started','tool.failed','round.failed','debate.failed']
    .map((event, elapsed_ms) => ({ event, elapsed_ms, run_id: 'b' })).reverse()
  assert.deepEqual(timeline(events).map(r => r.span), [undefined, undefined, undefined, 1, 3, 5])
  assert.equal(events[0].event, 'debate.failed')
  assert.equal(timeline(events.slice(0, 3))[0].span, undefined)
  assert.equal(timeline([events[0], { ...events.at(-1), run_id: 'a' }])[1].span, undefined)
})

test('issues include retries, rejected decisions and failures', () => {
  const names = ['answer.retry', 'decision.rejected', 'assessment.failed', 'agent.completed']
  assert.deepEqual(names.map(event => issue({event})), [true,true,true,false])
})
