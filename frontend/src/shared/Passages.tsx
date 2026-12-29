import { BookOpen, ChevronDown } from 'lucide-react'
import { sourceLabel } from './labels'

export interface Trace {
  tools: string[]
  passages: {id: string; title: string; chapter: string; text: string}[]
}

export function Passages({ ids, trace, failed }: { ids: string[]; trace?: Trace; failed: boolean }) {
  return <>
    {ids.map(id => {
      const passage = trace?.passages.find(p => p.id === id)
      return <details key={id}>
        <summary><BookOpen size={15}/><span>{sourceLabel(id)}</span><ChevronDown size={14}/></summary>
        <code>{id}</code>
        {passage ? <>
          <h5>{passage.title} · {passage.chapter}</h5>
          <blockquote>{passage.text}</blockquote>
        </> : <p>{trace || failed ? 'Matching source text unavailable.' : 'Loading…'}</p>}
      </details>
    })}
  </>
}
