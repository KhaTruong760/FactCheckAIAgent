import type { Label } from '../api/types'

export const LABELS: Record<Label, string> = {
  SUPPORTED: 'Supported',
  PARTIAL: 'Partly supported',
  UNSUPPORTED: 'Unsupported',
  CONTRADICTED: 'Contradicted',
}

/** "who.int" from "https://www.who.int/news/..." */
export const domain = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
