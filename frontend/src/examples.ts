import type { Answer, Debate } from './model'

function statement(agent_id: string, interpretation: string, citation: string): Answer {
  return {agent_id, interpretation, citations: [citation], application: '', clarification: ''}
}

// Illustrative readings of the bundled excerpts. Never written to the session store.
const dialogue = {
  agents: ['epictetus', 'epicurus'], status: 'completed' as const,
  active: false, live: false, created_at: '',
}
export const examples: Debate[] = [
  {
    ...dialogue, debate_id: 'sample-happiness', name: 'Virtue and happiness',
    question: 'Can a virtuous person be happy despite lifelong pain?',
    topology: 'decentralized',
    rounds: [
      {round_id: 1, stage: 'opening', answers: [
        statement('epictetus', 'Pain puts our fortitude to the test. If happiness depends on how we exercise our judgment, a person in pain can still choose well and live a good life.', 'epictetus_epicench_s10_excerpt'),
        statement('epicurus', 'We can admire the courage of someone who suffers and still want their pain to end. If pleasure reaches its limit when pain is removed, what does courage alone tell us about their happiness?', 'epicurus_princdoc_s3_excerpt'),
      ], messages: [
        {id: '1-epictetus', sender_id: 'epictetus', recipient_ids: ['epicurus']},
        {id: '1-epicurus', sender_id: 'epicurus', recipient_ids: ['epictetus']},
      ]},
      {round_id: 2, stage: 'objection', answers: [
        statement('epictetus', 'Would you make a good life depend on circumstances beyond our control? The way we judge an experience remains a separate question.', 'epictetus_epicench_s1_excerpt'),
        statement('epicurus', 'There is a difference between the capacity to endure pain and the experience of relief. Which of these is the good we seek for the person who suffers?', 'epicurus_princdoc_s3_excerpt'),
      ], messages: [
        {id: '2-epictetus', sender_id: 'epictetus', recipient_ids: ['epicurus']},
        {id: '2-epicurus', sender_id: 'epicurus', recipient_ids: ['epictetus']},
      ]},
    ],
  },
  {
    ...dialogue, debate_id: 'sample-control', name: 'The limits of control',
    question: 'Where should we look for peace of mind?', topology: 'independent',
    rounds: [{round_id: 1, stage: 'opening', messages: [], answers: [
      statement('epictetus', 'Begin by asking which parts of the situation are yours to decide. You can direct your judgment even when the outcome rests with someone else.', 'epictetus_epicench_s1_excerpt'),
      statement('epicurus', 'Consider what causes distress. Removing a source of pain can do more for a peaceful life than seeking another pleasure.', 'epicurus_princdoc_s3_excerpt'),
    ]}],
  },
]
