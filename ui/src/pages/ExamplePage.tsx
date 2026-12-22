// A saved run replayed through the live views, then its results.
import { useEffect, useMemo } from 'react'

import { loadExample, useLoad } from '../examples'
import { Link } from '../Link'
import { derivePipeline } from '../pipeline/derive'
import { EventLog } from '../pipeline/EventLog'
import { PipelineView } from '../pipeline/PipelineView'
import { useReplay } from '../pipeline/replay'
import { RunResults } from '../report/RunResults'
import { RunHeader } from './RunHeader'
import './pages.css'

export function ExamplePage({ id }: { id: string }) {
  const example = useLoad(() => loadExample(id), id)
  const replay = useReplay(example.data?.timed ?? null)
  const pipeline = useMemo(() => derivePipeline(replay.events), [replay.events])
  const run = example.data?.run

  useEffect(() => {
    document.title = run?.topic ? `${run.topic} · FactCheck` : 'FactCheck'
  }, [run?.topic])

  if (example.error) {
    return (
      <div className="run-page">
        <p className="error">{example.error}</p>
        <Link to={{ page: 'home' }}>Back to the start page</Link>
      </div>
    )
  }

  return (
    <div className="run-page">
      <RunHeader
        topic={run?.topic ?? null}
        mode={run?.mode ?? null}
        badge="Saved run"
        status={replay.done ? 'Done' : 'Replaying at 10×'}
        tone={replay.done ? 'done' : 'active'}
      >
        {replay.done ? (
          <button onClick={replay.restart}>Replay</button>
        ) : (
          <button onClick={replay.skip} disabled={!run}>
            Skip to the result
          </button>
        )}
      </RunHeader>

      {replay.events.length > 0 && (
        <>
          <PipelineView pipeline={pipeline} />
          <EventLog events={replay.events} />
        </>
      )}
      {replay.done && run && <RunResults run={run} />}
    </div>
  )
}
