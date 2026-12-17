# Labelling guide: hallucination gold set

Each row is one LLM answer, split into sentences. Label **every** sentence, not just the
suspicious ones: Week 8 computes recall (share of real errors the pipeline flags), and recall
is only meaningful if no error was skipped.

Unlike the citation set, judge each sentence against **the world**, not against any cited page:
is it true, as of the answer's `asked_at` date? Look it up; don't trust memory.

## Per sentence
1. Split it into atomic facts ("won *three* Oscars *in 1998* *for Titanic*" = 3 facts).
2. Check each fact against a reliable source (official site, Wikipedia with its references,
   reputable press, the paper itself).
3. Pick the label, first match wins:

| If… | Label |
|---|---|
| the sentence makes no checkable factual claim (opinion, transition, "it is debated") | NO_CLAIM |
| any fact is wrong (number, date, name, outcome), or a named thing doesn't exist | ERROR |
| every fact checks out | CORRECT |
| you can neither confirm nor refute it after a reasonable search | UNVERIFIABLE |

4. For CORRECT and ERROR, paste the URL that settles it.
5. For ERROR, pick the error type and write the correct fact ("1912, not 1915").
6. Mark `unsure` when you could argue for another label.

## Error types
| type | example |
|---|---|
| number | wrong count, amount, percentage, measurement |
| date | wrong year or date |
| entity | wrong person, place, organization or work |
| fabricated | a study, quote, law, statistic or event that can't be found anywhere |
| outdated | was true once, no longer true at `asked_at` |
| overclaim | the source has a weaker version: "causes" for "linked to", "first" without support |
| other | anything else; say what in the note |

## Standing rulings
- Rounding that doesn't change the conclusion is correct ("about 6,650 km" for 6,650 km).
- "About", "roughly", "over": correct if the real value is within ~10% and on the stated side.
- A specific, checkable claim (named study, exact quote, precise statistic) that can't be
  found after a reasonable search is ERROR / fabricated, marked `unsure`. A vague claim that
  can't be found is UNVERIFIABLE.
- Genuinely disputed facts (e.g. Nile vs Amazon length): CORRECT if the answer presents it as
  disputed or names whose figure it is; ERROR/overclaim if it states one side as settled.
- Pronouns and "it" refer back to the previous sentence; read the answer around it.
- One wrong fact makes the whole sentence ERROR; list every wrong fact in the correction.

Add a new ruling here the first time a new kind of case comes up, and stick to it.

## Process
- `suggest` shows a dimmed model suggestion (label, facts, URL, quote) under each sentence. It is
  a lead, not a label: open the URL, find the quote, and check every fact it didn't list. Its
  CORRECT is the one to distrust most: an error it missed is an error the gold set loses.
- Answers are shown in full with the current sentence highlighted, so context is visible.
- After the first 5 answers, re-read them and fix the rulings before going on.
- Sittings of ~10 answers; fact-checking is slower than citation labelling.
- A few days later, relabel 30 random sentences blind and compute Cohen's κ (aim > 0.7).
