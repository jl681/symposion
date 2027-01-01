import test from 'node:test'
import assert from 'node:assert/strict'
import { responseTargets, sharedEntries } from '../src/memory/sources.ts'

const speakers = ['a', 'b']
const text = 'What counts as pain?'
const reply = {message_id: '2-b', sender_id: 'b', round_id: 2, act: 'answer_question'}
const rounds = [
  {round_id: 1,
    messages: speakers.map((sender_id, i) => ({id: '1-' + sender_id, sender_id, recipient_ids: [speakers[1-i]]})),
    answers: speakers.map((agent_id, i) => ({agent_id, argument: {inferences: [], nodes: [
      {id: 'q1', role: 'question', text, addressed_to: speakers[1-i]},
    ]}}))},
  {round_id: 2,
    messages: [{id: '2-b', sender_id: 'b', recipient_ids: ['a'], act: reply.act,
      target_message_id: '1-a', target_refs: ['q1']}],
    answers: [{agent_id: 'b', argument: {nodes: [{id: 't1', role: 'thesis'}]}}]},
]

test('inspector follows the selected message even when a later question reuses the ID', () => {
  const later = structuredClone(rounds[0])
  later.round_id = 2
  later.messages[0].id = '2-a'
  later.messages[1].id = '2-b'
  later.answers[0].argument.nodes[0].text = 'A later question'
  const last = structuredClone(rounds[1])
  last.round_id = 3
  last.messages[0].id = '3-b'
  const history = [rounds[0], later, last]
  assert.deepEqual(responseTargets(history, last, 'b'), [
    {location: {agent: 'a', round: 1, ref: 'q1'}, role: 'question', text},
  ])
  assert.deepEqual(responseTargets(history, rounds[0], 'b'), [])
  last.messages[0].target_message_id = '2-a'
  assert.equal(responseTargets(history, last, 'b')[0].text, 'A later question')
  later.messages[0].recipient_ids = []
  assert.deepEqual(responseTargets(history, last, 'b'), [undefined])
})

test('inspector links inferences and never substitutes a missing, future or user-only focus', () => {
  const [source, reply] = structuredClone(rounds)
  const graph = source.answers[0].argument
  graph.inferences = [{id: 'i1', warrant: 'The premise supports the conclusion.'}]
  graph.nodes[0].addressed_to = 'user'
  reply.messages[0].target_refs = ['i1', 'missing', 'q1']
  assert.deepEqual(responseTargets([source, reply], reply, 'b'), [
    {location: {agent: 'a', round: 1, ref: 'i1'}, role: 'inference', text: graph.inferences[0].warrant},
    undefined, undefined,
  ])
  source.round_id = 3
  assert.deepEqual(responseTargets([reply, source], reply, 'b'), [undefined, undefined, undefined])
})
const questions = speakers.map((sender_id, i) => ({
  sender_id, addressed_to: speakers[1-i], ref: {message_id: '1-' + sender_id, ref_id: 'q1'},
  round_id: 1, text, status: i ? 'unanswered' : 'answered', responses: i ? [] : [reply],
}))
const records = questions.map(({ref}) => ({kind: 'issue', round_id: 1, text, sources: [ref]}))

test('identical questions stay separate and link only to the matching reply', () => {
  const {issues} = sharedEntries(rounds, speakers, 2, records, 'a', [...questions].reverse())
  assert.deepEqual(issues.map(i => i.links), speakers.map(agent => [{agent, round: 1, ref: 'q1'}]))
  assert.deepEqual(issues.map(i => i.thread.status), ['answered', 'unanswered'])
  assert.deepEqual(issues.map(i => i.thread.responses), [[reply], []])
})

test('question links reject mismatched origins, replies and snapshots', () => {
  const [first, other] = questions
  for (const change of [
    {sender_id: 'b'}, {addressed_to: 'a'}, {text: 'Another question?'}, {round_id: 2},
    {responses: [{...reply, message_id: '2-a'}]}, {responses: [{...reply, sender_id: 'a'}]},
    {responses: [{...reply, act: 'defer'}]},
  ]) {
    assert.throws(() => sharedEntries(rounds, speakers, 2, records, 'a', [{...first, ...change}, other]))
  }
  for (const data of [[first], [first, first, other]]) {
    assert.throws(() => sharedEntries(rounds, speakers, 2, records, 'a', data))
  }
  assert.throws(() => sharedEntries(rounds, speakers, 1, records, 'a', questions))
  const [opening, response] = rounds
  for (const change of [{recipient_ids: ['c']}, {target_message_id: '1-b'}, {target_refs: ['p1']}]) {
    const invalid = [opening, {...response, messages: [{...response.messages[0], ...change}]}]
    assert.throws(() => sharedEntries(invalid, speakers, 2, records, 'a', questions))
  }
})

test('resolution and objection evidence stay attached to the answer and its asker', () => {
  const history = structuredClone(rounds)
  history[1].answers[0].argument.nodes.push({id: 'p1', role: 'premise', text: 'A reason.'})
  history[1].answers[0].argument.inferences = []
  const reaction = {id: '3-a', sender_id: 'a', recipient_ids: ['b'], act: 'accept_answer',
    target_message_id: '2-b', target_refs: ['p1']}
  history.push({round_id: 3, messages: [reaction],
    answers: [{agent_id: 'a', argument: {nodes: [], inferences: []}}]})
  const review = {message_id: '3-a', answer_id: '2-b', round_id: 3, act: 'accept_answer', focus_ref: 'p1'}
  const checked = structuredClone(questions)
  Object.assign(checked[0], {resolution: 'resolved', reviews: [review]})
  const result = () => sharedEntries(history, speakers, 3, records, 'b', checked)
  assert.equal(result().issues[0].thread.resolution, 'resolved')
  for (const invalid of [[], [{...review, round_id: 4}], [{...review, answer_id: '2-c'}],
    [{...review, act: 'object'}], [{...review, focus_ref: 'i1'}]]) {
    checked[0].reviews = invalid
    assert.throws(result)
  }

  checked[0].reviews = [{...review, act: 'object'}]
  checked[0].resolution = 'disputed'
  reaction.act = 'object'
  const objection = {focus: {message_id: '2-b', ref_id: 'p1'}, objection_ids: ['3-a'], persistent: false}
  const disputes = d => sharedEntries(history, speakers, 3, records, 'b', checked, [d]).disagreements
  assert.deepEqual(disputes(objection), [{source: {round: 2, agent: 'b', ref: 'p1'},
    text: 'A reason.', links: [{round: 3, agent: 'a'}], persistent: false}])
  for (const objection_ids of [[], ['2-b'], ['3-a', '3-a'], ['4-c']]) {
    assert.throws(() => disputes({...objection, objection_ids}))
  }
})

test('a clarification links to the matching parent even with repeated question IDs', () => {
  const history = structuredClone(rounds)
  history[1].messages[0].act = 'clarify'
  history[1].answers[0].argument.nodes.push({id: 'q1', role: 'question', text, addressed_to: 'a'})
  const threads = structuredClone(questions)
  threads[0].responses[0].act = 'clarify'
  const child = {...threads[1], ref: {message_id: '2-b', ref_id: 'q1'}, round_id: 2, clarifies: threads[0].ref}
  const all = [...records, {kind: 'issue', round_id: 2, text, sources: [child.ref]}]
  const view = () => sharedEntries(history, speakers, 2, all, 'a', [...threads, child])
  assert.deepEqual(view().issues[0].parent, {agent: 'a', round: 1, ref: 'q1'})
  child.clarifies = threads[1].ref
  assert.throws(view)
})
