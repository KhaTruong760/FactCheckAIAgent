// A paused run's questions for a person: approve or reject each claim the critic only
// partly backed (agents/review.py). Claims left undecided stay out of the report.
import { useState } from 'react'

import { reviewRun } from '../api/client'
import type { Decision, RunView } from '../api/types'
import { domain } from '../report/format'

export function ReviewPanel({ run, onSubmitted }: { run: RunView; onSubmitted: () => void }) {
  const [decisions, setDecisions] = useState<Record<string, Decision>>({})
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const ids = run.review_claim_ids ?? []
  const undecided = ids.filter((id) => !decisions[id]).length

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setSending(true)
    setError(null)
    try {
      await reviewRun(run.run_id, decisions)
      onSubmitted()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setSending(false)
    }
  }

  return (
    <form className="review" onSubmit={submit} aria-label="Claims to review">
      <h2>
        {ids.length} {ids.length === 1 ? 'claim needs' : 'claims need'} your review
      </h2>
      <p className="muted small">
        The critic found only partial support for these. Approved claims can be used in the report; rejected and
        undecided ones stay out. The run is saved, so you can come back to it later.
      </p>
      <ul>
        {ids.map((id) => {
          const claim = run.claims[id]
          const verdict = run.verdicts[id]
          const page = run.evidence[verdict?.evidence_id ?? claim?.evidence_ids[0] ?? '']
          return (
            <li key={id}>
              <fieldset disabled={sending}>
                <legend>{claim?.text ?? id}</legend>
                {verdict?.reason && (
                  <p className="small">
                    <strong>Critic:</strong> {verdict.reason}{' '}
                    <span className="muted">({Math.round(verdict.confidence * 100)}% confident)</span>
                  </p>
                )}
                {verdict?.quote && <blockquote>{verdict.quote}</blockquote>}
                {page && (
                  <a className="small" href={page.url} target="_blank" rel="noreferrer">
                    {page.title || domain(page.url)} · {domain(page.url)}
                  </a>
                )}
                <div className="review-choices">
                  {(['approve', 'reject'] as const).map((d) => (
                    <label key={d} data-choice={d}>
                      <input
                        type="radio"
                        name={id}
                        checked={decisions[id] === d}
                        onChange={() => setDecisions((all) => ({ ...all, [id]: d }))}
                      />
                      {d === 'approve' ? 'Approve' : 'Reject'}
                    </label>
                  ))}
                </div>
              </fieldset>
            </li>
          )
        })}
      </ul>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="review-submit">
        <button className="primary" type="submit" disabled={sending}>
          {sending ? 'Continuing…' : 'Continue run'}
        </button>
        {undecided > 0 && <span className="muted small">{undecided} undecided</span>}
      </div>
    </form>
  )
}
