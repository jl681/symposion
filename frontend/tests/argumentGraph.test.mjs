import test from 'node:test'
import assert from 'node:assert/strict'
import { supportRows } from '../src/arguments/argumentGraph.ts'
import { nodeLabel } from '../src/shared/labels.ts'
import { beliefTimelines, locateClaim, locateMemorySource, sharedEntries } from '../src/memory/sources.ts'

const graph = {
  nodes: ['t1', 'a1', 'p1', 'p2', 'q1'].map(id => ({id})),
  inferences: [
    {id: 'i1', premises: ['p1', 'a1'], conclusion: 'p2'},
    {id: 'i2', premises: ['p2'], conclusion: 't1'},
  ],
}

test('questions display their intended respondent without guessing for historical nodes', () => {
  const question = {role: 'question', id: 'q1'}
  assert.equal(nodeLabel({...question, addressed_to: 'epicurus'}), 'Question for Epicurus')
  assert.equal(nodeLabel({...question, addressed_to: 'user'}), 'Question for you')
  assert.equal(nodeLabel({...question, addressed_to: 'all'}), 'Question for all speakers')
  assert.equal(nodeLabel(question), 'Question')
  assert.equal(nodeLabel({role: 'premise'}), 'Premise')
})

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

const speakers = ['a', 'b']
const history = [1, 2, 3, 4].map(round_id => ({
  round_id,
  messages: speakers.map(sender_id => ({
    id: round_id + '-' + sender_id, sender_id,
    target_message_id: (round_id - 1) + (sender_id === 'a' ? '-b' : '-a'), target_refs: ['i1'],
  })),
  answers: speakers.map(agent_id => ({agent_id, argument: graph})),
}))
const opening = {id: '1-a/t1', role: 'thesis', round_id: 1, version: 1, operation: 'opening',
  claim: 'Choice matters.', active: true, source_message: '1-a', source_ref: 't1'}
const retained = {...opening, round_id: 2, operation: 'retain', trigger_message: '1-b', trigger_ref: 'i1'}

test('evolution follows a stable claim across retention, a new local reference and withdrawal', () => {
  const assumption = {...opening, id: '1-a/a1', role: 'assumption', source_ref: 'a1', claim: 'Pain persists.'}
  const revised = {...retained, round_id: 3, version: 2, operation: 'narrow', claim: 'Only while lucid.',
    source_message: '3-a', source_ref: 'p2', trigger_message: '2-b'}
  const withdrawn = {...revised, round_id: 4, version: 3, operation: 'retract', active: false,
    source_message: '4-a', trigger_message: '3-b', withdrawal: 'I withdraw that claim.'}
  const [steps, untouched] = beliefTimelines(history, 'a', 4, [opening, assumption, retained, revised, withdrawn])
  assert.deepEqual(steps.map(s => s.version), [1, 1, 2, 3])
  assert.deepEqual(steps[1].source, steps[0].source)
  assert.deepEqual(steps[1].trigger, {agent: 'b', round: 1, ref: 'i1'})
  assert.deepEqual(steps[2].source, {agent: 'a', round: 3, ref: 'p2'})
  assert.deepEqual(steps[3].trigger, {agent: 'b', round: 3, ref: 'i1'})
  assert.equal(steps[3].claim, steps[2].claim)
  assert.equal(steps[3].withdrawal, withdrawn.withdrawal)
  assert.equal(untouched.length, 1)
})

test('evolution rejects future decisions, another speaker’s source and unrelated peer targets', () => {
  assert.throws(() => beliefTimelines(history, 'a', 1, [opening, retained]), /source/)
  assert.throws(() => beliefTimelines(history, 'b', 2, [opening, retained]), /source/)
  for (const invalid of [{trigger_message: '1-a'}, {trigger_message: '3-b'}, {trigger_ref: 't1'}]) {
    assert.throws(() => beliefTimelines(history, 'a', 2, [opening, {...retained, ...invalid}]), /trigger/)
  }
})

const rounds = [1, 2].map(round_id => ({
  round_id,
  messages: speakers.map(sender_id => ({id: round_id + '-' + sender_id, sender_id})),
  answers: speakers.map(agent_id => ({agent_id, argument: {nodes: [
    {role: 'question', id: 'q1', text: 'How long?'},
    {role: 'thesis', id: agent_id === 'a' ? 't1' : 't2', text: 'Duration matters.'},
  ]}})),
}))
const agreement = {
  kind: 'agreement', round_id: 2, text: 'Duration matters.',
  sources: [{message_id: '2-a', ref_id: 't1'}, {message_id: '2-b', ref_id: 't2'}],
}

test('shared records preserve all local links and group only matching legacy questions within one round', () => {
  const questions = rounds.flatMap(r => r.messages.map(m => ({
    kind: 'issue', round_id: r.round_id, text: 'How long?', sources: [{message_id: m.id, ref_id: 'q1'}],
  })))
  const data = sharedEntries(rounds, speakers, 2, [...questions, agreement], 'a', [])
  assert.deepEqual(data.agreements[0].links, [
    {round: 2, agent: 'a', ref: 't1'}, {round: 2, agent: 'b', ref: 't2'},
  ])
  assert.deepEqual(data.issues.map(i => i.round), [2, 1])
  assert.deepEqual(data.issues[1].links, speakers.map(agent => ({agent, round: 1, ref: 'q1'})))
  assert.equal(data.issues[0].thread, undefined)
  assert.equal(sharedEntries(rounds, speakers, 2, questions, 'a', []).agreements.length, 0)
})

test('shared links fail closed on wrong rounds, missing speakers, stale text or wrong nodes', () => {
  const [a, b] = agreement.sources
  for (const change of [
    {round_id: 1}, {text: 'Another idea.'}, {sources: [a]}, {sources: [a, a]},
    {sources: [a, {...b, ref_id: 't1'}]}, {kind: 'issue', sources: [a]},
  ]) {
    assert.throws(() => sharedEntries(rounds, speakers, 2, [{...agreement, ...change}], 'a', []))
  }
  assert.throws(() => sharedEntries(rounds, speakers, 1, [agreement], 'a', []))
})
