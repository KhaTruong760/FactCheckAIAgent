// The finished report: every audited sentence tinted by its verdict. Hovering (or
// focusing, or tapping) a sentence opens its source with the supporting quote
// highlighted in the page text; clicking pins the card open.
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type FocusEvent,
  type MouseEvent as ReactMouseEvent,
} from 'react'

import type { Evidence, Label, RunView, SentenceVerdict } from '../api/types'
import { LABELS, domain } from './format'
import { excerpt, locateQuote } from './quote'
import { numberSources, segmentReport, type Inline, type Run } from './segment'
import './report.css'

const RATINGS = { TRUE: 'True', FALSE: 'False', MIXED: 'Mixed', DISPUTED: 'Disputed', NOT_ENOUGH_EVIDENCE: 'Not enough evidence' }

interface Open {
  index: number
  top: number
  left: number
  pinned: boolean
}

export function ReportView({ run }: { run: RunView }) {
  const report = run.report!
  const sources = useMemo(
    () => numberSources(report.markdown, run.claims, run.evidence),
    [report.markdown, run.claims, run.evidence],
  )
  const blocks = useMemo(
    () => segmentReport(report.markdown, run.sentence_verdicts, run.claims, sources),
    [report.markdown, run.sentence_verdicts, run.claims, sources],
  )
  const counts = useMemo(() => {
    const c: Partial<Record<Label, number>> = {}
    for (const s of run.sentence_verdicts) c[s.label] = (c[s.label] ?? 0) + 1
    return c
  }, [run.sentence_verdicts])

  const box = useRef<HTMLDivElement>(null)
  const closeTimer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const [open, setOpen] = useState<Open | null>(null)

  const show = (index: number, el: HTMLElement, pinned: boolean) => {
    clearTimeout(closeTimer.current)
    const c = box.current!.getBoundingClientRect()
    // below the sentence's last line, from where its first line starts
    const lines = el.getClientRects()
    const whole = el.getBoundingClientRect() // no line boxes when not laid out
    const first = lines[0] ?? whole
    const last = lines[lines.length - 1] ?? whole
    const width = Math.min(448, c.width)
    setOpen({
      index,
      top: last.bottom - c.top + 6,
      left: Math.max(0, Math.min(first.left - c.left, c.width - width)),
      pinned,
    })
  }
  const hide = (force = false) => {
    clearTimeout(closeTimer.current)
    // a short delay lets the pointer travel from the sentence into the card
    closeTimer.current = setTimeout(() => setOpen((o) => (o && (!o.pinned || force) ? null : o)), force ? 0 : 150)
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && hide(true)
    const onClick = (e: MouseEvent) => {
      if (!(e.target as Element).closest?.('.sentence, .quote-card')) hide(true)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('click', onClick)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('click', onClick)
      clearTimeout(closeTimer.current)
    }
  }, [])

  const sentenceProps = (s: SentenceVerdict) => ({
    onMouseEnter: (e: ReactMouseEvent<HTMLElement>) => !open?.pinned && show(s.sentence_index, e.currentTarget, false),
    onMouseLeave: () => hide(),
    onFocus: (e: FocusEvent<HTMLElement>) => !open?.pinned && show(s.sentence_index, e.currentTarget, false),
    onBlur: () => hide(),
    onClick: (e: ReactMouseEvent<HTMLElement>) => {
      const pinnedHere = open?.pinned && open.index === s.sentence_index
      if (pinnedHere) hide(true)
      else show(s.sentence_index, e.currentTarget, true)
    },
  })

  const renderRuns = (runs: Run[]) =>
    runs.map((r, i) =>
      r.verdict ? (
        <span
          key={i}
          className="sentence"
          data-label={r.verdict.label}
          data-open={open?.index === r.verdict.sentence_index || undefined}
          tabIndex={0}
          aria-describedby={open?.index === r.verdict.sentence_index ? 'quote-card' : undefined}
          {...sentenceProps(r.verdict)}
        >
          <Inlines inlines={r.inlines} />
          <span className="sr-only"> ({LABELS[r.verdict.label]})</span>
        </span>
      ) : (
        <Inlines key={i} inlines={r.inlines} />
      ),
    )

  const active = open ? run.sentence_verdicts.find((s) => s.sentence_index === open.index) : undefined

  return (
    <article className="report" ref={box}>
      <h2 className="report-title">{report.title}</h2>
      {report.rating && (
        <p className="rating" data-rating={report.rating}>
          Verdict: <strong>{RATINGS[report.rating]}</strong>
        </p>
      )}
      <ul className="legend" aria-label="Sentence verdicts">
        {(Object.keys(LABELS) as Label[]).map((l) => (
          <li key={l} data-label={l}>
            <span className="swatch" aria-hidden />
            {LABELS[l]} <span className="count">{counts[l] ?? 0}</span>
          </li>
        ))}
        <li className="legend-hint">Hover or tap a sentence to see its source</li>
      </ul>

      <div className="report-body">
        {blocks.map((b, i) => {
          if (b.kind === 'heading') return <h3 key={i}>{renderRuns(b.runs)}</h3>
          if (b.kind === 'paragraph') return <p key={i}>{renderRuns(b.runs)}</p>
          const List = b.ordered ? 'ol' : 'ul'
          return (
            <List key={i}>
              {b.items.map((runs, j) => (
                <li key={j}>{renderRuns(runs)}</li>
              ))}
            </List>
          )
        })}
      </div>

      {open && active && (
        <QuoteCard
          sentence={active}
          page={active.evidence_id ? run.evidence[active.evidence_id] : undefined}
          number={active.evidence_id ? sources.get(active.evidence_id) : undefined}
          style={{ top: open.top, left: open.left }}
          pinned={open.pinned}
          onEnter={() => clearTimeout(closeTimer.current)}
          onLeave={() => hide()}
          onClose={() => hide(true)}
        />
      )}

      {sources.size > 0 && (
        <section className="sources">
          <h3>Sources</h3>
          <ol>
            {[...sources].map(([eid, n]) => {
              const ev = run.evidence[eid]
              return (
                <li key={eid} id={`source-${n}`} value={n}>
                  <a href={ev.url} target="_blank" rel="noreferrer">
                    {ev.title || ev.url}
                  </a>{' '}
                  <span className="domain">{domain(ev.url)}</span>
                  {ev.published_at && <span className="date"> · {ev.published_at}</span>}
                </li>
              )
            })}
          </ol>
        </section>
      )}
    </article>
  )
}

function Inlines({ inlines }: { inlines: Inline[] }) {
  return inlines.map((x, i) =>
    x.kind === 'text' ? (
      x.text
    ) : (
      <sup key={i} className="cite">
        {x.sources.map((n) => (
          <a key={n} href={`#source-${n}`} onClick={(e) => e.stopPropagation()}>
            [{n}]
          </a>
        ))}
      </sup>
    ),
  )
}

interface QuoteCardProps {
  sentence: SentenceVerdict
  page: Evidence | undefined
  number: number | undefined
  style: CSSProperties
  pinned: boolean
  onEnter: () => void
  onLeave: () => void
  onClose: () => void
}

function QuoteCard({ sentence, page, number, style, pinned, onEnter, onLeave, onClose }: QuoteCardProps) {
  const match = useMemo(
    () => (page && sentence.quote ? locateQuote(page.text, sentence.quote) : null),
    [page, sentence.quote],
  )
  return (
    <div
      id="quote-card"
      className="quote-card"
      role="tooltip"
      style={style}
      data-label={sentence.label}
      onMouseEnter={onEnter}
      onMouseLeave={onLeave}
    >
      <div className="quote-head">
        <span className="chip" data-label={sentence.label}>
          {LABELS[sentence.label]}
        </span>
        {page && (
          <a className="quote-source" href={page.url} target="_blank" rel="noreferrer">
            {number && <span className="num">[{number}]</span>} {page.title || domain(page.url)}
            <span className="domain"> {domain(page.url)}</span>
          </a>
        )}
        {pinned && (
          <button className="close" onClick={onClose} aria-label="Close">
            ×
          </button>
        )}
      </div>
      {page && match ? (
        <>
          <blockquote className="excerpt">
            {excerpt(page.text, match.spans).map((p, i) => (p.mark ? <mark key={i}>{p.text}</mark> : p.text))}
          </blockquote>
          {!match.whole && <p className="note">Parts of the quote found on the page.</p>}
        </>
      ) : sentence.quote ? (
        <>
          <blockquote className="excerpt">“{sentence.quote}”</blockquote>
          <p className="note">This quote isn't on the saved page word for word.</p>
        </>
      ) : (
        <p className="note">The audit found no passage in the cited sources that supports this sentence.</p>
      )}
    </div>
  )
}
