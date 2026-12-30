import { describe, expect, it } from 'vitest'

import type { Label, RunEvent, SentenceVerdict, Verdict } from '../api/types'
import { derivePipeline, type Pipeline } from './derive'
import trace from '../fixtures/b44e39d6.jsonl?raw'
import { logLine } from './log'
import { parseTrace, traceToEvents } from './replay'

const usage = { input_tokens: 1, output_tokens: 0, cost_usd: 0.01, cache_read_tokens: 0 }
const claim = (id: string, sq: string) => ({ id, text: id, evidence_ids: [], sub_question_id: sq })
const verdict = (id: string, label: Label = 'SUPPORTED'): Verdict =>
  ({ claim_id: id, label, confidence: 1, quote: '', evidence_id: null, reason: '' })
const sentence = (label: Label): SentenceVerdict => ({ sentence_index: 0, text: '', label, evidence_id: null, quote: '' })

const start: RunEvent = { type: 'start', run_id: 'r', topic: 'coral', mode: 'topic', resumed: false }
const plan: RunEvent = {
  type: 'node',
  ts: '',
  node: 'plan',
  round: 0,
  sub_questions: [
    { id: 'q1', text: 'one' },
    { id: 'q2', text: 'two' },
  ],
}
const research = (claims: Record<string, ReturnType<typeof claim> | null>): RunEvent => ({
  type: 'node',
  ts: '',
  node: 'research',
  claims,
  evidence: { e1: 'https://x' },
  usage,
})
const tool = (sq: string, calls: number): RunEvent => ({
  type: 'progress',
  node: 'research',
  kind: 'tool',
  message: `${sq}: fetched x (${calls}/8 tool calls)`,
  sub_question_id: sq,
  round: 0,
  tool: 'fetch_page',
  args: {},
  ok: true,
  calls,
  budget: 8,
  pages_fetched: calls,
})

const states = (p: Pipeline) => Object.fromEntries(Object.entries(p.stages).map(([k, s]) => [k, s.state]))

describe('derivePipeline', () => {
  it('starts with plan running', () => {
    const p = derivePipeline([start])
    expect(p.status).toBe('running')
    expect(p.stages.plan.state).toBe('active')
    expect(p.stages.research.state).toBe('pending')
  })

  it('fans research out to one lane per sub-question and tracks tool calls', () => {
    const p = derivePipeline([start, plan, tool('q2', 3)])
    expect(p.stages.plan).toMatchObject({ state: 'done', detail: '2 sub-questions' })
    expect(p.stages.research.state).toBe('active')
    expect(p.lanes.map((l) => [l.id, l.text, l.state])).toEqual([
      ['q1', 'one', 'active'],
      ['q2', 'two', 'active'],
    ])
    expect(p.lanes[1]).toMatchObject({ calls: 3, budget: 8, pagesFetched: 3 })
  })

  it('moves on to the critic only once every branch is back', () => {
    const one = [start, plan, research({ c1: claim('c1', 'q1') })]
    expect(derivePipeline(one).stages.research.state).toBe('active')
    expect(derivePipeline(one).lanes[0]).toMatchObject({ state: 'done', claims: 1, pages: 1 })

    const p = derivePipeline([...one, research({ c2: claim('c2', 'q2') })])
    expect(states(p)).toMatchObject({ research: 'done', critique: 'active' })
  })

  it('shows a revision round as the loop back into research for the failing sub-questions only', () => {
    const p = derivePipeline([
      start,
      plan,
      research({ c1: claim('c1', 'q1') }),
      research({ c2: claim('c2', 'q2') }),
      { type: 'node', ts: '', node: 'critique', verdicts: { c1: verdict('c1'), c2: verdict('c2', 'UNSUPPORTED') } },
      {
        type: 'node',
        ts: '',
        node: 'ground_check',
        round: 1,
        verdicts: { c2: null },
        revision_requests: [{ round: 1, sub_question_id: 'q2', claim_ids: ['c2'], missing: '' }],
      },
    ])
    expect(p.looping).toBe('revision')
    expect(p.round).toBe(1)
    expect(p.revisions).toEqual([{ round: 1, subQuestionIds: ['q2'], claims: 1 }])
    expect(p.stages.critique.detail).toBe('flagged 1 of 2 claims')
    expect(p.stages.research).toMatchObject({ state: 'active', entered: 2 })
    expect(p.lanes.map((l) => [l.id, l.state, l.round])).toEqual([
      ['q1', 'done', 0],
      ['q2', 'active', 1],
    ])
  })

  it('places a revision branch whose claims were all dropped by the request it answered', () => {
    const p = derivePipeline([
      start,
      plan,
      research({ c1: claim('c1', 'q1') }),
      research({ c2: claim('c2', 'q2') }),
      { type: 'node', ts: '', node: 'critique', verdicts: {} },
      {
        type: 'node',
        ts: '',
        node: 'ground_check',
        round: 1,
        revision_requests: [{ round: 1, sub_question_id: 'q2', claim_ids: ['c2'], missing: '' }],
      },
      research({ c2: null }),
    ])
    expect(p.lanes[1]).toMatchObject({ id: 'q2', state: 'done', claims: 0 })
    expect(p.looping).toBeNull()
    expect(p.stages.critique).toMatchObject({ state: 'active', entered: 2 })
  })

  it('loops audit back to write while sentences fail and attempts remain', () => {
    const upToWrite: RunEvent[] = [
      start,
      plan,
      research({}),
      research({}),
      { type: 'node', ts: '', node: 'critique', verdicts: {} },
      { type: 'node', ts: '', node: 'ground_check', revision_requests: [] },
      { type: 'node', ts: '', node: 'write', write_attempts: 1 },
    ]
    const failing: RunEvent = {
      type: 'node',
      ts: '',
      node: 'audit',
      sentence_verdicts: [sentence('SUPPORTED'), sentence('UNSUPPORTED')],
    }
    const p = derivePipeline([...upToWrite, failing])
    expect(p.looping).toBe('rewrite')
    expect(p.stages.write).toMatchObject({ state: 'active', entered: 2 })
    expect(p.stages.audit.detail).toBe('1 of 2 sentences supported')

    // out of attempts: finalize even though a sentence still fails
    const last = derivePipeline([...upToWrite, failing, { type: 'node', ts: '', node: 'write', write_attempts: 2 }, failing])
    expect(states(last)).toMatchObject({ write: 'done', audit: 'done', finalize: 'active' })
  })

  it('picks up a stream resumed mid-research without counting stages twice', () => {
    const resumed: RunEvent = { type: 'start', run_id: 'r', topic: null, mode: 'topic', resumed: true }
    const mid = derivePipeline([resumed, research({ c1: claim('c1', 'q1') }), research({ c2: claim('c2', 'q2') })])
    expect(states(mid)).toMatchObject({ plan: 'done', research: 'active', critique: 'pending' })
    expect(mid.lanes.map((l) => [l.id, l.state])).toEqual([
      ['q1', 'done'],
      ['q2', 'done'],
    ])

    const after = derivePipeline([
      resumed,
      research({ c1: claim('c1', 'q1') }),
      { type: 'progress', node: 'critique', kind: 'start', message: 'judging 2 claims', claims: 2 },
      { type: 'node', ts: '', node: 'critique', verdicts: {} },
    ])
    expect(states(after)).toMatchObject({ plan: 'done', research: 'done', critique: 'done', ground_check: 'active' })
    expect(after.stages.critique.entered).toBe(1)
  })

  it('pauses at review, then replays past it to the writer', () => {
    const before: RunEvent[] = [
      start,
      plan,
      research({ c1: claim('c1', 'q1') }),
      research({ c2: claim('c2', 'q2') }),
      { type: 'node', ts: '', node: 'critique', verdicts: { c1: verdict('c1', 'PARTIAL'), c2: verdict('c2', 'PARTIAL') } },
      { type: 'node', ts: '', node: 'ground_check', revision_requests: [] },
    ]
    const paused = derivePipeline([...before, { type: 'review', run_id: 'r' }])
    expect(paused.status).toBe('review')
    expect(states(paused)).toMatchObject({ ground_check: 'done', review: 'active', write: 'pending' })

    const reviewed: RunEvent = { type: 'node', ts: '', node: 'review', verdicts: { c1: verdict('c1'), c2: verdict('c2', 'UNSUPPORTED') } }
    const after = derivePipeline([...before, reviewed])
    expect(after.stages.review).toMatchObject({ state: 'done', entered: 1, detail: '1 approved, 1 rejected' })
    expect(after.stages.write).toMatchObject({ state: 'active', entered: 1 })

    // answered after a server restart: the stream starts at the review
    const resumed = derivePipeline([{ ...start, topic: null, resumed: true } as RunEvent, reviewed])
    expect(states(resumed)).toMatchObject({ ground_check: 'done', review: 'done', write: 'active' })
  })

  it('marks whatever was running as failed on an error', () => {
    const p = derivePipeline([
      start,
      plan,
      tool('q1', 2),
      { type: 'error', run_id: 'r', message: 'ResearchFailed: no findings', resumable: true },
    ])
    expect(p.status).toBe('failed')
    expect(p.error).toBe('ResearchFailed: no findings')
    expect(p.stages.research.state).toBe('failed')
    expect(p.lanes.map((l) => l.state)).toEqual(['failed', 'failed'])
  })
})

describe('a real run replayed from its trace (b44e39d6)', () => {
  const records = parseTrace(trace)
  const events = traceToEvents('b44e39d6', 'the Great Barrier Reef bleaching', records).map((t) => t.event)
  const p = derivePipeline(events)

  it('ends with every stage done', () => {
    expect(p.status).toBe('done')
    const { review, ...rest } = states(p)
    expect(Object.values(rest)).toEqual(Array(7).fill('done'))
    expect(review).toBe('pending') // nothing was reviewed: the view leaves the stage out
  })

  it('shows its revision round and its rewrite', () => {
    expect(p.revisions).toEqual([{ round: 1, subQuestionIds: ['q2', 'q3', 'q5'], claims: 8 }])
    expect(p.stages.research.entered).toBe(2)
    expect(p.stages.write.entered).toBe(2)
    expect(p.lanes.map((l) => [l.id, l.round])).toEqual([
      ['q1', 0],
      ['q2', 1],
      ['q3', 1],
      ['q4', 0],
      ['q5', 1],
    ])
    // q2's revision dropped both its claims and found none: placed via its revision request
    expect(p.lanes[1]).toMatchObject({ state: 'done', claims: 0, pages: 0 })
  })

  it('logs the revision round', () => {
    const lines = events.map(logLine).filter((l) => l?.tone === 'loop')
    expect(lines.map((l) => l?.text)).toEqual(['round 1: 8 claims failed, re-researching q2, q3, q5'])
  })
})
