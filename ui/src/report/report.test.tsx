import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { RunView } from '../api/types'
import fixture from '../fixtures/b44e39d6.run.json'
import { excerpt, locateQuote } from './quote'
import { ReportView } from './ReportView'
import { RunSummary } from './RunSummary'
import { CITATION, locateSentences, numberSources, segmentReport } from './segment'
import { UnverifiedPanel } from './UnverifiedPanel'

const run = fixture as unknown as RunView // the real Great Barrier Reef run, as GET /runs/b44e39d6 returns it
const md = run.report!.markdown

describe('segmentReport on a real report', () => {
  const sources = numberSources(md, run.claims, run.evidence)
  const blocks = segmentReport(md, run.sentence_verdicts, run.claims, sources)
  const sentences = blocks.flatMap((b) => (b.kind === 'list' ? b.items.flat() : b.runs)).filter((r) => r.verdict)

  it('finds every audited sentence, in order', () => {
    expect(locateSentences(md, run.sentence_verdicts).size).toBe(run.sentence_verdicts.length)
    expect(sentences.map((r) => r.verdict!.sentence_index)).toEqual(run.sentence_verdicts.map((s) => s.sentence_index))
  })

  it('keeps headings and paragraphs, and no raw citations', () => {
    expect(blocks.filter((b) => b.kind === 'heading').length).toBe((md.match(/^## /gm) ?? []).length)
    const text = JSON.stringify(sentences.map((r) => r.inlines)) // the rendered pieces, not the verdict objects
    expect(text).not.toMatch(CITATION)
  })

  it('numbers sources the way the server renders them', () => {
    // run.markdown is app.py render_markdown's output: "N. [title](url)" under ## Sources
    const listed = [...run.markdown!.split('## Sources')[1].matchAll(/^(\d+)\. \[.*\]\((\S+)\)/gm)]
    expect([...sources].map(([eid, n]) => [n, run.evidence[eid].url])).toEqual(listed.map((m) => [Number(m[1]), m[2]]))
  })
})

describe('locateQuote', () => {
  const page = 'Intro text. “By far the most common cause of mass bleaching is heat.” Then 29 % of corals… died — mostly in the north.'

  it('matches across curly quotes, dashes, spacing and case', () => {
    const m = locateQuote(page, '"by far the most common cause of mass bleaching is heat."')!
    expect(m.whole).toBe(true)
    expect(page.slice(...m.spans[0])).toBe('By far the most common cause of mass bleaching is heat')
    expect(locateQuote(page, '29% of corals... died - mostly')?.whole).toBe(true)
  })

  it('falls back to the fragments of an ellipsis-joined quote', () => {
    const m = locateQuote(page, 'the most common cause of mass bleaching ... mostly in the north and elsewhere too')!
    expect(m.whole).toBe(false)
    expect(m.spans.map((s) => page.slice(...s))).toEqual(['the most common cause of mass bleaching'])
  })

  it('marks each passage of a quote that skips text without an ellipsis', () => {
    const text = 'Cover rose in the northern region. The south was surveyed later. Cover stays near its average.'
    const m = locateQuote(text, 'Cover rose in the northern region. Cover stays near its average.')!
    expect(m.spans.map((s) => text.slice(...s))).toEqual(['Cover rose in the northern region', 'Cover stays near its average'])
  })

  it('returns null for a quote that is not on the page', () => {
    expect(locateQuote(page, 'Coral cover doubled across the whole reef in 2025')).toBeNull()
    expect(locateQuote(page, '')).toBeNull()
  })

  it('cuts an excerpt with the match marked', () => {
    const long = 'word '.repeat(100) + 'THE QUOTE' + ' tail'.repeat(100)
    const pieces = excerpt(long, [locateQuote(long, 'the quote')!.spans[0]], 20)
    expect(pieces[0].text).toBe('…')
    expect(pieces.filter((p) => p.mark).map((p) => p.text)).toEqual(['THE QUOTE'])
    expect(pieces.at(-1)!.text).toBe('…')
  })

  it('places most quotes of the real run on their pages', () => {
    const cited = run.sentence_verdicts.filter((s) => s.evidence_id)
    const found = cited.filter((s) => locateQuote(run.evidence[s.evidence_id!].text, s.quote))
    expect(found.length / cited.length).toBeGreaterThan(0.85)
  })
})

describe('ReportView', () => {
  it('tints sentences by verdict and opens the source with the quote highlighted on hover', () => {
    const { container } = render(<ReportView run={run} />)
    const sentences = container.querySelectorAll('.sentence')
    expect(sentences.length).toBe(run.sentence_verdicts.length)

    // sentence 1: "Heat is by far the most common cause of mass bleaching", quoted from its page
    const s1 = run.sentence_verdicts[1]
    fireEvent.mouseEnter(sentences[1])
    const card = screen.getByRole('tooltip')
    expect(card.dataset.label).toBe(s1.label)
    expect(within(card).getByRole('link').getAttribute('href')).toBe(run.evidence[s1.evidence_id!].url)
    expect(card.querySelector('mark')?.textContent).toBe(s1.quote.replace(/\.$/, ''))
  })

  it('says so when the audit found no source passage', () => {
    const { container } = render(<ReportView run={run} />)
    fireEvent.click(container.querySelectorAll('.sentence')[0]) // sentence 0 has no evidence_id
    expect(screen.getByRole('tooltip').textContent).toMatch(/found no passage/)
    fireEvent.keyDown(document, { key: 'Escape' })
  })
})

describe('UnverifiedPanel and RunSummary', () => {
  it('lists each dropped claim with the critic reason', () => {
    render(<UnverifiedPanel run={run} />)
    const items = screen.getAllByRole('listitem')
    expect(items.length).toBe(run.unverified_claim_ids.length)
    const first = run.unverified_claim_ids[0]
    expect(items[0].textContent).toContain(run.claims[first].text)
    // "Downgraded from PARTIAL: quote not found on page ee323bda. The source confirms..."
    expect(run.verdicts[first].reason).toContain('page ee323bda')
    expect(items[0].textContent).toContain('quote not found on the time.com page. The source confirms')
    expect(items[0].textContent).not.toContain('ee323bda')
  })

  it('summarizes rounds, claims, sentences, cost and time', () => {
    render(<RunSummary run={run} />)
    expect(screen.getByText('Revision rounds').nextSibling?.textContent).toBe('1')
    expect(screen.getByText('Claims kept').nextSibling?.textContent).toBe('25 of 283 dropped')
    expect(screen.getByText('Cost').nextSibling?.textContent).toMatch(/^\$0\.56/)
    expect(screen.getByText('Time').nextSibling?.textContent).toBe('5:07')
  })
})
