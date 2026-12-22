// Temporary dev screen: start a run and watch its raw events. Steps C-E replace it
// with the pipeline view, the report and the landing page.
import { useState, type FormEvent } from 'react'

import { createRun } from './api/client'
import type { Mode } from './api/types'
import { useRunEvents } from './api/useRunEvents'

const initialRunId = new URLSearchParams(location.search).get('run')

export default function App() {
  const [topic, setTopic] = useState('')
  const [mode, setMode] = useState<Mode>('topic')
  const [runId, setRunId] = useState<string | null>(initialRunId)
  const [startError, setStartError] = useState<string | null>(null)
  const { events, status, run, error } = useRunEvents(runId)

  async function start(e: FormEvent) {
    e.preventDefault()
    setStartError(null)
    try {
      const { run_id } = await createRun({ topic, mode })
      history.replaceState(null, '', `?run=${run_id}`) // reload keeps watching this run
      setRunId(run_id)
    } catch (err) {
      setStartError(err instanceof Error ? err.message : String(err))
    }
  }

  return (
    <main>
      <h1>FactCheck</h1>
      <form onSubmit={start}>
        <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="A topic or a claim" />
        <select value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
          <option value="topic">Topic</option>
          <option value="claim">Claim</option>
        </select>
        <button disabled={topic.trim().length < 3}>Check</button>
      </form>
      {startError && <p className="error">{startError}</p>}

      {runId && (
        <p>
          Run <code>{runId}</code>: {status}
          {error && <span className="error"> ({error})</span>}
        </p>
      )}
      <ol className="log">
        {events.map((e, i) => (
          <li key={i}>
            <b>{e.type}</b> {e.type === 'progress' ? e.message : e.type === 'node' ? e.node : ''}
          </li>
        ))}
      </ol>
      {run?.markdown && <pre>{run.markdown}</pre>}
    </main>
  )
}
