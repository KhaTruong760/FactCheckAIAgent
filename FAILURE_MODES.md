# Failure modes

Ways this pipeline has gone wrong: what happened, how it was found, the numbers, and what
is still open. Newest first. Add an entry when a run or an eval turns up a new one.

| # | Failure | Found | Status |
|---|---|---|---|
| [F1](#f1-the-quote-check-rejected-real-quotes) | The quote check rejected real quotes | 2026-12-30 | Fixed |
| [F2](#f2-the-report-can-mislead-by-leaving-things-out) | The report can mislead by leaving things out | 2026-12-30 | Open; its known cause is fixed |
| [F3](#f3-the-critic-is-confident-when-it-is-wrong) | The Critic is confident when it is wrong | 2026-12-29 | Open |
| [F4](#f4-the-critic-doubts-dates-it-was-never-shown) | The Critic doubts dates it was never shown | 2026-12-29 | Fixed |
| [F5](#f5-the-audit-judge-misses-most-bad-citations) | The audit judge misses most bad citations | 2026-12-21 | Open |

Evidence for F1, F2 and F4 is real run `f4f77ee0` ("the Great Barrier Reef bleaching",
$0.63, one revision round, two claims reviewed by a person). It was made before the F1 fix:

- `evals/results/run_f4f77ee0.json`: the finished run as the API returns it, with the source pages
- `evals/results/run_f4f77ee0_trace.jsonl`: every step, including claims that were later replaced

## F1. The quote check rejected real quotes

**What happened.** `ground_check` makes sure a verdict's quote is on the cited page, and
downgrades the verdict to UNSUPPORTED if not. It compared the whole quote with one continuous
stretch of the page. The Critic is told to copy a single passage, but it often joins two, with
"[...]" or with nothing to mark the gap. Those quotes scored 74-79 in run `f4f77ee0`, under the
threshold of 90, although every word was on the page.

**How it was found.** The run's report mentioned coral cover falling in one region but not
rising in the other two (F2). The three claims the check had dropped at the end of the run all
had quotes whose passages were each on the page, word for word.

**Numbers.** Old and new check on the quotes saved from 12 runs:

| | Old check | New check |
|---|---|---|
| Critic quotes rejected (of 473) | 112 | 11 |
| Audit quotes rejected (of 338) | 16 | 3 |
| Revision rounds triggered | 12 | 2 (estimate) |

The last row re-scores the saved verdicts; the pipeline was not rerun. As a control, quotes were
also tried on about 16,000 wrong pages that the old check rejected. The new one accepted 2, both
pages that carry the same article text.

**Fix.** `quote_matches()` in `agents/ground_check.py` falls back to splitting the quote at
ellipses, line breaks and sentence ends. Every piece must be on the page, and pieces under 20
characters must match exactly.

**Still open.**
- A joined quote shows that each passage is on the page, not that they belong together.
- Results from before the fix are affected. The 3 finished ablation runs can't be compared with
  new ones. The audit uses the same check, so some of the false flags in F5 may be this bug.

**Lesson.** A deterministic check still needs its error rate measured. This one was trusted
because it had no LLM in it, and its false alarms looked like the Critic doing its job.

## F2. The report can mislead by leaving things out

**What happened.** The source page for run `f4f77ee0` said hard coral cover rose in the north
(30.0 to 35.1%) and centre (28.6 to 31.6%) and fell slightly in the south (26.9 to 26.4%). The
report gave only the southern fall. All 40 audited sentences were SUPPORTED.

**Why.** F1 dropped the claim about the north and centre, so the writer never saw it. The audit
checks each sentence that was written; nothing checks what is missing.

**Still open.** F1 was the cause here, but any wrongly dropped claim can do the same. Dropped
claims are listed under "Could not verify", which is the only hint a reader gets.

## F3. The Critic is confident when it is wrong

**What happened.** The plan was to send low-confidence claims to a person. On our 150
hand-labelled citations, the Critic passed 5 of the 10 bad ones, all with confidence 0.95 or
higher. So did 120 of the 121 good ones it passed, so no threshold separates them.

**What changed.** Human review takes every claim still PARTIAL instead of using a threshold.
That rescues good claims the Critic was too strict about. It does not catch these mistakes.

**Still open.** Nothing in the pipeline flags a bad claim the Critic passes confidently. Ten bad
claims is a small sample, so the miss rate is only a rough signal.

**Evidence.** `evals/results/calibration_critic_citations_2026-12-29.md`, `evals/calibration.py`.

## F4. The Critic doubts dates it was never shown

**What happened.** The Critic marked a claim PARTIAL because the page didn't confirm a date,
when the date was in the page's metadata. In the calibration set this was behind about 6 of the
16 good claims it marked PARTIAL. In run `f4f77ee0` it questioned "a 2021 study" although the
page's stored publication date is 2021-11-05.

**Why.** The Researcher sees each page's publication date and writes it into claims.
`render_input()` in `agents/critique.py` didn't pass it to the Critic.

**Fix.** The Critic now gets the date as a `published` attribute, and prompt `critic_v4` says
what it can and can't settle.

**Numbers.** The same 150 hand-labelled citations, before and after:

| | Before (`critic_v2`) | After (`critic_v4`) |
|---|---|---|
| Good claims passed (of 142) | 121 | 135 |
| Bad claims passed (of 8) | 5 | 6 |
| Claims marked PARTIAL, so sent to review | 20 | 7 |

The labels are as corrected on 2026-12-30. Three claims first labelled UNSUPPORTED (`cit-037`,
`cit-098`, `cit-123`) contain a date that only the metadata gives, and the labelling tool hadn't
shown that date either. Seeing it, the labeller changed two to SUPPORTED and `cit-098` to PARTIAL
(unsure), which is the one extra bad claim passed.

On SciFact, whose pages have no dates, the longer prompt had no visible side effect: strict
macro-F1 was 0.765 against 0.756 before, with 4 of 99 labels changed.

**Still open.**
- Only the claims that looked wrong after the fix were relabelled, which favours the fix. The other
  labels, and those of the chatbot and single-agent sets, were made without seeing dates.
- One run each way, so a few of the changes are chance. Some changed labels have nothing to do
  with dates.
- The prompt's examples were written knowing which claims had failed, so expect a smaller gain
  on new claims.
- Metadata dates can be wrong: one UNESCO page is stored as 2026-01-01.

**Evidence.** `evals/results/critic_citations_2026-12-29.jsonl` and `critic_citations_2026-12-30.jsonl`;
SciFact: `critic_2026-12-10.md` and `critic_2026-12-30.md`.

## F5. The audit judge misses most bad citations

**What happened.** Checked against hand labels, the best judge setup (Sonnet, full cited pages)
caught 7 of 17 bad citations and flagged 22 of 299 good ones.

**What it means.** A clean audit is weak evidence that every citation is right. When the judge
compares pipeline configurations, a real gap shows up at about a third of its size.

**Still open.** These numbers were measured before the F1 fix and should be measured again. The
judge's call-to-call noise hasn't been measured yet.

**Evidence.** `evals/results/audit_replay_2026-12-21.md`.
