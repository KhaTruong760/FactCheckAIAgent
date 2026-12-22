import type { AnchorHTMLAttributes } from 'react'

import { href, navigate, type Route } from './router'

/** An in-app link: a real href (so new-tab and copy-link work), navigated without a reload. */
export function Link({ to, ...rest }: { to: Route } & AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <a
      {...rest}
      href={href(to)}
      onClick={(e) => {
        if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
        e.preventDefault()
        navigate(to)
      }}
    />
  )
}
