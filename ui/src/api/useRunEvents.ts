import { useEffect, useReducer } from 'react'

import { eventsUrl, getRun } from './client'
import { EVENT_TYPES, type RunEvent, type RunStatus, type RunView } from './types'

export type StreamStatus = 'idle' | 'connecting' | 'live' | 'reconnecting' | RunStatus

export interface RunStream {
  /** Every event so far, in order. Reconnects resume after the last one seen, so no duplicates. */
  events: RunEvent[]
  status: StreamStatus
  /** The full run (report, evidence texts, verdicts), fetched once the stream ends. */
  run: RunView | null
  error: string | null
}

type Action =
  | { type: 'reset'; status: StreamStatus }
  | { type: 'event'; event: RunEvent }
  | { type: 'status'; status: StreamStatus; error?: string | null }
  | { type: 'run'; run: RunView }

const initial: RunStream = { events: [], status: 'idle', run: null, error: null }

function reducer(state: RunStream, action: Action): RunStream {
  switch (action.type) {
    case 'reset':
      return { ...initial, status: action.status }
    case 'event':
      return { ...state, events: [...state.events, action.event], status: 'live' }
    case 'status':
      return { ...state, status: action.status, error: action.error ?? state.error }
    case 'run':
      return { ...state, run: action.run, status: action.run.status, error: action.run.error ?? state.error }
  }
}

/**
 * Follow a run's SSE stream until it finishes or pauses for review, then fetch the full run.
 *
 * A run with no live events on this server (started by the CLI or before a restart)
 * gets a 404 on the stream; the hook then falls back to GET /runs/{id}, so it can
 * open any run in the checkpoint store. Bump `attempt` to follow the same run again
 * after resuming it (the server starts a fresh event log for the resumed part) or after
 * reviewing it (the log replays, then carries on).
 */
export function useRunEvents(runId: string | null, attempt = 0): RunStream {
  const [state, dispatch] = useReducer(reducer, initial)

  useEffect(() => {
    dispatch({ type: 'reset', status: runId ? 'connecting' : 'idle' })
    if (!runId) return

    let closed = false // we closed the stream: ignore its error events
    let cancelled = false // runId changed or unmounted: drop late results
    const source = new EventSource(eventsUrl(runId))
    const finish = async () => {
      closed = true
      source.close() // else EventSource reconnects once the server ends the stream
      try {
        const run = await getRun(runId)
        if (!cancelled) dispatch({ type: 'run', run })
      } catch (e) {
        if (!cancelled) dispatch({ type: 'status', status: 'failed', error: String(e instanceof Error ? e.message : e) })
      }
    }

    for (const type of EVENT_TYPES) {
      source.addEventListener(type, (e) => {
        // the server's `event: error` and EventSource's own connection error share a name;
        // only the server's carries data
        if (!(e instanceof MessageEvent) || !e.data) return
        const event = JSON.parse(e.data) as RunEvent
        dispatch({ type: 'event', event })
        if (event.type === 'error') dispatch({ type: 'status', status: 'failed', error: event.message })
        if (event.type === 'done' || event.type === 'error' || event.type === 'review') void finish()
      })
    }
    source.addEventListener('error', (e) => {
      if (closed || (e instanceof MessageEvent && e.data)) return
      if (source.readyState === EventSource.CONNECTING) {
        // dropped connection: the browser retries with Last-Event-ID on its own
        dispatch({ type: 'status', status: 'reconnecting' })
      } else {
        // refused (404: no live events for this run here): read its state instead
        void finish()
      }
    })

    return () => {
      cancelled = closed = true
      source.close()
    }
  }, [runId, attempt])

  return state
}
