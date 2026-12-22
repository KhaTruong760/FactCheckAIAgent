// Landing page: start a check (topic or claim), open a run by id, or watch a saved example.
import { useState, type ReactNode, type SubmitEvent } from 'react'

import { API_URL, ApiError, createRun } from '../api/client'
import type { Mode } from '../api/types'
import { loadExampleIndex, useLoad, type ExampleCard } from '../examples'
import { Link } from '../Link'
import { isRunId, navigate } from '../router'
import { clock } from './format'
import './pages.css'

const MODES: Record<Mode, { label: string; placeholder: string; submit: string }> = {
  topic: {
    label: 'Research a topic',
    placeholder: 'e.g. the Great Barrier Reef bleaching',
    submit: 'Research',
  },
  claim: {
    label: 'Check a claim',
    placeholder: 'e.g. The Great Wall of China is visible from space',
    submit: 'Check claim',
  },
}

export function Landing() {
  const [mode, setMode] = useState<Mode>('topic')
  const [topic, setTopic] = useState('')
  const [rounds, setRounds] = useState('') // '' leaves the server's default (graph/context.py RunContext)
  const [subQuestions, setSubQuestions] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ReactNode>(null)
  const examples = useLoad(loadExampleIndex, 'index')

  async function start(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const { run_id } = await createRun({
        topic: topic.trim(),
        mode,
        ...(rounds && { max_rounds: Number(rounds) }),
        ...(subQuestions && { max_sub_questions: Number(subQuestions) }),
      })
      navigate({ page: 'run', id: run_id })
    } catch (err) {
      setError(startError(err))
      setBusy(false)
    }
  }

  return (
    <div className="landing">
      <section className="hero">
        <h1>Fact-check anything, and see the quote behind every sentence</h1>
        <p className="lede">
          Give it a topic or a claim. It researches the web, has a critic check each claim against its source, re-researches
          what fails, and writes a report you can trace back to the page.
        </p>
      </section>

      <form className="start" onSubmit={start}>
        <div className="mode-toggle" role="radiogroup" aria-label="What to check">
          {(Object.keys(MODES) as Mode[]).map((m) => (
            <label key={m} data-checked={mode === m || undefined}>
              <input type="radio" name="mode" value={m} checked={mode === m} onChange={() => setMode(m)} />
              {MODES[m].label}
            </label>
          ))}
        </div>
        <div className="start-row">
          <input
            className="topic-input"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder={MODES[mode].placeholder}
            aria-label={MODES[mode].label}
            maxLength={500}
            autoFocus
          />
          <button className="primary" disabled={busy || topic.trim().length < 3}>
            {busy ? 'Starting…' : MODES[mode].submit}
          </button>
        </div>
        <details className="options">
          <summary>Options</summary>
          <label>
            Revision rounds
            <select value={rounds} onChange={(e) => setRounds(e.target.value)}>
              <option value="">Default</option>
              {[0, 1, 2, 3].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
          <label>
            Sub-questions
            <select value={subQuestions} onChange={(e) => setSubQuestions(e.target.value)}>
              <option value="">Default</option>
              {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </details>
        <p className="muted small">A run takes 2–5 minutes and about $0.30–$1.20 in API calls. You can leave the page; it keeps running.</p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </form>

      <OpenRun />

      <section className="examples">
        <h2>Or watch a saved run</h2>
        <p className="muted">Real runs, replayed at 10× speed. Free, and no API needed.</p>
        {examples.error && <p className="muted">{examples.error}</p>}
        <ul className="example-grid">
          {examples.data?.map((ex) => (
            <li key={ex.id}>
              <ExampleLink ex={ex} />
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

function ExampleLink({ ex }: { ex: ExampleCard }) {
  return (
    <Link to={{ page: 'example', id: ex.id }} className="example-card">
      <span className="example-topic">“{ex.topic}”</span>
      <span className="example-title">{ex.title}</span>
      <span className="example-stats">
        <span>
          {ex.rounds} revision round{ex.rounds === 1 ? '' : 's'}
        </span>
        <span>
          {ex.supported}/{ex.sentences} sentences supported
        </span>
        <span>${ex.cost_usd.toFixed(2)}</span>
        {ex.elapsed_s !== null && <span>{clock(ex.elapsed_s)}</span>}
      </span>
    </Link>
  )
}

/** For runs started elsewhere (the CLI) or before a reload: open one by id, to watch or resume it. */
function OpenRun() {
  const [id, setId] = useState('')
  return (
    <form
      className="open-run"
      onSubmit={(e) => {
        e.preventDefault()
        navigate({ page: 'run', id: id.trim() })
      }}
    >
      <label htmlFor="open-run-id" className="muted small">
        Have a run id?
      </label>
      <input
        id="open-run-id"
        value={id}
        onChange={(e) => setId(e.target.value)}
        placeholder="e.g. b44e39d6"
        spellCheck={false}
      />
      <button disabled={!isRunId(id.trim())}>Open</button>
    </form>
  )
}

function startError(err: unknown): ReactNode {
  if (err instanceof ApiError) {
    if (err.status === 503) return "The server has no API keys set, so it can't start a run. The saved runs below don't need them."
    return err.message // 429 (too many runs) and 422 (bad input) come with a readable message
  }
  if (err instanceof TypeError) return `Can't reach the API at ${API_URL}. Is it running?`
  return String(err)
}
