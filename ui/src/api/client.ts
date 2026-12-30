// HTTP calls to api/server.py. The base URL comes from VITE_API_URL (see ui/.env.example).
import type { Decision, RunRequest, RunView } from './types'

export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(API_URL + path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) throw new ApiError(res.status, await errorDetail(res))
  return res.json() as Promise<T>
}

/** FastAPI's `detail`: a string for HTTPException, a list of field errors for a 422. */
async function errorDetail(res: Response): Promise<string> {
  try {
    const { detail } = await res.json()
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0]?.msg) return detail.map((d: { msg: string }) => d.msg).join('; ')
  } catch {
    // not JSON (a proxy error page, say)
  }
  return `${res.status} ${res.statusText}`
}

const runPath = (runId: string) => `/runs/${encodeURIComponent(runId)}`

/** 201 with the new run's id; 429 when the server is at its run limit, 503 when it lacks API keys. */
export const createRun = (req: RunRequest) =>
  request<{ run_id: string }>('/runs', { method: 'POST', body: JSON.stringify(req) })

/** Status and state of any run in the checkpoint store, live or not. */
export const getRun = (runId: string) => request<RunView>(runPath(runId))

/** Continue a failed or interrupted run from its last checkpoint; its events stream again. */
export const resumeRun = (runId: string) =>
  request<{ run_id: string }>(`${runPath(runId)}/resume`, { method: 'POST' })

/** Answer a run paused for review, which then continues; its stream replays from the start. 409 if already answered. */
export const reviewRun = (runId: string, decisions: Record<string, Decision>) =>
  request<{ run_id: string }>(`${runPath(runId)}/review`, { method: 'POST', body: JSON.stringify({ decisions }) })

export const eventsUrl = (runId: string) => `${API_URL}${runPath(runId)}/events`
