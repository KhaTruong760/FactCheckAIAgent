// One line per event for the event log under the pipeline view.
import type { NodeName, RunEvent } from '../api/types'

export interface LogLine {
  node: NodeName | null // colors the line; null for run-level lines
  text: string
  tone: 'info' | 'done' | 'loop' | 'error'
}

export const STAGE_LABELS: Record<NodeName, string> = {
  plan: 'Plan',
  research: 'Research',
  critique: 'Critic',
  ground_check: 'Ground check',
  review: 'Review',
  write: 'Write',
  audit: 'Audit',
  finalize: 'Finalize',
}

export function logLine(ev: RunEvent): LogLine | null {
  switch (ev.type) {
    case 'start':
      return { node: null, text: ev.resumed ? 'Resumed from the last checkpoint' : `Started: ${ev.topic}`, tone: 'info' }
    case 'progress':
      return { node: ev.node, text: ev.message, tone: ev.node === 'ground_check' && ev.kind === 'revise' ? 'loop' : 'info' }
    case 'node':
      // research branches report their own "done" progress line; one per branch would repeat it
      if (ev.node === 'research') return null
      return { node: ev.node, text: `${STAGE_LABELS[ev.node]} finished`, tone: 'done' }
    case 'review':
      return { node: 'review', text: 'Paused: waiting for a person to review claims', tone: 'loop' }
    case 'done':
      return { node: null, text: `Done in ${ev.elapsed_s.toFixed(0)} s, $${ev.usage.total.cost_usd.toFixed(2)}`, tone: 'done' }
    case 'error':
      return { node: null, text: ev.message, tone: 'error' }
  }
}
