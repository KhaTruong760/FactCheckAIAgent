import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FakeEventSource, mockFetch } from '../test-utils'
import { ApiError, createRun } from './client'
import type { RunView } from './types'
import { useRunEvents } from './useRunEvents'

const view = (over: Partial<RunView> = {}) => ({ run_id: 'r1', status: 'done', error: null, ...over }) as RunView

beforeEach(() => vi.stubGlobal('EventSource', FakeEventSource))
afterEach(() => vi.unstubAllGlobals())

describe('useRunEvents', () => {
  it('is idle without a run id', () => {
    const { result } = renderHook(() => useRunEvents(null))
    expect(result.current.status).toBe('idle')
  })

  it('collects events in order, then closes and fetches the run on done', async () => {
    const fetch = mockFetch(200, view())
    const { result } = renderHook(() => useRunEvents('r1'))
    const source = FakeEventSource.last
    expect(source.url).toBe('http://localhost:8000/runs/r1/events')

    act(() => {
      source.send({ type: 'start', run_id: 'r1', topic: 't', mode: 'topic', resumed: false })
      source.send({ type: 'progress', node: 'research', kind: 'done', message: 'q1: 2 claims from 3 pages' })
    })
    expect(result.current.status).toBe('live')
    act(() => source.send({ type: 'done', run_id: 'r1', elapsed_s: 1, usage: {} }))

    await waitFor(() => expect(result.current.status).toBe('done'))
    expect(result.current.events.map((e) => e.type)).toEqual(['start', 'progress', 'done'])
    expect(source.readyState).toBe(FakeEventSource.CLOSED)
    expect(fetch).toHaveBeenCalledWith('http://localhost:8000/runs/r1', expect.anything())
    expect(result.current.run?.run_id).toBe('r1')
  })

  it("tells the server's error event apart from a dropped connection", async () => {
    mockFetch(200, view({ status: 'failed', error: 'RuntimeError: boom' }))
    const { result } = renderHook(() => useRunEvents('r1'))
    const source = FakeEventSource.last

    act(() => source.fail(FakeEventSource.CONNECTING))
    expect(result.current.status).toBe('reconnecting')

    act(() => source.send({ type: 'error', run_id: 'r1', message: 'RuntimeError: boom', resumable: true }))
    await waitFor(() => expect(result.current.run).not.toBeNull())
    expect(result.current.status).toBe('failed')
    expect(result.current.error).toBe('RuntimeError: boom')
  })

  it('falls back to the stored run when the stream is refused', async () => {
    mockFetch(200, view({ status: 'interrupted' }))
    const { result } = renderHook(() => useRunEvents('r1'))

    act(() => FakeEventSource.last.fail(FakeEventSource.CLOSED))
    await waitFor(() => expect(result.current.status).toBe('interrupted'))
    expect(result.current.events).toEqual([])
  })

  it('closes the stream when the run id changes', () => {
    const { rerender } = renderHook(({ id }) => useRunEvents(id), { initialProps: { id: 'r1' } })
    const first = FakeEventSource.last
    rerender({ id: 'r2' })
    expect(first.readyState).toBe(FakeEventSource.CLOSED)
    expect(FakeEventSource.last.url).toContain('/runs/r2/events')
  })
})

describe('client', () => {
  it("raises ApiError with FastAPI's detail", async () => {
    mockFetch(429, { detail: '2 runs already in progress; try again when one finishes' })
    const err = await createRun({ topic: 'abc' }).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(429)
    expect(err.message).toMatch(/already in progress/)
  })

  it('joins validation errors from a 422', async () => {
    mockFetch(422, { detail: [{ msg: 'String should have at least 3 characters' }] })
    await expect(createRun({ topic: 'a' })).rejects.toThrow('String should have at least 3 characters')
  })
})
