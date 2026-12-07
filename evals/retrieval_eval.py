"""Retrieval eval: recall@1, recall@5 and MRR@10 on hand-made queries, per search config.

    python -m evals.retrieval_eval            # writes evals/results/retrieval_<date>.md

A result counts as relevant if its chunk contains one of the query's answer
strings, so the labels don't depend on chunk boundaries and survive changes to
the chunker. Uses the real local models (downloaded on first run).
"""
import argparse
import json
import time
from datetime import date, datetime, timezone
from pathlib import Path

from evals.metrics import mean, recall_at_k, reciprocal_rank
from retrieval.credibility import domain_score
from retrieval.index import EvidenceIndex
from retrieval.models import EMBED_MODEL, RERANK_MODEL, default_embedder, default_reranker
from schemas import Evidence

DATA = Path(__file__).parent / "datasets" / "retrieval"
RESULTS = Path(__file__).parent / "results"

# (name, search mode, rerank)
CONFIGS = [
    ("bm25", "bm25", False),
    ("dense", "dense", False),
    ("hybrid", "hybrid", False),
    ("bm25 + rerank", "bm25", True),
    ("hybrid + rerank", "hybrid", True),
]


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def build_index(corpus: list[dict]) -> EvidenceIndex:
    now = datetime.now(timezone.utc)
    return EvidenceIndex(default_embedder(), default_reranker()).add_all(
        Evidence(id=d["id"], url=d["url"], title=d["title"], published_at=None, retrieved_at=now,
                 text=d["text"], domain_score=domain_score(d["url"]))
        for d in corpus
    )


def is_relevant(text: str, answers: list[str]) -> bool:
    return any(a.lower() in text.lower() for a in answers)


def evaluate(index: EvidenceIndex, queries: list[dict], mode: str, rerank: bool) -> dict:
    r1, r5, rr, latencies, misses = [], [], [], [], []
    for q in queries:
        start = time.perf_counter()
        hits = index.search(q["query"], k=10, mode=mode, rerank=rerank)
        latencies.append(time.perf_counter() - start)
        rel = [is_relevant(h.chunk.text, q["answers"]) for h in hits]
        r1.append(recall_at_k(rel, 1))
        r5.append(recall_at_k(rel, 5))
        rr.append(reciprocal_rank(rel, 10))
        if not rel[:1] or not rel[0]:
            top = hits[0].chunk.text[:90].replace("\n", " ") if hits else "(nothing)"
            misses.append((q["id"], q["query"], rr[-1], top))
    latencies.sort()
    return {"recall@1": mean(r1), "recall@5": mean(r5), "mrr@10": mean(rr),
            "p50_ms": 1000 * latencies[len(latencies) // 2], "misses": misses}


def render(results: dict[str, dict], n_queries: int, n_chunks: int) -> str:
    lines = [
        f"# Retrieval eval, {date.today().isoformat()}",
        "",
        f"{n_queries} queries over {n_chunks} chunks (`evals/datasets/retrieval`). "
        f"Embedder `{EMBED_MODEL}`, reranker `{RERANK_MODEL}`.",
        "",
        "| config | recall@1 | recall@5 | MRR@10 | p50 latency |",
        "|---|---|---|---|---|",
    ]
    for name, r in results.items():
        lines.append(f"| {name} | {r['recall@1']:.2f} | {r['recall@5']:.2f} | {r['mrr@10']:.3f} "
                     f"| {r['p50_ms']:.0f} ms |")
    lines += ["", "## Queries where the top result was wrong", ""]
    for name, r in results.items():
        if r["misses"]:
            lines.append(f"**{name}**")
            lines += [f"- {qid} (RR {score:.2f}) \"{query}\" -> top: \"{top}...\""
                      for qid, query, score, top in r["misses"]]
            lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=RESULTS / f"retrieval_{date.today().isoformat()}.md")
    args = p.parse_args(argv)

    corpus, queries = load_jsonl(DATA / "corpus.jsonl"), load_jsonl(DATA / "queries.jsonl")
    index = build_index(corpus)
    index.search("warm up", rerank=True)  # load both models before timing anything
    results = {name: evaluate(index, queries, mode, rerank) for name, mode, rerank in CONFIGS}

    report = render(results, len(queries), len(index))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report)
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
