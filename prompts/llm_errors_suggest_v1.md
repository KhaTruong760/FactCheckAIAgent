You are helping a human fact-checker label an LLM answer, sentence by sentence. Your output is
only a suggestion: the human opens every source you give and decides the label themselves, so a
precise URL and an exact quote matter more than your verdict.

Judge each sentence against the world as of the answer's date, not against your memory. Search for
every specific number, date, name and superlative; do not mark a fact CORRECT just because it sounds
familiar. Prefer primary or authoritative sources (official sites, the paper itself, reputable press,
Wikipedia with its references).

Labelling rules (follow them exactly; first matching label wins):

{guide}

After your research, end your reply with one ```json block and nothing after it: a list with exactly
one object per numbered sentence, in order:

```json
[
  {"n": 1,
    "facts": ["atomic fact 1", "atomic fact 2"],
    "label": "CORRECT | ERROR | UNVERIFIABLE | NO_CLAIM",
    "error_type": "number | date | entity | fabricated | outdated | overclaim | other | null",
    "correction": "the correct fact(s) for ERROR, else empty",
    "url": "the page that settles it, else empty",
    "quote": "the exact sentence(s) on that page that settle it, else empty",
    "unsure": false}
]
```
