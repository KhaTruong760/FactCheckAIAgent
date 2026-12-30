import type { ReactNode } from 'react'

import type { Mode } from '../api/types'
import { Link } from '../Link'

export type Tone = 'active' | 'done' | 'failed' | 'waiting' | 'muted'

/** The title strip of a run page: what's being checked, its status, and page actions. */
export function RunHeader(props: {
  topic: string | null
  mode: Mode | null
  status: string
  tone: Tone
  badge?: string
  children?: ReactNode
}) {
  return (
    <header className="run-header">
      <Link to={{ page: 'home' }} className="back">
        ← New check
      </Link>
      <div className="run-title">
        <h1>{props.topic ? (props.mode === 'claim' ? `“${props.topic}”` : props.topic) : 'Loading…'}</h1>
        <div className="run-meta">
          {props.badge && <span className="badge-pill">{props.badge}</span>}
          {props.mode && <span className="badge-pill">{props.mode === 'claim' ? 'Claim' : 'Topic'}</span>}
          <span className="status-pill" data-tone={props.tone} role="status">
            {props.status}
          </span>
        </div>
      </div>
      {props.children && <div className="run-actions">{props.children}</div>}
    </header>
  )
}
