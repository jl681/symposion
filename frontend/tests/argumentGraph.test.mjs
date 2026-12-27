import test from 'node:test'
import assert from 'node:assert/strict'
import { locateClaim, locateMemorySource, supportRows } from '../src/argumentGraph.ts'

const graph = {
  nodes: ['t1', 'a1', 'p1', 'p2', 'q1'].map(id => ({id})),
  inferences: [
    {id: 'i1', premises: ['p1', 'a1'], conclusion: 'p2'},
    {id: 'i2', premises: ['p2'], conclusion: 't1'},
  ],
}

test('joint premises feed the same inference and intermediate claim', () => {
  const [first, second] = supportRows(graph)
  assert.deepEqual(first.premises.map(n => n.id), ['p1', 'a1'])
  assert.equal(first.conclusion, second.premises[0])
  assert.equal(second.conclusion.id, 't1')
})

test('node and inference IDs resolve inside the referenced message only', () => {
  const rounds = [1, 2].map(round_id => ({
    round_id,
    messages: [{id: 'message-' + round_id, sender_id: 'b'}],
    answers: [{agent_id: 'a', argument: graph}, {agent_id: 'b', argument: graph}],
  }))
  for (const ref of ['i1', 'p1']) {
    assert.deepEqual(locateClaim(rounds, 'message-2', ref), {round: 2, agent: 'b', ref})
  }
  assert.equal(locateClaim(rounds, 'message-2', 'p9'), undefined)
  assert.equal(locateClaim(rounds, 'missing', 'p1'), undefined)
})

test('a memory links to its subject and source round within the selected prefix', () => {
  const rounds = [1, 2, 3].map(round_id => ({
    round_id, messages: [{id: 'message-' + round_id, sender_id: 'b'}],
    answers: [{agent_id: 'b', argument: graph}],
  }))
  const record = {round_id: 2, subject_id: 'b', source_message: 'message-1', source_ref: 'i1'}
  assert.deepEqual(locateMemorySource(rounds, record, 2), {round: 1, agent: 'b', ref: 'i1'})
  assert.equal(locateMemorySource(rounds, record, 1), undefined)
  assert.equal(locateMemorySource(rounds, {...record, subject_id: 'a'}, 2), undefined)
  assert.equal(locateMemorySource(rounds, {...record, source_message: 'message-3'}, 3), undefined)
})
