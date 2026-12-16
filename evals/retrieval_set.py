"""Build the hard retrieval eval set from the hand-labelled citation gold set.

    python -m evals.retrieval_set     # -> evals/datasets/retrieval_hard/{corpus,queries}.jsonl

Each labelled SUPPORTED or PARTIAL row is a claim-style sentence, the page it cites
and the exact quote on that page that backs it, so it's a retrieval query with a
known gold passage. The corpus is every page the three systems cited, as they saw
them. That makes the set much harder than the hand-made one in `retrieval/`
(real web pages, thousands of chunks, claim-style queries), which is what the
reranker ablation (DECISIONS.md D3) needs.

The gold passage is stored as a character span on its page, not just as text, so
relevance doesn't depend on where the chunker cuts.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).parent / "datasets"
SOURCES = {  # system name -> labelled citation file
    "pipeline": DATA / "citations" / "citations.jsonl",
    "single_agent": DATA / "citations" / "single_agent.jsonl",
    "chatbot": DATA / "citations" / "chatbot.jsonl",
}
OUT = DATA / "retrieval_hard"
USABLE = {"SUPPORTED", "PARTIAL"}  # only these have a quote that states the sentence


def find_span(quote: str, text: str) -> tuple[int, int] | None:
    """Character span of quote in text, ignoring case and differences in whitespace."""
    words = quote.split()
    if not words:
        return None
    m = re.search(r"\s+".join(map(re.escape, words)), text, re.IGNORECASE)
    return (m.start(), m.end()) if m else None


def build(sources: dict[str, Path]) -> tuple[list[dict], list[dict], Counter]:
    """(corpus, queries, skipped reasons). Pages are de-duplicated by URL; a query's
    evidence_id always points at the kept copy."""
    pages: dict[str, dict] = {}  # url -> corpus doc
    queries: list[dict] = []
    skipped: Counter = Counter()
    for source, path in sources.items():
        for row in (json.loads(line) for line in path.read_text().splitlines() if line.strip()):
            for p in row["pages"]:
                doc = pages.setdefault(p["url"], {"id": p["id"], "url": p["url"], "title": p["title"],
                                                  "text": p["text"], "topics": []})
                if row["topic"] not in doc["topics"]:
                    doc["topics"].append(row["topic"])
            if row.get("label") not in USABLE:
                skipped["not SUPPORTED/PARTIAL"] += 1
                continue
            if not row.get("quote"):
                skipped["no quote"] += 1
                continue
            page = next((p for p in row["pages"] if p["id"] == row.get("evidence_id")), None)
            if page is None:
                skipped["cited page missing"] += 1
                continue
            span = find_span(row["quote"], page["text"])
            if span is None:
                skipped["quote not on page"] += 1
                continue
            queries.append({"id": row["id"], "source": source, "topic": row["topic"], "query": row["text"],
                            "answers": [row["quote"]], "evidence_id": pages[page["url"]]["id"],
                            "span": list(span), "label": row["label"]})
    return list(pages.values()), queries, skipped


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args(argv)

    corpus, queries, skipped = build(SOURCES)
    args.out.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.out / "corpus.jsonl", corpus)
    write_jsonl(args.out / "queries.jsonl", queries)

    print(f"{len(corpus)} pages, {len(queries)} queries -> {args.out}")
    for source, n in Counter(q["source"] for q in queries).items():
        print(f"  {source}: {n}")
    for reason, n in skipped.most_common():
        print(f"  skipped ({reason}): {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
