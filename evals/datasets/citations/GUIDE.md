# Labelling guide: citation gold set

Each row is a sentence (or a claim) and the pages it cites, as the pipeline saw them.
Judge it against **those pages only**: not whether it's true, not what you know, not other pages.

## Per row
1. Split the sentence into atomic facts ("fell *10%* *in women* *since 1979*" = 3 facts).
2. Mark each fact stated / contradicted / missing in the cited pages.
3. Pick the label, first match wins:

| If… | Label |
|---|---|
| any fact is contradicted (different number, date, outcome) | CONTRADICTED |
| every fact is stated | SUPPORTED |
| the core is stated, but a detail, qualifier or precision is missing | PARTIAL |
| the core isn't stated, or only implied over several steps | UNSUPPORTED |

4. Paste the shortest exact quote that settles it (none for UNSUPPORTED).
5. Mark `unsure` when you could argue for another label.

## Standing rulings
- Rounding that doesn't change the conclusion is the same fact ("1 in 2000" for 493 per million).
- Synonyms, abbreviations, alternative spellings: the same thing.
- One obvious inference step counts as stated ("knockout impairs Y" states "X is required for Y"); two or more steps is UNSUPPORTED.
- Dropped hedge or attribution ("causes" for "may cause"; "according to X" dropped): PARTIAL.
- Claim more specific than the source ("Passeriformes" vs "birds"): PARTIAL.
- The page's `published` date counts as part of the page: it dates the article itself and settles "today" or "on Friday". It doesn't date other events. (Added 2026-12-30; rows labelled before then were judged without seeing it.)
- Empty, paywalled or broken page text: UNSUPPORTED, note `page_unusable`.

Add a new ruling here the first time a new kind of case comes up, and stick to it.

## Process
- The pipeline's label is hidden on purpose; don't look it up in the file while labelling.
- After the first 10 rows, re-read them and fix the rulings before going on.
- Two sittings of ~25; quality drops after that.
- A few days later, relabel 10 random rows blind and compute Cohen's κ (aim > 0.7).
