// Folds a run's events into what the live pipeline view draws. Pure, so the view can
// re-derive on every event, and the same code serves live runs and replays.
//
// Node events only say when a node *finished*, so "what is running now" is inferred from
// the graph's routing (graph/builder.py): plan -> research fan-out -> critique ->
// ground_check -> (research again | review | write) -> audit -> (write again | finalize).
import type { NodeEvent, NodeName, RunEvent } from '../api/types'

export const STAGES: NodeName[] = ['plan', 'research', 'critique', 'ground_check', 'review', 'write', 'audit', 'finalize']
export const MAX_WRITE_ATTEMPTS = 2 // graph/builder.py: write -> audit cycles before finalizing anyway

export type StageState = 'pending' | 'active' | 'done' | 'failed'

export interface Stage {
  state: StageState
  entered: number // times this stage started: research once per round, write once per attempt
  detail: string | null
}

export interface Lane {
  id: string
  text: string
  state: StageState
  round: number // the latest round this sub-question was researched in
  calls: number
  budget: number | null
  pagesFetched: number
  claims: number | null
  pages: number | null
  message: string | null // latest progress line
}

export interface Revision {
  round: number
  subQuestionIds: string[]
  claims: number
}

export interface Pipeline {
  status: 'idle' | 'running' | 'review' | 'done' | 'failed'
  stages: Record<NodeName, Stage>
  lanes: Lane[]
  round: number
  revisions: Revision[]
  writeAttempts: number
  /** A loop-back edge being taken right now: re-research after ground_check, or a rewrite after audit. */
  looping: 'revision' | 'rewrite' | null
  topic: string | null
  error: string | null
}

export function derivePipeline(events: RunEvent[]): Pipeline {
  const stages = Object.fromEntries(STAGES.map((s) => [s, { state: 'pending', entered: 0, detail: null }])) as Record<
    NodeName,
    Stage
  >
  const lanes = new Map<string, Lane>()
  const owner = new Map<string, string>() // claim id -> sub-question id, to place removed (null) claims
  const p: Pipeline = {
    status: 'idle',
    stages,
    lanes: [],
    round: 0,
    revisions: [],
    writeAttempts: 0,
    looping: null,
    topic: null,
    error: null,
  }
  let expected = 0 // research tasks in the current round
  let received = 0
  let resumed = false // the stream starts mid-run, from the last checkpoint

  const enter = (name: NodeName) => {
    stages[name].state = 'active'
    stages[name].entered += 1
  }
  const finish = (name: NodeName, detail?: string | null) => {
    stages[name].state = 'done'
    if (detail !== undefined) stages[name].detail = detail
  }
  const lane = (id: string): Lane => {
    let l = lanes.get(id)
    if (!l) {
      // a resumed stream has no plan event: lanes appear as their work does
      l = { id, text: '', state: 'pending', round: p.round, calls: 0, budget: null, pagesFetched: 0, claims: null, pages: null, message: null }
      lanes.set(id, l)
    }
    return l
  }
  const startResearch = (ids: string[]) => {
    enter('research')
    expected = ids.length
    received = 0
    for (const id of ids) {
      Object.assign(lane(id), { state: 'active', round: p.round, calls: 0, pagesFetched: 0, claims: null, pages: null, message: null })
    }
  }

  for (const ev of events) {
    switch (ev.type) {
      case 'start':
        p.status = 'running'
        p.topic = ev.topic ?? p.topic
        resumed = ev.resumed
        if (!resumed) enter('plan')
        break

      case 'progress':
        if (ev.node === 'research') {
          const l = lane(ev.sub_question_id)
          l.message = ev.message
          if (ev.kind === 'tool') {
            Object.assign(l, { state: 'active', calls: ev.calls, budget: ev.budget, pagesFetched: ev.pages_fetched })
          } else {
            Object.assign(l, { state: 'done', claims: ev.claims, pages: ev.pages })
          }
        } else if (ev.node === 'critique') {
          if (stages.critique.state !== 'active') enter('critique')
          if (stages.research.state === 'active') finish('research') // only after a resume mid-research
          stages.critique.detail = ev.kind === 'start' ? `judging ${ev.claims} claims` : `flagged ${ev.flagged}`
        } else if (ev.node === 'ground_check') {
          if (ev.kind === 'downgraded') stages.ground_check.detail = `${ev.claim_ids.length} quotes not on their pages`
        }
        break

      case 'node':
        onNode(ev)
        break

      case 'review':
        // ground_check's own event doesn't say a review comes next, so write was assumed
        p.status = 'review'
        for (const s of STAGES.slice(0, STAGES.indexOf('review'))) stages[s].state = 'done'
        Object.assign(stages.write, { state: 'pending', entered: 0 })
        enter('review')
        stages.review.detail = 'waiting for you'
        break

      case 'done':
        p.status = 'done'
        p.looping = null
        for (const s of STAGES) if (stages[s].state === 'active') stages[s].state = 'done'
        break

      case 'error':
        p.status = 'failed'
        p.error = ev.message
        p.looping = null
        for (const s of STAGES) if (stages[s].state === 'active') stages[s].state = 'failed'
        for (const l of lanes.values()) if (l.state === 'active') l.state = 'failed'
        break
    }
  }

  function onNode(ev: NodeEvent) {
    if (resumed) {
      // whatever ran before the resume isn't in this stream, but stages before this one did run
      for (const s of STAGES.slice(0, STAGES.indexOf(ev.node))) if (stages[s].state !== 'failed') stages[s].state = 'done'
    }
    switch (ev.node) {
      case 'plan': {
        const qs = ev.sub_questions ?? []
        finish('plan', `${qs.length} sub-questions`)
        for (const q of qs) lane(q.id).text = q.text
        p.round = ev.round ?? 0
        startResearch(qs.map((q) => q.id))
        break
      }

      case 'research': {
        received += 1
        // which sub-question: its claims say so, or, when every claim it was asked to fix
        // was dropped and nothing replaced them, the revision request did
        const claims = Object.entries(ev.claims ?? {})
        const id = claims.find(([, c]) => c)?.[1]?.sub_question_id ?? owner.get(claims[0]?.[0] ?? '')
        if (id) {
          const l = lane(id)
          if (l.state !== 'done') {
            const found = claims.filter(([, c]) => c).length
            Object.assign(l, { state: 'done', claims: found, pages: Object.keys(ev.evidence ?? {}).length })
          }
        }
        for (const [cid, c] of claims) if (c) owner.set(cid, c.sub_question_id)
        if (expected === 0) {
          // resumed mid-research: how many branches are left is unknown, so wait for the critic
          if (stages.research.state !== 'active') enter('research')
        } else if (received >= expected) {
          for (const l of lanes.values()) if (l.state === 'active') l.state = 'done'
          finish('research', null)
          p.looping = null
          enter('critique')
        }
        break
      }

      case 'critique': {
        const verdicts = Object.values(ev.verdicts ?? {}).filter((v) => v !== null)
        const flagged = verdicts.filter((v) => v.label !== 'SUPPORTED').length
        finish('critique', `flagged ${flagged} of ${verdicts.length} claims`)
        enter('ground_check')
        break
      }

      case 'ground_check': {
        const requests = ev.revision_requests ?? []
        if (requests.length === 0) {
          finish('ground_check', 'passed')
          enter('write')
          break
        }
        const claims = requests.reduce((n, r) => n + r.claim_ids.length, 0)
        for (const r of requests) for (const cid of r.claim_ids) owner.set(cid, r.sub_question_id)
        p.round = ev.round ?? p.round + 1
        const ids = requests.map((r) => r.sub_question_id)
        p.revisions.push({ round: p.round, subQuestionIds: ids, claims })
        finish('ground_check', `${claims} claims failed`)
        p.looping = 'revision'
        startResearch(ids)
        break
      }

      case 'review': {
        const labels = Object.values(ev.verdicts ?? {}).map((v) => v?.label)
        const approved = labels.filter((l) => l === 'SUPPORTED').length
        stages.review.entered = 1
        finish('review', `${approved} approved, ${labels.length - approved} rejected`)
        if (stages.write.state !== 'active') enter('write') // already assumed, unless resumed at the review
        break
      }

      case 'write':
        p.writeAttempts = ev.write_attempts ?? p.writeAttempts + 1
        p.looping = null
        finish('write', p.writeAttempts > 1 ? `attempt ${p.writeAttempts}` : null)
        enter('audit')
        break

      case 'audit': {
        const sv = ev.sentence_verdicts ?? []
        const supported = sv.filter((s) => s.label === 'SUPPORTED').length
        finish('audit', `${supported} of ${sv.length} sentences supported`)
        if (supported < sv.length && p.writeAttempts < MAX_WRITE_ATTEMPTS) {
          p.looping = 'rewrite'
          enter('write')
        } else {
          enter('finalize')
        }
        break
      }

      case 'finalize': {
        const n = ev.unverified_claim_ids?.length ?? 0
        finish('finalize', n ? `${n} claims unverified` : 'all claims verified')
        break
      }
    }
  }

  p.lanes = [...lanes.values()]
  return p
}
