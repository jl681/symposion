import assert from 'node:assert/strict'
import test from 'node:test'
import { deliveries, sourceOf } from '../src/topology/routing.ts'

const opening = { id: '1-a', sender_id: 'a', recipient_ids: ['chair', 'b'] }
const task = {
  id: '1-chair-b', sender_id: 'chair', recipient_ids: ['b'],
  payload: { source_message: '1-a', source_node: 'p1' },
}
const rounds = [{ round_id: 1, messages: [opening] }, { round_id: 2, messages: [task] }]

test('hybrid fan-out preserves one message and two directed deliveries', () => {
  assert.deepEqual(deliveries(rounds[0]), [
    { message: opening, to: 'chair' }, { message: opening, to: 'b' },
  ])
  assert.deepEqual(deliveries(rounds[1]), [{ message: task, to: 'b' }])
})

test('no inferred edges for independent or uncommitted rounds', () => {
  assert.deepEqual(deliveries({ messages: [] }), [])
  assert.deepEqual(deliveries(), [])
})

test('chair and peer links resolve exact message IDs regardless of commit round', () => {
  const expected = { round: rounds[0], source: opening }
  assert.deepEqual(sourceOf(rounds, task), expected)
  assert.deepEqual(sourceOf(rounds, { target_message_id: '1-a' }), expected)
  assert.equal(sourceOf(rounds, opening), undefined)
  assert.equal(sourceOf(rounds, { target_message_id: 'missing' }), undefined)
})
