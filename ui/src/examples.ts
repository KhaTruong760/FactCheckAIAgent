// Saved runs shipped with the UI (ui/public/examples, written by `python -m api.export_examples`).
// They replay through the same views as a live run, with no API and no cost.
import { useEffect, useState } from 'react'

import type { Mode, RunView } from './api/types'
import { traceToEvents, type TimedEvent, type TraceRecord } from './pipeline/replay'

export interface ExampleCard {
  id: string
  topic: string
  mode: Mode
  title: string
  rounds: number
  sentences: number
  supported: number
  cost_usd: number
  elapsed_s: number | null
}

export interface Example {
  run: RunView
  timed: TimedEvent[]
}

const url = (file: string) => `${import.meta.env.BASE_URL}examples/${file}`

export async function loadExampleIndex(): Promise<ExampleCard[]> {
  const res = await fetch(url('index.json'))
  if (!res.ok) throw new Error(`No examples (${res.status})`)
  return res.json()
}

export async function loadExample(id: string): Promise<Example> {
  const res = await fetch(url(`${encodeURIComponent(id)}.json`))
  if (!res.ok) throw new Error(res.status === 404 ? `There's no example called ${id}.` : `Couldn't load the example (${res.status})`)
  const { run, trace } = (await res.json()) as { run: RunView; trace: TraceRecord[] }
  return { run, timed: traceToEvents(run.run_id, run.topic ?? '', trace, run.mode) }
}

/** The result of `load`, run again whenever `key` changes. */
export function useLoad<T>(load: () => Promise<T>, key: string) {
  const [state, setState] = useState<{ key: string; data?: T; error?: string }>({ key: '' })
  useEffect(() => {
    let current = true
    load().then(
      (data) => current && setState({ key, data }),
      (e: unknown) => current && setState({ key, error: e instanceof Error ? e.message : String(e) }),
    )
    return () => {
      current = false
    }
    // `load` is a fresh closure every render; `key` says when it means something new
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
  return state.key === key ? state : { key }
}
