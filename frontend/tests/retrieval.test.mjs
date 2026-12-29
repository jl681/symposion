import assert from 'node:assert/strict'
import test from 'node:test'
import { traceSummary } from '../src/memory/retrieval.ts'

const trace = { status: 'recorded', round_id: 3, memory: 'recall', window_size: 1, candidates: [] }

test('missing, skipped and empty retrieval have different explanations', () => {
  assert.match(traceSummary({status: 'missing'}).note, /unknown/)
  assert.match(traceSummary({...trace, round_id: 1}).note, /Opening/)
  assert.match(traceSummary({...trace, memory: 'full', window_size: null}).note, /R1–2/)
  assert.match(traceSummary({...trace, memory: 'window'}).note, /R2 in the window.*skips/)
  assert.match(traceSummary({...trace, window_size: 2, recall_ran: false}).note, /R1–2.*fit/)
  assert.deepEqual(traceSummary({...trace, recall_ran: true}).included, [])
})

test('preserve recorded ranks and count only included history against top k', () => {
  const candidates = [
    {kind: 'belief', outcome: 'included'},
    {kind: 'issue', rank: 1, outcome: 'window'},
    {kind: 'agreement', rank: 2, outcome: 'budget'},
    {kind: 'peer_reading', rank: 3, outcome: 'included', recorded_round: 3},
    {kind: 'issue', outcome: 'no_match'},
  ]
  const summary = traceSummary({...trace, round_id: 5, window_size: 2, recall_ran: true, candidates})
  assert.match(summary.note, /R3–4 in the window.*R1–2 eligible/)
  assert.deepEqual(summary.included, [candidates[0], candidates[3]])
  assert.deepEqual(summary.excluded, [candidates[1], candidates[2], candidates[4]])
  assert.equal(summary.history, 1)
})
