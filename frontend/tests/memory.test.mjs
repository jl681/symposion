import assert from 'node:assert/strict'
import test from 'node:test'
import { initialLimits, memoryHint, memoryOptions } from '../src/memory/memory.ts'

test('launch sends only the limits supported by the selected memory mode', () => {
  assert.deepEqual(memoryOptions('recall', initialLimits),
    {memory: 'recall', window_size: 1, memory_top_k: 3, max_memory_chars: 2048})
  const edited = {window_size: '2', memory_top_k: '4', max_memory_chars: '700'}
  assert.deepEqual(memoryOptions('recall', edited),
    {memory: 'recall', window_size: 2, memory_top_k: 4, max_memory_chars: 700})
  assert.deepEqual(memoryOptions('window', {...edited, memory_top_k: ''}), {memory: 'window', window_size: 2})
  assert.deepEqual(memoryOptions('full', {...edited, window_size: ''}), {memory: 'full'})
})

test('memory limits must be positive integers that survive JSON serialization', () => {
  for (const field of Object.keys(initialLimits)) {
    for (const value of ['', '0', '-1', '1.1', 'NaN', '9007199254740992']) {
      assert.throws(() => memoryOptions('recall', {...initialLimits, [field]: value}), /positive whole/)
    }
  }
})

test('round hints respect the topology, window and optional termination limit', () => {
  for (const topology of ['hybrid', 'centralized']) {
    assert.match(memoryHint('recall', topology, true, '1'), /Only one round/)
  }
  assert.match(memoryHint('recall', 'independent', false, '1'), /no earlier history/)
  assert.match(memoryHint('recall', 'decentralized', false, '1'), /round 3/)
  assert.match(memoryHint('recall', 'decentralized', false, '2'), /covers all/)
  assert.match(memoryHint('recall', 'decentralized', true, '3'), /round 5/)
  assert.match(memoryHint('window', 'decentralized', true, '4'), /covers all/)
  assert.match(memoryHint('window', 'decentralized', false, '1'), /only recent/)
})
