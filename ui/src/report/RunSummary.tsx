// Headline numbers for a run: revision rounds, claims kept and dropped, sentences the
// audit supports, cost and wall-clock time.
import type { RunView } from '../api/types'

export function RunSummary({ run }: { run: RunView }) {
  const claims = Object.keys(run.claims).length
  const dropped = run.unverified_claim_ids.length
  const sentences = run.sentence_verdicts.length
  const supported = run.sentence_verdicts.filter((s) => s.label === 'SUPPORTED').length
  const { total } = run.usage
  const tokens = total.input_tokens + total.output_tokens

  return (
    <dl className="summary">
      <Tile label="Revision rounds" value={String(run.round)} />
      <Tile label="Claims kept" value={`${claims - dropped} of ${claims}`} sub={`${dropped} dropped`} />
      {sentences > 0 && <Tile label="Sentences supported" value={`${supported} of ${sentences}`} />}
      <Tile
        label="Cost"
        value={`$${total.cost_usd.toFixed(2)}`}
        sub={`${compact(tokens)} tokens${total.cache_read_tokens ? `, ${compact(total.cache_read_tokens)} cached` : ''}`}
      />
      <Tile label="Time" value={run.elapsed_s === null ? '–' : clock(run.elapsed_s)} />
    </dl>
  )
}

function Tile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="tile">
      <dt>{label}</dt>
      <dd>
        {value}
        {sub && <span className="sub">{sub}</span>}
      </dd>
    </div>
  )
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`

const compact = (n: number) =>
  n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : String(n)
