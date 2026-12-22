// Replays a saved run (runs/<run_id>.jsonl) through the same views as a live one.
//
// A trace line is a node event without its `type` (graph/trace.py writes the same
// trace_record the API streams). Progress events aren't traced, so the ones the view
// leans on (research done, critic verdicts, revision rounds) are rebuilt from the updates.
import { useEffect, useMemo, useState } from 'react'

import type { Mode, NodeEvent, ProgressEvent, RunEvent, Usage } from '../api/types'

export type TraceRecord = Omit<NodeEvent, 'type'>

export const parseTrace = (jsonl: string): TraceRecord[] =>
  jsonl
    .split('\n')
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as TraceRecord)

/** Events with the trace time they happened at (ms since epoch), for paced replay. */
export interface TimedEvent {
  at: number
  event: RunEvent
}

// Omit applied to each member of a union; plain Omit would merge them into one shape
type Untyped<T> = T extends unknown ? Omit<T, 'type'> : never

export function traceToEvents(runId: string, topic: string, records: TraceRecord[], mode: Mode = 'topic'): TimedEvent[] {
  const out: TimedEvent[] = []
  const at = (r: TraceRecord) => Date.parse(r.ts)
  const push = (t: number, event: RunEvent) => out.push({ at: t, event })
  const owner = new Map<string, string>() // claim id -> sub-question id, as in derive.ts
  const total: Usage = { input_tokens: 0, output_tokens: 0, cost_usd: 0, cache_read_tokens: 0 }
  let round = 0
  const t0 = records.length ? at(records[0]) : 0

  push(t0, { type: 'start', run_id: runId, topic, mode, resumed: false })
  for (const r of records) {
    const t = at(r)
    const progress = (e: Untyped<ProgressEvent>) => push(t, { type: 'progress', ...e } as ProgressEvent)

    if (r.node === 'research') {
      const claims = Object.entries(r.claims ?? {})
      const sq = claims.find(([, c]) => c)?.[1]?.sub_question_id ?? owner.get(claims[0]?.[0] ?? '')
      for (const [cid, c] of claims) if (c) owner.set(cid, c.sub_question_id)
      const found = claims.filter(([, c]) => c).length
      const pages = Object.keys(r.evidence ?? {}).length
      if (sq) {
        progress({ node: 'research', kind: 'done', message: `${sq}: ${found} claims from ${pages} pages`, sub_question_id: sq, round, claims: found, pages })
      }
    } else if (r.node === 'critique') {
      const verdicts = Object.values(r.verdicts ?? {}).filter((v) => v !== null)
      const labels: Record<string, number> = {}
      for (const v of verdicts) labels[v.label] = (labels[v.label] ?? 0) + 1
      const flagged = verdicts.length - (labels.SUPPORTED ?? 0)
      progress({ node: 'critique', kind: 'done', message: `critic flagged ${flagged} of ${verdicts.length} claims`, labels, flagged })
    } else if (r.node === 'ground_check') {
      const requests = r.revision_requests ?? []
      if (requests.length) {
        round = r.round ?? round + 1
        for (const q of requests) for (const cid of q.claim_ids) owner.set(cid, q.sub_question_id)
        const ids = requests.map((q) => q.sub_question_id)
        const claims = requests.reduce((n, q) => n + q.claim_ids.length, 0)
        progress({ node: 'ground_check', kind: 'revise', message: `round ${round}: ${claims} claims failed, re-researching ${ids.join(', ')}`, round, sub_question_ids: ids, claims })
      } else {
        progress({ node: 'ground_check', kind: 'pass', message: 'no revision needed, writing the report', round })
      }
    }
    if (r.usage) {
      total.input_tokens += r.usage.input_tokens
      total.output_tokens += r.usage.output_tokens
      total.cost_usd += r.usage.cost_usd
      total.cache_read_tokens += r.usage.cache_read_tokens
    }
    push(t, { type: 'node', ...r })
  }
  const end = records.length ? at(records[records.length - 1]) : t0
  push(end, { type: 'done', run_id: runId, elapsed_s: (end - t0) / 1000, usage: { by_node: {}, total } })
  return out
}

/**
 * Reveal timed events at their recorded pace, `speed` times faster. A long quiet
 * stretch (a minute of research) is cut to `maxGapMs` so the replay keeps moving.
 */
export function useReplay(timed: TimedEvent[] | null, speed = 10, maxGapMs = 1500) {
  // the count belongs to one replay: a new `timed` starts over at 0 without a reset effect.
  // `take` counts restarts, so restarting from 0 still schedules the first event again
  const [progress, setProgress] = useState<{ of: TimedEvent[] | null; shown: number; take: number }>({
    of: null,
    shown: 0,
    take: 0,
  })
  const shown = progress.of === timed ? progress.shown : 0
  const total = timed?.length ?? 0

  useEffect(() => {
    if (!timed || shown >= timed.length) return
    // one timer per event: skip and restart just change `shown`
    const gap = shown === 0 ? 300 : Math.max(Math.min((timed[shown].at - timed[shown - 1].at) / speed, maxGapMs), 60)
    const timer = setTimeout(() => setProgress((p) => ({ of: timed, shown: shown + 1, take: p.take })), gap)
    return () => clearTimeout(timer)
  }, [timed, shown, progress.take, speed, maxGapMs])

  const events = useMemo(() => (timed ?? []).slice(0, shown).map((t) => t.event), [timed, shown])
  return {
    events,
    done: total > 0 && shown === total,
    skip: () => setProgress((p) => ({ of: timed, shown: total, take: p.take })),
    restart: () => setProgress((p) => ({ of: timed, shown: 0, take: p.take + 1 })),
  }
}
