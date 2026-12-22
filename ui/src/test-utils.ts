// Test doubles shared by the hook and page tests.
import { vi } from 'vitest'

/** Stands in for the browser's EventSource: tests push server frames and connection errors. */
export class FakeEventSource {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSED = 2
  static last: FakeEventSource

  readyState = FakeEventSource.OPEN
  url: string
  private listeners: Record<string, ((e: Event) => void)[]> = {}

  constructor(url: string) {
    this.url = url
    FakeEventSource.last = this
  }

  addEventListener(type: string, fn: (e: Event) => void) {
    ;(this.listeners[type] ??= []).push(fn)
  }

  close() {
    this.readyState = FakeEventSource.CLOSED
  }

  /** A server frame: `event: <type>` with JSON data. */
  send(data: { type: string } & Record<string, unknown>) {
    const e = new MessageEvent(data.type, { data: JSON.stringify(data) })
    this.listeners[data.type]?.forEach((fn) => fn(e))
  }

  /** The connection failed: CONNECTING means the browser will retry, CLOSED that it gave up. */
  fail(readyState: number) {
    this.readyState = readyState
    this.listeners.error?.forEach((fn) => fn(new Event('error')))
  }
}

export function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', fn)
  return fn
}
