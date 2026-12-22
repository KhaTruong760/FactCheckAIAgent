import { useLayoutEffect, useMemo, useRef } from 'react'

import type { RunEvent } from '../api/types'
import { STAGE_LABELS, logLine, type LogLine } from './log'

/** Scrolling log of the run's events. Follows new lines unless the reader has scrolled up. */
export function EventLog({ events }: { events: RunEvent[] }) {
  const lines = useMemo(() => events.map(logLine).filter((l): l is LogLine => l !== null), [events])
  const box = useRef<HTMLOListElement>(null)
  const follow = useRef(true)

  useLayoutEffect(() => {
    if (follow.current && box.current) box.current.scrollTop = box.current.scrollHeight
  }, [lines.length])

  const onScroll = () => {
    const el = box.current
    if (el) follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24
  }

  return (
    <ol className="event-log" ref={box} onScroll={onScroll} role="log" aria-label="Event log">
      {lines.map((l, i) => (
        <li key={i} data-tone={l.tone} data-node={l.node ?? 'run'}>
          <span className="log-node">{l.node ? STAGE_LABELS[l.node] : 'Run'}</span>
          <span className="log-text">{l.text}</span>
        </li>
      ))}
    </ol>
  )
}
