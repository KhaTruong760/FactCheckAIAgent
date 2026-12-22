// Splits a report's Markdown into blocks whose text is cut at the audited sentences,
// so each sentence can be colored by its verdict.
//
// The audit (agents/audit.py split_sentences) keeps every sentence verbatim, citations
// included, in report order; so sentences are found by searching forward from the last
// one rather than by re-splitting here. The writer only uses ## headings, bullet lists
// and paragraphs (prompts/writer_v1.md), which is all this renders.
import type { Claim, Evidence, SentenceVerdict } from '../api/types'

export const CITATION = /\[claim:([^\]\s]+)\]/g // agents/writer.py CITATION

export type Inline = { kind: 'text'; text: string } | { kind: 'cite'; sources: number[] }

export interface Run {
  /** null: text between sentences that the audit didn't judge (rare: stray punctuation) */
  verdict: SentenceVerdict | null
  inlines: Inline[]
}

export type Block =
  | { kind: 'heading'; level: number; runs: Run[] }
  | { kind: 'paragraph'; runs: Run[] }
  | { kind: 'list'; ordered: boolean; items: Run[][] }

/** Evidence ids in order of first citation: source [1], [2], ... as in app.py render_markdown. */
export function numberSources(markdown: string, claims: Record<string, Claim>, evidence: Record<string, Evidence>) {
  const numbers = new Map<string, number>()
  for (const [, cid] of markdown.matchAll(CITATION)) {
    for (const eid of claims[cid]?.evidence_ids ?? []) {
      if (evidence[eid] && !numbers.has(eid)) numbers.set(eid, numbers.size + 1)
    }
  }
  return numbers
}

/** [start, end) of each sentence in the Markdown, by sentence_index; missing if not found. */
export function locateSentences(markdown: string, sentences: SentenceVerdict[]): Map<number, [number, number]> {
  const spans = new Map<number, [number, number]>()
  let cursor = 0
  for (const s of [...sentences].sort((a, b) => a.sentence_index - b.sentence_index)) {
    let start = markdown.indexOf(s.text, cursor)
    let end = start + s.text.length
    if (start < 0) {
      // a citation the splitter moved back onto this sentence is joined with one space
      const loose = new RegExp(escapeRegExp(s.text).replace(/\s+/g, '\\s+'), 'g')
      loose.lastIndex = cursor
      const m = loose.exec(markdown)
      if (!m) continue
      start = m.index
      end = start + m[0].length
    }
    spans.set(s.sentence_index, [start, end])
    cursor = end
  }
  return spans
}

export function segmentReport(
  markdown: string,
  sentences: SentenceVerdict[],
  claims: Record<string, Claim>,
  sources: Map<string, number>,
): Block[] {
  const spans = [...locateSentences(markdown, sentences).entries()]
  const byIndex = new Map(sentences.map((s) => [s.sentence_index, s]))
  const blocks: Block[] = []
  let offset = 0
  let inParagraph = false // the previous line was paragraph text: a wrapped line continues it

  for (const line of markdown.split('\n')) {
    const lineStart = offset
    offset += line.length + 1
    const heading = /^(#{1,6})\s+/.exec(line)
    const bullet = /^\s*(?:([-*+])|(\d+)[.)])\s+/.exec(line)
    const marker = heading ?? bullet
    const from = lineStart + (marker ? marker[0].length : 0)
    const to = lineStart + line.length
    if (from >= to || !line.trim()) {
      inParagraph = false
      continue
    }

    const runs = cut(markdown, from, to, spans, byIndex, claims, sources)
    const last = blocks.at(-1)
    if (heading) {
      blocks.push({ kind: 'heading', level: heading[1].length, runs })
    } else if (bullet) {
      const ordered = bullet[2] !== undefined
      if (last?.kind === 'list' && last.ordered === ordered) last.items.push(runs)
      else blocks.push({ kind: 'list', ordered, items: [runs] })
    } else if (inParagraph && last?.kind === 'paragraph') {
      last.runs.push({ verdict: null, inlines: [{ kind: 'text', text: ' ' }] }, ...runs)
    } else {
      blocks.push({ kind: 'paragraph', runs })
    }
    inParagraph = !marker
  }
  return blocks
}

/** The line's text from `from` to `to`, cut at sentence boundaries. */
function cut(
  markdown: string,
  from: number,
  to: number,
  spans: [number, [number, number]][],
  byIndex: Map<number, SentenceVerdict>,
  claims: Record<string, Claim>,
  sources: Map<string, number>,
): Run[] {
  const runs: Run[] = []
  let at = from
  const gap = (end: number) => {
    if (end > at) runs.push({ verdict: null, inlines: inlines(markdown.slice(at, end), claims, sources) })
  }
  for (const [index, [s, e]] of spans) {
    if (e <= from || s >= to) continue
    const start = Math.max(s, from)
    gap(start)
    const end = Math.min(e, to)
    runs.push({ verdict: byIndex.get(index) ?? null, inlines: inlines(markdown.slice(start, end), claims, sources) })
    at = end
  }
  gap(to)
  return runs
}

/** Text with [claim:ID] citations turned into source numbers; repeats of the same source dropped. */
export function inlines(text: string, claims: Record<string, Claim>, sources: Map<string, number>): Inline[] {
  const out: Inline[] = []
  let at = 0
  for (const m of text.matchAll(CITATION)) {
    const before = text.slice(at, m.index)
    at = m.index + m[0].length
    const nums = (claims[m[1]]?.evidence_ids ?? []).map((eid) => sources.get(eid)).filter((n) => n !== undefined)
    const prev = out.at(-1)
    if (prev?.kind === 'cite' && !before.trim()) {
      // adjacent citations share one marker
      for (const n of nums) if (!prev.sources.includes(n)) prev.sources.push(n)
      continue
    }
    if (before) out.push({ kind: 'text', text: before.replace(/\s+$/, '') })
    if (nums.length) out.push({ kind: 'cite', sources: [...new Set(nums)] })
  }
  const rest = text.slice(at)
  if (rest) out.push({ kind: 'text', text: rest })
  return out
}

const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
