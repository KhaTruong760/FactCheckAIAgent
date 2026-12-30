"""Retrieval eval: recall@1, recall@5 and MRR@10 per search config and reranker.

    python -m evals.retrieval_eval            # hand-made set, writes evals/results/retrieval_<date>.md
    python -m evals.retrieval_eval --data evals/datasets/retrieval_hard \\
        --rerankers Xenova/ms-marco-MiniLM-L-12-v2 BAAI/bge-reranker-base   # reranker ablation (D3)
    python -m evals.retrieval_eval --data evals/datasets/retrieval_hard \
        --embedder BAAI/bge-base-en-v1.5 --bm25-weights 2 3       # embedder and fusion-weight ablations

A result counts as relevant if its chunk contains one of the query's answer
strings, so the labels don't depend on chunk boundaries and survive changes to
the chunker. Queries from `evals.retrieval_set` also carry the gold quote's
character span on its page; a chunk covering at least half of that span counts
too, since a long quote can be cut across two chunks.

--scope topic (the default) searches only the pages cited for the query's topic,
like a real run's index; --scope all searches the whole corpus. The hand-made set
has no topics, so it always searches everything. Uses the real local models
(downloaded on first run).
"""
import argparse
import json
import time
from datetime import date, datetime, timezone
from pathlib import Path

from agents.ground_check import passage_matches
from evals.metrics import mean, recall_at_k, reciprocal_rank
from retrieval.credibility import domain_score
from retrieval.index import Chunk, EvidenceIndex
from retrieval.models import EMBED_MODEL, RERANK_MODEL, FastEmbedder, FastReranker, Reranker
from schemas import Evidence

DATA = Path(__file__).parent / "datasets" / "retrieval"
RESULTS = Path(__file__).parent / "results"
SPAN_OVERLAP = 0.5  # share of the gold span a chunk must cover to count as relevant

# (name, search mode); then one "hybrid (bm25 x<w>)" config per --bm25-weights entry,
# and "bm25 + <reranker>" and "hybrid + <reranker>" per --rerankers entry
BASE_CONFIGS = [("bm25", "bm25"), ("dense", "dense"), ("hybrid", "hybrid")]
RERANKED_MODES = ["bm25", "hybrid"]


class SwitchableReranker:
    """Lets one index (chunked and embedded once) be searched with each reranker in turn."""
    def __init__(self):
        self.current: Reranker | None = None

    def score(self, query: str, passages: list[str]) -> list[float]:
        return self.current.score(query, passages)


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def build_index(corpus: list[dict], reranker: Reranker, embedder: str = EMBED_MODEL) -> EvidenceIndex:
    now = datetime.now(timezone.utc)
    return EvidenceIndex(FastEmbedder(embedder), reranker).add_all(
        Evidence(id=d["id"], url=d["url"], title=d["title"], published_at=None, retrieved_at=now,
                 text=d["text"], domain_score=domain_score(d["url"]))
        for d in corpus
    )


def is_relevant(chunk: Chunk, q: dict) -> bool:
    if "span" not in q:  # hand-made set: short answer strings, matched exactly
        return any(a.lower() in chunk.text.lower() for a in q["answers"])
    start, end = q["span"]
    if chunk.evidence_id == q["evidence_id"]:
        covered = min(end, chunk.end) - max(start, chunk.start)
        if covered >= SPAN_OVERLAP * (end - start):
            return True
    # the same passage on a page kept in place of a near-duplicate of the gold page
    return any(len(a) <= len(chunk.text) and passage_matches(a, chunk.text) for a in q["answers"])


def scope_of(q: dict, pages_by_topic: dict[str, list[str]], scope: str) -> list[str] | None:
    """Evidence ids to search for q, or None for the whole index."""
    if scope == "all" or "topic" not in q:
        return None
    return pages_by_topic[q["topic"]]


def reachable(index: EvidenceIndex, queries: list[dict], pages_by_topic: dict[str, list[str]],
              scope: str) -> tuple[list[dict], list[dict]]:
    """Split queries into those with a relevant chunk in their search scope and those without
    (e.g. the gold chunk was dropped as a near-duplicate of a chunk on another topic's page)."""
    chunks = index.chunks()
    ok, dropped = [], []
    for q in queries:
        allowed = scope_of(q, pages_by_topic, scope)
        pool = chunks if allowed is None else [c for c in chunks if c.evidence_id in set(allowed)]
        (ok if any(is_relevant(c, q) for c in pool) else dropped).append(q)
    return ok, dropped


def evaluate(index: EvidenceIndex, queries: list[dict], pages_by_topic: dict[str, list[str]],
             scope: str, mode: str, rerank: bool, bm25_weight: float = 1.0) -> list[dict]:
    """One record per query: r1, r5, rr, latency (s), and the top chunk if it was wrong."""
    records = []
    for q in queries:
        start = time.perf_counter()
        hits = index.search(q["query"], k=10, mode=mode, rerank=rerank, bm25_weight=bm25_weight,
                            evidence_ids=scope_of(q, pages_by_topic, scope))
        latency = time.perf_counter() - start
        rel = [is_relevant(h.chunk, q) for h in hits]
        top = hits[0].chunk.text[:90].replace("\n", " ") if hits else "(nothing)"
        records.append({"q": q, "r1": recall_at_k(rel, 1), "r5": recall_at_k(rel, 5),
                        "rr": reciprocal_rank(rel, 10), "latency": latency,
                        "miss": None if rel[:1] == [True] else top})
    return records


def summarize(records: list[dict]) -> dict:
    latencies = sorted(r["latency"] for r in records)
    return {"n": len(records), "recall@1": mean([r["r1"] for r in records]),
            "recall@5": mean([r["r5"] for r in records]), "mrr@10": mean([r["rr"] for r in records]),
            "p50_ms": 1000 * latencies[len(latencies) // 2] if latencies else 0.0}


def render(results: dict[str, list[dict]], data: Path, scope: str, n_chunks: int,
           rerankers: list[str], dropped: list[dict], embedder: str = EMBED_MODEL) -> str:
    n_queries = len(next(iter(results.values())))
    lines = [
        f"# Retrieval eval, {date.today().isoformat()}",
        "",
        f"{n_queries} queries over {n_chunks} chunks (`{data}`), scope `{scope}`. "
        f"Embedder `{embedder}`, rerankers {', '.join(f'`{r}`' for r in rerankers)}.",
    ]
    if dropped:
        lines.append(f"{len(dropped)} queries dropped: no relevant chunk in their search scope after "
                     f"de-duplication ({', '.join(q['id'] for q in dropped)}).")
    lines += ["", "| config | recall@1 | recall@5 | MRR@10 | p50 latency |", "|---|---|---|---|---|"]
    for name, recs in results.items():
        s = summarize(recs)
        lines.append(f"| {name} | {s['recall@1']:.2f} | {s['recall@5']:.2f} | {s['mrr@10']:.3f} "
                     f"| {s['p50_ms']:.0f} ms |")

    first = next(iter(results.values()))
    sources = sorted({r["q"]["source"] for r in first if "source" in r["q"]})
    if len(sources) > 1:  # so one system's citation style can't carry the average
        counts = {s: sum(r["q"].get("source") == s for r in first) for s in sources}
        lines += ["", "## Per source (MRR@10)", "",
                  "| config | " + " | ".join(f"{s} (n={counts[s]})" for s in sources) + " |",
                  "|---|" + "---|" * len(sources)]
        for name, recs in results.items():
            cells = [summarize([r for r in recs if r["q"].get("source") == s])["mrr@10"] for s in sources]
            lines.append(f"| {name} | " + " | ".join(f"{c:.3f}" for c in cells) + " |")

    lines += ["", "## Queries where the top result was wrong", ""]
    for name, recs in results.items():
        misses = [r for r in recs if r["miss"] is not None]
        if misses:
            lines.append(f"<details><summary><b>{name}</b> ({len(misses)})</summary>\n")
            lines += [f"- {r['q']['id']} (RR {r['rr']:.2f}) \"{r['q']['query'][:120]}\" -> top: \"{r['miss']}...\""
                      for r in misses]
            lines.append("\n</details>\n")
    return "\n".join(lines) + "\n"


def short_name(model: str) -> str:
    return model.split("/")[-1]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", type=Path, default=DATA, help="directory with corpus.jsonl and queries.jsonl")
    p.add_argument("--rerankers", nargs="+", default=[RERANK_MODEL], help="fastembed cross-encoder names")
    p.add_argument("--embedder", default=EMBED_MODEL, help="fastembed embedding model name")
    p.add_argument("--bm25-weights", nargs="*", type=float, default=[],
                   help="extra unreranked hybrid configs with BM25's fusion vote scaled by each weight")
    p.add_argument("--scope", choices=["topic", "all"], default="topic")
    p.add_argument("--limit", type=int, default=None, help="only the first N queries")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    if args.out is None:
        stem = "retrieval" if args.data == DATA else args.data.name
        args.out = RESULTS / f"{stem}_{date.today().isoformat()}.md"

    corpus, queries = load_jsonl(args.data / "corpus.jsonl"), load_jsonl(args.data / "queries.jsonl")
    queries = queries[:args.limit]
    pages_by_topic: dict[str, list[str]] = {}
    for d in corpus:
        for t in d.get("topics", []):
            pages_by_topic.setdefault(t, []).append(d["id"])

    switch = SwitchableReranker()
    index = build_index(corpus, switch, args.embedder)
    queries, dropped = reachable(index, queries, pages_by_topic, args.scope)
    index.search("warm up", mode="dense", rerank=False)  # embed every chunk before timing anything

    results: dict[str, list[dict]] = {}
    for name, mode in BASE_CONFIGS:
        results[name] = evaluate(index, queries, pages_by_topic, args.scope, mode, rerank=False)
        print(f"{name}: {summarize(results[name])}")
    for w in args.bm25_weights:
        name = f"hybrid (bm25 x{w:g})"
        results[name] = evaluate(index, queries, pages_by_topic, args.scope, "hybrid", rerank=False, bm25_weight=w)
        print(f"{name}: {summarize(results[name])}")
    for model in args.rerankers:
        switch.current = FastReranker(model)
        index.search("warm up", rerank=True)  # load the model (and embed every chunk) before timing
        for mode in RERANKED_MODES:
            name = f"{mode} + {short_name(model)}"
            results[name] = evaluate(index, queries, pages_by_topic, args.scope, mode, rerank=True)
            print(f"{name}: {summarize(results[name])}")

    report = render(results, args.data, args.scope, len(index), args.rerankers, dropped, args.embedder)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report)
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
