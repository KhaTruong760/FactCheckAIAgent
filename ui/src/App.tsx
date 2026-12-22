// Temporary shell: start a run, or replay a saved one with ?demo, and show its pipeline
// then its report. Step E replaces it with the landing page.
import { useEffect, useMemo, useState, type SubmitEvent } from 'react'

import { createRun } from './api/client'
import type { Mode, RunView } from './api/types'
import { useRunEvents } from './api/useRunEvents'
import { derivePipeline } from './pipeline/derive'
import { EventLog } from './pipeline/EventLog'
import { PipelineView } from './pipeline/PipelineView'
import { parseTrace, traceToEvents, useReplay, type TimedEvent } from './pipeline/replay'
import { ReportView } from './report/ReportView'
import { RunSummary } from './report/RunSummary'
import { UnverifiedPanel } from './report/UnverifiedPanel'

const params = new URLSearchParams(location.search)

interface Demo {
  timed: TimedEvent[]
  run: RunView
}

async function loadDemo(): Promise<Demo> {
  // a real run (one revision round, one rewrite), until step E brings the saved examples
  const [{ default: trace }, { default: run }] = await Promise.all([
    import('./fixtures/b44e39d6.jsonl?raw'),
    import('./fixtures/b44e39d6.run.json'),
  ])
  return { timed: traceToEvents(run.run_id, run.topic, parseTrace(trace)), run: run as RunView }
}

export default function App() {
  const [topic, setTopic] = useState('')
  const [mode, setMode] = useState<Mode>('topic')
  const [runId, setRunId] = useState<string | null>(params.get('run'))
  const [startError, setStartError] = useState<string | null>(null)
  const [demo, setDemo] = useState<Demo | null>(null)
  const live = useRunEvents(demo ? null : runId)
  const replayed = useReplay(demo?.timed ?? null)
  const events = demo ? replayed : live.events
  const pipeline = useMemo(() => derivePipeline(events), [events])
  // a replay shows its result once it has played through, as a live run would
  const run = demo ? (replayed.length === demo.timed.length ? demo.run : null) : live.run

  const playDemo = () => void loadDemo().then(setDemo)

  useEffect(() => {
    if (params.has('demo')) playDemo()
  }, [])

  async function start(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault()
    setStartError(null)
    try {
      const { run_id } = await createRun({ topic, mode })
      history.replaceState(null, '', `?run=${run_id}`) // reload keeps watching this run
      setDemo(null)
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
        <button type="button" onClick={playDemo}>
          Replay an example
        </button>
      </form>
      {startError && <p className="error">{startError}</p>}

      {demo ? (
        <p className="run-status">Replay of a saved run: {pipeline.topic}</p>
      ) : (
        runId && (
          <p className="run-status">
            Run <code>{runId}</code>: {live.status}
            {live.error && <span className="error"> ({live.error})</span>}
          </p>
        )
      )}
      {events.length > 0 && (
        <>
          <PipelineView pipeline={pipeline} />
          <EventLog events={events} />
        </>
      )}
      {run && (
        <>
          <RunSummary run={run} />
          <div className="results">
            {run.report ? <ReportView run={run} /> : <p className="run-status">No report was written.</p>}
            <UnverifiedPanel run={run} />
          </div>
        </>
      )}
    </main>
  )
}
