// Claims the pipeline found but couldn't verify (finalize's unverified_claim_ids),
// each with the critic's reason. They are left out of the report.
import type { RunView } from '../api/types'
import { LABELS, domain } from './format'

export function UnverifiedPanel({ run }: { run: RunView }) {
  const items = run.unverified_claim_ids.map((id) => ({ id, claim: run.claims[id], verdict: run.verdicts[id] }))
  if (!items.length) return null
  return (
    <section className="unverified">
      <h3>
        Could not verify <span className="count">{items.length}</span>
      </h3>
      <p className="hint">Claims found during research that the critic couldn't back with a source. They're left out of the report.</p>
      <ul>
        {items.map(({ id, claim, verdict }) => {
          const page = run.evidence[verdict?.evidence_id ?? claim?.evidence_ids[0] ?? '']
          return (
            <li key={id}>
              <p className="claim">{claim?.text ?? id}</p>
              <p className="why">
                <span className="chip" data-label={verdict?.label}>
                  {verdict ? LABELS[verdict.label] : 'No verdict'}
                </span>{' '}
                {verdict ? readable(verdict.reason, run) : 'The critic never judged this claim.'}
              </p>
              {page && (
                <a className="domain" href={page.url} target="_blank" rel="noreferrer">
                  {page.title || domain(page.url)} · {domain(page.url)}
                </a>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** ground_check names pages by evidence id ("quote not found on page ee323bda"); show the site instead. */
const readable = (reason: string, run: RunView) =>
  reason.replace(/\bpage ([0-9a-f]{8})\b/g, (m, id: string) => (run.evidence[id] ? `the ${domain(run.evidence[id].url)} page` : m))
