// Wire types for api/server.py. Mirrors schemas.py and graph/state.py: keep them in step.

export type Label = 'SUPPORTED' | 'PARTIAL' | 'UNSUPPORTED' | 'CONTRADICTED'
export type Rating = 'TRUE' | 'FALSE' | 'MIXED' | 'DISPUTED' | 'NOT_ENOUGH_EVIDENCE'
export type Mode = 'topic' | 'claim'
export type NodeName = 'plan' | 'research' | 'critique' | 'ground_check' | 'review' | 'write' | 'audit' | 'finalize'

export interface SubQuestion {
  id: string
  text: string
}

export interface Evidence {
  id: string
  url: string
  title: string
  published_at: string | null // ISO date
  retrieved_at: string // ISO datetime
  text: string
  domain_score: number
}

export interface Claim {
  id: string
  text: string
  evidence_ids: string[]
  sub_question_id: string
}

export interface Verdict {
  claim_id: string
  label: Label
  confidence: number
  quote: string
  evidence_id: string | null
  reason: string
}

export interface RevisionRequest {
  round: number
  sub_question_id: string
  claim_ids: string[]
  missing: string
}

export interface SentenceVerdict {
  sentence_index: number
  text: string
  label: Label
  evidence_id: string | null
  quote: string
}

export interface Report {
  title: string
  markdown: string
  claim_ids: string[]
  rating: Rating | null // null in topic mode
}

export interface Usage {
  input_tokens: number
  output_tokens: number
  cost_usd: number
  cache_read_tokens: number
}

// --- POST /runs ---

export interface RunRequest {
  topic: string
  mode?: Mode
  max_rounds?: number // 0-3
  max_sub_questions?: number // 1-8
}

// --- POST /runs/{id}/review ---

export type Decision = 'approve' | 'reject'

// --- GET /runs/{id} ---

/** review: paused until someone approves or rejects its PARTIAL claims */
export type RunStatus = 'running' | 'review' | 'done' | 'failed' | 'interrupted'

export interface RunView {
  run_id: string
  status: RunStatus
  error: string | null
  topic: string | null
  mode: Mode
  elapsed_s: number | null
  round: number
  sub_questions: SubQuestion[]
  report: Report | null
  markdown: string | null
  claims: Record<string, Claim>
  evidence: Record<string, Evidence>
  verdicts: Record<string, Verdict>
  sentence_verdicts: SentenceVerdict[]
  unverified_claim_ids: string[]
  review_claim_ids?: string[] // what a run in review asks about; absent in older saved examples
  // by_node is null for runs this server process didn't start
  usage: { by_node: Record<string, Usage> | null; total: Usage }
}

// --- GET /runs/{id}/events (SSE; the event name is the `type` field) ---

export interface StartEvent {
  type: 'start'
  run_id: string
  topic: string | null // null when resumed
  mode: Mode
  resumed: boolean
}

/** A node finished. Carries the node's partial state update, as in runs/<id>.jsonl:
 * evidence is id -> URL only, and a null claim or verdict means it was removed. */
export interface NodeEvent {
  type: 'node'
  ts: string
  node: NodeName
  sub_questions?: SubQuestion[]
  evidence?: Record<string, string | null>
  claims?: Record<string, Claim | null>
  verdicts?: Record<string, Verdict | null>
  round?: number
  revision_requests?: RevisionRequest[]
  report?: Report
  write_attempts?: number
  sentence_verdicts?: SentenceVerdict[]
  unverified_claim_ids?: string[]
  usage?: Usage
}

// Progress events from graph/progress.py emit(): `message` is a ready-made log line.
interface ProgressBase {
  type: 'progress'
  message: string
}

export type ProgressEvent = ProgressBase &
  (
    | {
        node: 'research'
        kind: 'tool'
        sub_question_id: string
        round: number
        tool: string
        args: Record<string, unknown>
        ok: boolean
        calls: number
        budget: number
        pages_fetched: number
      }
    | { node: 'research'; kind: 'done'; sub_question_id: string; round: number; claims: number; pages: number }
    | { node: 'critique'; kind: 'start'; claims: number }
    | { node: 'critique'; kind: 'done'; labels: Partial<Record<Label, number>>; flagged: number }
    | { node: 'ground_check'; kind: 'downgraded'; claim_ids: string[] }
    | { node: 'ground_check'; kind: 'pass'; round: number }
    | { node: 'ground_check'; kind: 'revise'; round: number; sub_question_ids: string[]; claims: number }
    | { node: 'review'; kind: 'done'; approved: number; rejected: number; undecided: number }
  )

export interface DoneEvent {
  type: 'done'
  run_id: string
  elapsed_s: number
  usage: { by_node: Record<string, Usage>; total: Usage }
}

/** The run paused for a person; the stream ends here until the decisions are posted. */
export interface ReviewEvent {
  type: 'review'
  run_id: string
}

export interface ErrorEvent {
  type: 'error'
  run_id: string
  message: string
  resumable: boolean
}

export type RunEvent = StartEvent | NodeEvent | ProgressEvent | ReviewEvent | DoneEvent | ErrorEvent
export const EVENT_TYPES: RunEvent['type'][] = ['start', 'node', 'progress', 'review', 'done', 'error']
