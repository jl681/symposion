import { useEffect, useState } from 'react'
import { ArrowRight, CornerUpLeft } from 'lucide-react'
import type { Debate, ClaimLocation } from '../shared/model'
import { request } from '../shared/api'
import { nodeLabel, title } from '../shared/labels'
import { locateClaim } from '../memory/sources'
import { supportRows, type Argument } from './argumentGraph'
import { Passages, type Trace } from '../shared/Passages'
import { BeliefHistory } from '../memory/BeliefHistory'
import { Portrait } from '../shared/Portrait'

function Graph({ graph, path, focus, choose }: {
  graph: Argument; path: string; focus?: string; choose: (id: string) => void
}) {
  const [trace, setTrace] = useState<Trace>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    request<Trace>(path, controller.signal).then(setTrace)
      .catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [path])
  const selected = focus ?? graph.nodes.find(n => n.role === 'thesis')!.id
  const node = graph.nodes.find(n => n.id === selected)
  const step = graph.inferences.find(i => i.id === selected)
  const questions = graph.nodes.filter(n => n.role === 'question')
  function chip(n: Argument['nodes'][number]) {
    return <button key={n.id} aria-pressed={selected === n.id} onClick={() => choose(n.id)} title={n.text}>
      <b>{n.id}</b>{nodeLabel(n)}
    </button>
  }
  return <>
    <div className="logic-map">
      {supportRows(graph).map(row =>
        <div className="support" key={row.step.id}>
          <div>{row.premises.map(chip)}</div>
          <ArrowRight size={16}/>
          <button className="warrant" aria-pressed={selected === row.step.id}
            title={row.step.warrant} onClick={() => choose(row.step.id)}>
            <b>{row.step.id}</b>Inference
          </button>
          <ArrowRight size={16}/>
          {chip(row.conclusion)}
        </div>)}
      {!!questions.length && <div className="questions">{questions.map(chip)}</div>}
    </div>
    <div className="claim" key={selected}>
      <h4>{selected} · {node ? nodeLabel(node) + ' · ' + title(node.basis) : 'Inference · Warrant'}</h4>
      <p>{node?.text ?? step?.warrant}</p>
      {node && <Passages ids={node.citations} trace={trace} failed={failed}/>}
    </div>
  </>
}

export function Arguments({ debate, diagnostics, location: selected, setLocation }: {
  debate: Debate; diagnostics: boolean; location?: ClaimLocation; setLocation: (next: ClaimLocation) => void
}) {
  const rounds = debate.rounds.filter(r => r.answers.some(a => a.argument))
  const latest = rounds.at(-1)!
  const [initial] = useState<ClaimLocation>(() => ({
    round: latest.round_id, agent: latest.answers.find(a => a.argument)!.agent_id,
  }))
  const location = selected ?? initial
  const round = rounds.find(r => r.round_id === location.round)!
  const agent = location.agent
  const answer = round.answers.find(a => a.agent_id === agent)!
  const path = '/' + encodeURIComponent(debate.debate_id) + '/rounds/' + location.round + '/agents/' + encodeURIComponent(agent)
  const sent = round.messages.find(m => m.sender_id === agent)
  const task = round.messages.find(m => m.sender_id === 'chair' && m.recipient_ids.includes(agent))?.payload
  const target = task?.source_message ?? sent?.target_message_id
  const refs = task ? [task.source_node] : sent?.target_refs
  function jump(next?: ClaimLocation) {
    if (!next) return
    setLocation(next)
    requestAnimationFrame(() => document.querySelector('.argument-view')?.scrollIntoView({block: 'start'}))
  }

  return <section className="argument-view">
    <div className="graph-picker">
      {round.answers.filter(a => a.argument).map(a =>
        <button key={a.agent_id} aria-pressed={agent === a.agent_id}
          onClick={() => setLocation({round: location.round, agent: a.agent_id})}>
          <Portrait id={a.agent_id} size={26}/>{title(a.agent_id)}
        </button>)}
      <select aria-label="Argument round" value={location.round} onChange={e => {
        const next = rounds.find(r => r.round_id === Number(e.target.value))!
        const speaker = next.answers.find(a => a.argument && a.agent_id === agent) ?? next.answers.find(a => a.argument)!
        setLocation({round: next.round_id, agent: speaker.agent_id})
      }}>
        {rounds.map(r => <option key={r.round_id} value={r.round_id}>Round {r.round_id} · {title(r.stage)}</option>)}
      </select>
    </div>
    {target && <div className="claim-links">{refs?.map(ref =>
      <button key={ref} onClick={() => jump(locateClaim(rounds, target, ref))}><CornerUpLeft size={14}/>
        {task ? 'Chair focus' : title(sent?.act ?? sent?.kind ?? 'Target')} · {target}/{ref}
      </button>)}</div>}
    <Graph key={'graph-' + path} graph={answer.argument!} path={path} focus={location.ref}
      choose={ref => setLocation({...location, ref})}/>
    {debate.tracks_beliefs && <BeliefHistory key={'beliefs-' + path} path={path} enabled={diagnostics}
      agent={agent} round={location.round} rounds={rounds} showSource={jump}/>}
  </section>
}
