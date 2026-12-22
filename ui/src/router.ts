// Three pages, all in the query string so the app works from any static host path:
//   /               landing page
//   ?run=<id>       a run on the API: live while it streams, or stored
//   ?example=<id>   a saved example replayed from ui/public/examples
import { useSyncExternalStore } from 'react'

export type Route = { page: 'home' } | { page: 'run'; id: string } | { page: 'example'; id: string }

const NAVIGATE = 'factcheck:navigate'
const ID = /^[A-Za-z0-9_-]{1,64}$/ // api/server.py RUN_ID

export function parseRoute(search: string): Route {
  const q = new URLSearchParams(search)
  const run = q.get('run')
  const example = q.get('example')
  if (run && ID.test(run)) return { page: 'run', id: run }
  if (example && ID.test(example)) return { page: 'example', id: example }
  return { page: 'home' }
}

export function href(route: Route): string {
  if (route.page === 'home') return location.pathname
  return `${location.pathname}?${route.page}=${encodeURIComponent(route.id)}`
}

export const isRunId = (s: string) => ID.test(s)

export function navigate(route: Route, { replace = false } = {}) {
  history[replace ? 'replaceState' : 'pushState'](null, '', href(route))
  dispatchEvent(new Event(NAVIGATE))
  scrollTo(0, 0)
}

function subscribe(onChange: () => void) {
  addEventListener('popstate', onChange)
  addEventListener(NAVIGATE, onChange)
  return () => {
    removeEventListener('popstate', onChange)
    removeEventListener(NAVIGATE, onChange)
  }
}

/** The current page; re-renders on navigate() and on back/forward. */
export function useRoute(): Route {
  const search = useSyncExternalStore(subscribe, () => location.search)
  return parseRoute(search)
}
