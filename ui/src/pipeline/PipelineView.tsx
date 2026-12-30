// The live pipeline view: one card per graph node, research fanned out into one lane
// per sub-question, and the two loop-back edges (revision round, rewrite) under them.
import { Fragment } from 'react'

import type { NodeName } from '../api/types'
import { STAGES, type Lane, type Pipeline, type Stage } from './derive'
import { STAGE_LABELS } from './log'
import './pipeline.css'

export function PipelineView({ pipeline: p }: { pipeline: Pipeline }) {
  // most runs have nothing to review, and older ones had no such step: only show it when it's used
  const reviewed = p.stages.review.entered > 0
  return (
    <section className="pipeline" aria-label="Pipeline progress" data-reviewed={reviewed || undefined}>
      {STAGES.filter((s) => s !== 'review' || reviewed).map((name, i) => (
        <Fragment key={name}>
          {i > 0 && (
            <span className="arrow" aria-hidden>
              →
            </span>
          )}
          {name === 'research' ? (
            <ResearchStage pipeline={p} />
          ) : (
            <StageCard name={name} stage={p.stages[name]} />
          )}
        </Fragment>
      ))}
      <RevisionLoop pipeline={p} />
      <RewriteLoop pipeline={p} />
    </section>
  )
}

function StageHead({ name, stage }: { name: NodeName; stage: Stage }) {
  return (
    <div className="stage-head">
      <span className="dot" aria-hidden />
      <span className="stage-name">{STAGE_LABELS[name]}</span>
      {stage.entered > 1 && (
        <span className="badge" title={`ran ${stage.entered} times`}>
          ×{stage.entered}
        </span>
      )}
      <span className="sr-only">: {stage.state}</span>
    </div>
  )
}

function StageCard({ name, stage }: { name: NodeName; stage: Stage }) {
  return (
    <div className={`stage stage-${name}`} data-state={stage.state}>
      <StageHead name={name} stage={stage} />
      {stage.detail && <p className="stage-detail">{stage.detail}</p>}
    </div>
  )
}

function ResearchStage({ pipeline: p }: { pipeline: Pipeline }) {
  const stage = p.stages.research
  const parallel = p.lanes.filter((l) => l.state === 'active').length
  return (
    <div className="stage stage-research" data-state={stage.state}>
      <StageHead name="research" stage={stage} />
      {stage.state === 'active' && parallel > 1 && <p className="stage-detail">{parallel} sub-questions in parallel</p>}
      <ol className="lanes">
        {p.lanes.map((l) => (
          <LaneCard key={l.id} lane={l} idle={stage.state === 'active' && l.round < p.round} />
        ))}
      </ol>
    </div>
  )
}

function LaneCard({ lane: l, idle }: { lane: Lane; idle: boolean }) {
  return (
    <li className="lane" data-state={l.state} data-idle={idle || undefined}>
      <div className="lane-head">
        <code>{l.id}</code>
        {l.round > 0 && <span className="badge badge-loop">round {l.round}</span>}
        <span className="lane-status">{laneStatus(l)}</span>
      </div>
      {l.text && (
        <p className="lane-text" title={l.text}>
          {l.text}
        </p>
      )}
      {l.state === 'active' && l.budget !== null && (
        <div className="meter" aria-hidden>
          <span style={{ width: `${Math.min(100, (100 * l.calls) / l.budget)}%` }} />
        </div>
      )}
    </li>
  )
}

function laneStatus(l: Lane): string {
  switch (l.state) {
    case 'pending':
      return 'waiting'
    case 'failed':
      return 'failed'
    case 'active':
      return l.budget === null ? 'researching…' : `${l.calls}/${l.budget} tool calls · ${plural(l.pagesFetched, 'page')}`
    case 'done':
      return `${plural(l.claims ?? 0, 'claim')} · ${plural(l.pages ?? 0, 'page')}`
  }
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

function RevisionLoop({ pipeline: p }: { pipeline: Pipeline }) {
  const last = p.revisions.at(-1)
  const active = p.looping === 'revision' || (p.stages.research.state === 'active' && p.round > 0)
  let label = 'revision loop: claims that fail the critic are researched again'
  if (active && last) label = `round ${last.round}: ${last.claims} claims failed, re-researching ${last.subQuestionIds.join(', ')}`
  else if (p.revisions.length) label = `${p.revisions.length} revision round${p.revisions.length > 1 ? 's' : ''}`
  return <Loop kind="revision" active={active} used={p.revisions.length > 0} label={label} />
}

function RewriteLoop({ pipeline: p }: { pipeline: Pipeline }) {
  const active = p.looping === 'rewrite'
  const rewrites = Math.max(0, p.stages.write.entered - 1)
  let label = 'rewrite: sentences that fail the audit'
  if (active) label = 'rewriting sentences that failed the audit'
  else if (rewrites) label = `rewrote ${rewrites === 1 ? 'once' : `${rewrites} times`}`
  return <Loop kind="rewrite" active={active} used={rewrites > 0} label={label} />
}

function Loop({ kind, active, used, label }: { kind: string; active: boolean; used: boolean; label: string }) {
  return (
    <div className={`loop loop-${kind}`} data-active={active || undefined} data-used={used || undefined}>
      <span className="loop-arrow" aria-hidden>
        ↑
      </span>
      <span className="loop-label">{label}</span>
    </div>
  )
}
