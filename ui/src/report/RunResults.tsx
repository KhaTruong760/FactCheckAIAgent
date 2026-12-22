import type { RunView } from '../api/types'
import { ReportView } from './ReportView'
import { RunSummary } from './RunSummary'
import { UnverifiedPanel } from './UnverifiedPanel'

/** Everything shown once a run has finished: summary, report, claims that couldn't be verified. */
export function RunResults({ run }: { run: RunView }) {
  return (
    <>
      <RunSummary run={run} />
      <div className="results">
        {run.report ? <ReportView run={run} /> : <p className="muted">No report was written.</p>}
        <UnverifiedPanel run={run} />
      </div>
    </>
  )
}
