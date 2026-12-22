// Finds a verdict's quote on its source page, to show it highlighted in context.
//
// Quotes rarely match a page byte for byte: models swap curly quotes and dashes,
// pages carry odd whitespace, and quotes join fragments with "...". So matching
// compares letters and digits only, then falls back to the ellipsis fragments.
// Over the saved runs this places 89% of quotes whole and 4% in part; the rest
// really aren't on the page, which is what ground_check downgrades.

export type Match = { spans: [number, number][]; whole: boolean }

const WORD_CHAR = /[\p{L}\p{N}]/u
const ELLIPSIS = /\s*(?:\[\s*\.\.\.\s*\]|\.\.\.|…)\s*/

/** The page reduced to lowercase letters and digits, and where each kept char came from. */
function squash(text: string): { chars: string; at: number[] } {
  let chars = ''
  const at: number[] = []
  for (let i = 0; i < text.length; i++) {
    const c = text[i]
    if (WORD_CHAR.test(c)) {
      chars += c.toLowerCase()
      at.push(i)
    }
  }
  return { chars, at }
}

export function locateQuote(page: string, quote: string): Match | null {
  const p = squash(page)
  const find = (q: string): [number, number] | null => {
    const s = squash(q).chars
    const i = s ? p.chars.indexOf(s) : -1
    return i < 0 ? null : [p.at[i], p.at[i + s.length - 1] + 1]
  }

  const whole = find(quote)
  if (whole) return { spans: [whole], whole: true }
  const spans = quote
    .split(ELLIPSIS)
    .filter((f) => squash(f).chars.length >= 15) // short fragments match by accident
    .map(find)
    .filter((s) => s !== null)
  return spans.length ? { spans: spans.sort((a, b) => a[0] - b[0]), whole: false } : null
}

export type Piece = { text: string; mark: boolean }

/** The matched spans with `context` chars around them, cut at word boundaries. Far-apart
 * spans get their own windows, separated by an ellipsis piece. */
export function excerpt(page: string, spans: [number, number][], context = 200): Piece[] {
  const windows: [number, number][] = []
  for (const [s, e] of spans) {
    const w: [number, number] = [Math.min(s, wordStart(page, s - context)), Math.max(e, wordEnd(page, e + context))]
    const last = windows.at(-1)
    if (last && w[0] <= last[1]) last[1] = Math.max(last[1], w[1])
    else windows.push(w)
  }
  const pieces: Piece[] = []
  windows.forEach(([ws, we], i) => {
    pieces.push({ text: ws > 0 ? '…' : '', mark: false })
    let at = ws
    for (const [s, e] of spans) {
      if (e <= ws || s >= we) continue
      pieces.push({ text: page.slice(at, s), mark: false }, { text: page.slice(s, e), mark: true })
      at = e
    }
    pieces.push({ text: page.slice(at, we), mark: false })
    if (we < page.length || i < windows.length - 1) pieces.push({ text: '…', mark: false })
  })
  return pieces.filter((p) => p.text)
}

function wordStart(text: string, i: number) {
  if (i <= 0) return 0
  const space = text.indexOf(' ', i)
  return space < 0 ? i : space + 1
}

function wordEnd(text: string, i: number) {
  if (i >= text.length) return text.length
  const space = text.lastIndexOf(' ', i)
  return space <= 0 ? i : space
}
