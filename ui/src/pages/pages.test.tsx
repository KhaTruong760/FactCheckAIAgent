import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { RunView } from '../api/types'
import App from '../App'
import fixture from '../fixtures/b44e39d6.run.json'
import trace from '../fixtures/b44e39d6.jsonl?raw'
import { parseRoute } from '../router'
import { FakeEventSource } from '../test-utils'

const run = fixture as unknown as RunView
const card = {
  id: 'b44e39d6',
  topic: run.topic,
  mode: 'topic',
  title: run.report!.title,
  rounds: 1,
  sentences: 31,
  supported: 26,
  cost_usd: 0.56,
  elapsed_s: 307.3,
}

/** fetch answering by URL; anything else is a 404. */
function serve(routes: Record<string, { status?: number; body: unknown }>) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${url.replace('http://localhost:8000', '')}`
    const hit = routes[key]
    return new Response(JSON.stringify(hit?.body ?? { detail: 'Not Found' }), { status: hit ? (hit.status ?? 200) : 404 })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

const go = (search: string) => history.replaceState(null, '', `/${search}`)

beforeEach(() => vi.stubGlobal('EventSource', FakeEventSource))
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  go('')
})

describe('router', () => {
  it('reads the page from the query string and ignores bad ids', () => {
    expect(parseRoute('')).toEqual({ page: 'home' })
    expect(parseRoute('?run=ab12')).toEqual({ page: 'run', id: 'ab12' })
    expect(parseRoute('?example=b44e39d6')).toEqual({ page: 'example', id: 'b44e39d6' })
    expect(parseRoute('?run=../etc')).toEqual({ page: 'home' })
  })
})

describe('landing page', () => {
  it('lists the saved examples and opens one', async () => {
    serve({ 'GET /examples/index.json': { body: [card] } })
    render(<App />)
    const link = await screen.findByRole('link', { name: /Great Barrier Reef bleaching/ })
    expect(link.textContent).toContain('26/31 sentences supported')
    expect(link.getAttribute('href')).toBe('/?example=b44e39d6')
  })

  it('starts a claim check and moves to its run page', async () => {
    const fetch = serve({ 'POST /runs': { status: 201, body: { run_id: 'new1' } }, 'GET /examples/index.json': { body: [] } })
    render(<App />)
    fireEvent.click(screen.getByLabelText('Check a claim'))
    fireEvent.change(screen.getByRole('textbox', { name: 'Check a claim' }), { target: { value: 'The Nile is the longest river' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check claim' }))

    await waitFor(() => expect(location.search).toBe('?run=new1'))
    const [, init] = fetch.mock.calls.find(([url]) => url.endsWith('/runs'))!
    expect(JSON.parse(init!.body as string)).toEqual({ topic: 'The Nile is the longest river', mode: 'claim' })
    expect(FakeEventSource.last.url).toContain('/runs/new1/events')
  })

  it('points to the examples when the server has no API keys', async () => {
    serve({ 'POST /runs': { status: 503, body: { detail: 'Server is missing ANTHROPIC_API_KEY' } } })
    render(<App />)
    fireEvent.change(screen.getByRole('textbox', { name: 'Research a topic' }), { target: { value: 'coral' } })
    fireEvent.click(screen.getByRole('button', { name: 'Research' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/no API keys.*saved runs below/)
  })
})

describe('run page', () => {
  it('resumes an interrupted run and follows its new stream', async () => {
    go('?run=b44e39d6')
    const fetch = serve({
      'GET /runs/b44e39d6': { body: { ...run, status: 'interrupted', report: null } },
      'POST /runs/b44e39d6/resume': { status: 202, body: { run_id: 'b44e39d6' } },
    })
    render(<App />)
    const first = FakeEventSource.last
    act(() => first.fail(FakeEventSource.CLOSED)) // no live events on this server: read the stored run

    fireEvent.click(await screen.findByRole('button', { name: 'Resume run' }))
    await waitFor(() => expect(FakeEventSource.last).not.toBe(first))
    expect(fetch).toHaveBeenCalledWith('http://localhost:8000/runs/b44e39d6/resume', expect.objectContaining({ method: 'POST' }))

    act(() => FakeEventSource.last.send({ type: 'start', run_id: 'b44e39d6', topic: null, mode: 'topic', resumed: true }))
    expect(screen.getByRole('status').textContent).toBe('Running')
    expect(screen.queryByRole('button', { name: 'Resume run' })).toBeNull()
  })
})

describe('human review', () => {
  const ids = Object.keys(run.verdicts).slice(0, 2)
  const paused = { ...run, status: 'review', report: null, review_claim_ids: ids }

  /** Open the paused run the way a live one gets there: the stream ends in a review event. */
  async function openReview(reviewReply: { status: number; body: unknown }) {
    go('?run=b44e39d6')
    const fetch = serve({ 'GET /runs/b44e39d6': { body: paused }, 'POST /runs/b44e39d6/review': reviewReply })
    render(<App />)
    const stream = FakeEventSource.last
    act(() => stream.send({ type: 'review', run_id: 'b44e39d6' }))
    await screen.findByRole('heading', { name: '2 claims need your review' })
    return { fetch, stream }
  }

  it('sends the decisions and follows the run again', async () => {
    const { fetch, stream } = await openReview({ status: 202, body: { run_id: 'b44e39d6' } })
    expect(screen.getByRole('status').textContent).toBe('Waiting for review')
    expect(screen.queryByText('No report was written.')).toBeNull()

    const claim = screen.getByRole('group', { name: run.claims[ids[0]].text })
    fireEvent.click(within(claim).getByRole('radio', { name: 'Approve' }))
    expect(screen.getByText('1 undecided')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Continue run' }))

    await waitFor(() => expect(FakeEventSource.last).not.toBe(stream))
    const [, init] = fetch.mock.calls.find(([url]) => url.endsWith('/review'))!
    expect(JSON.parse(init!.body as string)).toEqual({ decisions: { [ids[0]]: 'approve' } })
    expect(screen.queryByRole('button', { name: 'Continue run' })).toBeNull()
  })

  it('keeps the form and shows why when the decisions are refused', async () => {
    await openReview({ status: 409, body: { detail: 'Run is not waiting for review' } })
    fireEvent.click(screen.getByRole('button', { name: 'Continue run' }))
    expect((await screen.findByRole('alert')).textContent).toBe('Run is not waiting for review')
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Continue run' }).disabled).toBe(false)
  })
})

describe('example page', () => {
  it('replays a saved run and skips to its report', async () => {
    go('?example=b44e39d6')
    serve({ 'GET /examples/b44e39d6.json': { body: { run, trace: trace.trim().split('\n').map((l) => JSON.parse(l)) } } })
    render(<App />)
    expect(await screen.findByRole('heading', { name: run.topic! })).toBeTruthy()
    expect(screen.getByRole('status').textContent).toBe('Replaying at 10×')

    fireEvent.click(screen.getByRole('button', { name: 'Skip to the result' }))
    expect(screen.getByRole('status').textContent).toBe('Done')
    expect(screen.getByRole('heading', { name: run.report!.title })).toBeTruthy()
    expect(screen.getByText('1 revision round')).toBeTruthy() // the pipeline view caught up too
  })

  it('says so for an example that does not exist', async () => {
    go('?example=nope')
    serve({})
    render(<App />)
    expect((await screen.findByText(/no example called nope/)).className).toBe('error')
  })
})
