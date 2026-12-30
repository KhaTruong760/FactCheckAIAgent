// A run on the API: its pipeline live while it streams, then its results. A run that
// failed or was interrupted (server restart, Ctrl-C in the CLI) can be resumed here, and
// one paused for human review gets its decisions here.
import { useEffect, useMemo, useState } from 'react'

import { resumeRun } from '../api/client'
import { useRunEvents, type StreamStatus } from '../api/useRunEvents'
import { derivePipeline } from '../pipeline/derive'
import { EventLog } from '../pipeline/EventLog'
import { PipelineView } from '../pipeline/PipelineView'
import { RunResults } from '../report/RunResults'
import { ReviewPanel } from './ReviewPanel'
import { RunHeader, type Tone } from './RunHeader'
import './pages.css'

const STATUS: Record<StreamStatus, [string, Tone]> = {
  idle: ['', 'muted'],
  connecting: ['Connecting…', 'muted'],
  live: ['Running', 'active'],
  reconnecting: ['Reconnecting…', 'muted'],
  running: ['Running', 'active'],
  review: ['Waiting for review', 'waiting'],
  done: ['Done', 'done'],
  failed: ['Failed', 'failed'],
  interrupted: ['Interrupted', 'failed'],
}

export function RunPage({ id }: { id: string }) {
  const [attempt, setAttempt] = useState(0) // bumped by a resume or review: follow the run's new stream
  const [resuming, setResuming] = useState(false)
  const [resumeError, setResumeError] = useState<string | null>(null)
  const live = useRunEvents(id, attempt)
  const pipeline = useMemo(() => derivePipeline(live.events), [live.events])
  const start = live.events.find((e) => e.type === 'start')
  const topic = pipeline.topic ?? live.run?.topic ?? null
  const [status, tone] = STATUS[live.status]
  const stopped = live.status === 'failed' || live.status === 'interrupted'

  useEffect(() => {
    document.title = topic ? `${topic} · FactCheck` : 'FactCheck'
  }, [topic])

  async function resume() {
    setResuming(true)
    setResumeError(null)
    try {
      await resumeRun(id)
      setAttempt((a) => a + 1)
    } catch (e) {
      setResumeError(e instanceof Error ? e.message : String(e))
    } finally {
      setResuming(false)
    }
  }

  return (
    <div className="run-page">
      <RunHeader topic={topic} mode={live.run?.mode ?? start?.mode ?? null} status={status} tone={tone} />

      {stopped && (
        <div className="notice" data-tone="failed">
          <div>
            <strong>{live.status === 'failed' ? 'This run failed.' : 'This run stopped before it finished.'}</strong>{' '}
            {live.error && <span className="error-text">{live.error}</span>}
            <p className="muted small">Every finished step is saved, so it can continue from where it stopped.</p>
            {resumeError && <p className="error">{resumeError}</p>}
          </div>
          <button className="primary" onClick={resume} disabled={resuming}>
            {resuming ? 'Resuming…' : 'Resume run'}
          </button>
        </div>
      )}

      {live.status === 'review' && live.run && (
        <ReviewPanel run={live.run} onSubmitted={() => setAttempt((a) => a + 1)} />
      )}

      {live.events.length > 0 ? (
        <>
          <PipelineView pipeline={pipeline} />
          <EventLog events={live.events} />
        </>
      ) : (
        live.status === 'connecting' && <p className="muted">Connecting to the run…</p>
      )}

      {live.status === 'failed' && !live.run && live.error && <p className="error">{live.error}</p>}
      {live.run && live.status !== 'review' && <RunResults run={live.run} />}
    </div>
  )
}
