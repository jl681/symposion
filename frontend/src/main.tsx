import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './app/App'

// Keep the global cascade independent of the order in which views import each other.
import './metrics/metrics.css'
import './inspector/inspector.css'
import './arguments/arguments.css'
import './topology/topology.css'
import './app/style.css'
import './debate/live.css'

createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>)
