import { ChevronRight, PanelRightClose } from 'lucide-react'
import { AgentInspector, type Selection } from './AgentInspector'
import { Topology } from '../topology/Topology'
import { memoryLabels } from '../memory/memory'
import { title } from '../shared/labels'
import type { ClaimLocation, Debate, Progress, Round } from '../shared/model'

export function Inspector({ debate, close, go, selection, select, events, enabled, showSource }: {
  showSource: (location: ClaimLocation) => void
  selection?: Selection; select: (s?: Selection) => void; events: Progress[]; enabled: boolean
  debate: Debate; close: () => void; go: (round: Round, agent?: string) => void
}) {
  const speaker = selection ?? {agent: debate.agents[0]}
  return <>
    <div className="bar"><strong>Inspector</strong><button aria-label="Close inspector" onClick={close}><PanelRightClose size={18}/></button></div>
    {debate.created_at && <div className="inspect-tabs">
      <button aria-pressed={!selection} onClick={() => select()}>Overview</button>
      <button aria-pressed={!!selection && !selection.memory} onClick={() =>
        select({agent: speaker.agent === 'chair' ? debate.agents[0] : speaker.agent, round: speaker.round})}>Agent</button>
      <button aria-pressed={!!selection?.memory} onClick={() => select({...speaker, memory: selection?.memory ?? 'shared'})}>Memory</button>
    </div>}
    {selection ? <div className="inspect-content" key={[selection.agent, selection.round, selection.memory].join('-')}>
      <AgentInspector debate={debate} selection={selection} select={select} events={events} enabled={enabled} showSource={showSource}/>
    </div> : <div className="inspect-content">
      <Topology key={debate.debate_id} debate={debate} events={events} go={go}/>
      <h4>Session details</h4>
      <dl>
        <dt>Mode</dt><dd>{debate.live ? 'Model' : 'Archived preview'}</dd>
        {debate.memory && <><dt>Memory</dt><dd>{memoryLabels[debate.memory]}</dd></>}
        {debate.live && <><dt>Model</dt><dd>{debate.model || debate.provider}</dd></>}
        <dt>Rounds</dt><dd>{debate.rounds.length}</dd>
        <dt>Contributions</dt><dd>{debate.rounds.reduce((n, r) => n + r.answers.length, 0)}</dd>
        {debate.created_at && <><dt>Created</dt><dd>{debate.created_at.slice(0,10)}</dd></>}
      </dl>
      <h4>Round index</h4>
      {debate.rounds.map(r => <button className="jump" key={r.round_id} onClick={() => go(r)}>
        <span>{String(r.round_id).padStart(2, '0')}</span>{title(r.stage)}<ChevronRight size={15}/>
      </button>)}
      {!debate.rounds.length && <p>No rounds yet.</p>}
    </div>}
  </>
}
