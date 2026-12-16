"""Audit replay: rerun Audit on the hand-labelled citation rows with each passage search.

    python -m evals.audit_replay              # writes evals/results/audit_replay_<date>.md and .jsonl
    python -m evals.audit_replay --limit 20   # quick smoke run

Each labelled row (pipeline, chatbot, single agent) is one cited sentence and the pages
it cites, so Audit can judge it offline: no search, no fetching, only the audit model.
Rows are batched by run, as Audit sees a report's sentences together. Every config gets
the same batches, and the human label is the gold answer.

The model's labels vary a little from call to call, so the report also counts label
changes on sentences whose passages did not change: that is the noise floor any
difference between configs has to clear.
"""
import argparse
import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

from agents.audit import gather_passages, judge_sentences
from evals.citations import read_rows
from graph.context import RunContext
from retrieval.credibility import domain_score
from schemas import Claim, Evidence, Usage

ROWS = Path(__file__).parent / "datasets" / "citations"
SOURCES = {"pipeline": "citations.jsonl", "chatbot": "chatbot.jsonl", "single_agent": "single_agent.jsonl"}
RESULTS = Path(__file__).parent / "results"
BATCH = 25  # sentences per audit call; a real report has about this many

# (name, search mode, rerank): what Audit used before DECISIONS.md D7, and what it uses now
CONFIGS = [("hybrid + MiniLM (before)", "hybrid", True), ("bm25 (now)", "bm25", False)]


def load_rows(limit: int | None) -> list[dict]:
    rows = [dict(r, source=source) for source, name in SOURCES.items()
            for r in read_rows(ROWS / name) if r.get("label")]
    return rows[:limit]


def batches(rows: list[dict]) -> list[list[dict]]:
    by_run: dict[tuple, list[dict]] = {}
    for r in rows:
        by_run.setdefault((r["source"], r["run_id"]), []).append(r)
    return [group[i:i + BATCH] for group in by_run.values() for i in range(0, len(group), BATCH)]


def audit_inputs(batch: list[dict]) -> tuple[list[str], dict[str, Claim], dict[str, Evidence]]:
    """Each row as a sentence citing a claim that rests on the row's pages."""
    now = datetime.now(timezone.utc)
    evidence = {p["id"]: Evidence(id=p["id"], url=p["url"], title=p["title"], published_at=None, retrieved_at=now,
                                  text=p["text"], domain_score=domain_score(p["url"]))
                for r in batch for p in r["pages"]}
    claims = {f"r{i}": Claim(id=f"r{i}", text=r["text"], evidence_ids=r["evidence_ids"], sub_question_id="replay")
              for i, r in enumerate(batch)}
    return [f"{r['text']} [claim:r{i}]" for i, r in enumerate(batch)], claims, evidence


def audit_batch(batch: list[dict], model_id: str, mode: str, rerank: bool) -> tuple[list[dict], Usage]:
    """Audit's label, page and quote for each row, in row order, plus the passage texts it was
    given (to tell changes caused by retrieval from the model's own variance)."""
    texts, claims, evidence = audit_inputs(batch)
    sentences, passages = gather_passages(texts, claims, evidence, mode=mode, rerank=rerank)
    verdicts, usage = judge_sentences(sentences, passages, evidence, model_id)
    by_index = {v.sentence_index: v for v in verdicts}
    return [{"label": by_index[i].label, "evidence_id": by_index[i].evidence_id, "quote": by_index[i].quote,
             "passages": sorted(passages[p].text for p in sentences[i].passage_ids)}
            for i in range(len(batch))], usage


def score(records: list[dict], name: str) -> dict:
    """Agreement with the human label: exact, and on supported vs not (what Audit acts on)."""
    gold = [r["label"] for r in records]
    pred = [r[name]["label"] for r in records]
    flagged_gold = [g != "SUPPORTED" for g in gold]
    flagged_pred = [p != "SUPPORTED" for p in pred]
    tp = sum(g and p for g, p in zip(flagged_gold, flagged_pred))
    return {"n": len(records),
            "exact": sum(g == p for g, p in zip(gold, pred)) / len(records),
            "binary": sum(g == p for g, p in zip(flagged_gold, flagged_pred)) / len(records),
            "false_flags": sum(p and not g for g, p in zip(flagged_gold, flagged_pred)),
            "caught": tp, "bad": sum(flagged_gold)}


def render(records: list[dict], usage: dict[str, Usage], model_id: str) -> str:
    names = [c[0] for c in CONFIGS]
    lines = [f"# Audit replay, {date.today().isoformat()}", "",
             f"{len(records)} hand-labelled cited sentences, audit model `{model_id}`. "
             "Gold is the human label; *flagged* means any label other than SUPPORTED.", "",
             "| config | exact agreement | supported-vs-not agreement | false flags (gold SUPPORTED) "
             "| bad citations caught | cost |", "|---|---|---|---|---|---|"]
    for name in names:
        s = score(records, name)
        lines.append(f"| {name} | {s['exact']:.3f} | {s['binary']:.3f} | {s['false_flags']} "
                     f"| {s['caught']} / {s['bad']} | ${usage[name].cost_usd:.2f} |")

    sources = sorted({r["source"] for r in records})
    lines += ["", "## Supported-vs-not agreement per source", "",
              "| config | " + " | ".join(f"{s} (n={sum(r['source'] == s for r in records)})" for s in sources) + " |",
              "|---|" + "---|" * len(sources)]
    for name in names:
        cells = [score([r for r in records if r["source"] == s], name)["binary"] for s in sources]
        lines.append(f"| {name} | " + " | ".join(f"{c:.3f}" for c in cells) + " |")

    a, b = names
    same = [r for r in records if r["same_passages"]]
    diff = [r for r in records if not r["same_passages"]]
    def changed(rs):
        return sum(r[a]["label"] != r[b]["label"] for r in rs)
    lines += ["", "## Is the difference more than noise?", "",
              f"- Passages identical in both configs: {len(same)} sentences, label changed on {changed(same)} "
              f"({changed(same) / max(len(same), 1):.1%}). Retrieval can't explain these; it's the model's variance.",
              f"- Passages differ: {len(diff)} sentences, label changed on {changed(diff)} "
              f"({changed(diff) / max(len(diff), 1):.1%}).", ""]
    moves = Counter((r[a]["label"], r[b]["label"], r["label"]) for r in diff if r[a]["label"] != r[b]["label"])
    if moves:
        lines += ["Label changes where passages differ (before → now, human label):", ""]
        lines += [f"- {x} → {y} (gold {g}): {n}" for (x, y, g), n in moves.most_common()]

    lines += ["", "## Rows where a config disagrees with the human label", ""]
    for name in names:
        wrong = [r for r in records if (r[name]["label"] != "SUPPORTED") != (r["label"] != "SUPPORTED")]
        lines.append(f"<details><summary><b>{name}</b> ({len(wrong)})</summary>\n")
        lines += [f"- {r['id']} [{r['source']}] gold {r['label']}, audit {r[name]['label']}"
                  f"{'' if r['same_passages'] else ' (passages differ)'}: \"{r['text'][:120]}\"" for r in wrong]
        lines.append("\n</details>\n")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", default=RunContext().audit_model)
    p.add_argument("--limit", type=int, default=None, help="only the first N labelled rows")
    p.add_argument("--out", type=Path, default=RESULTS / f"audit_replay_{date.today().isoformat()}.md")
    args = p.parse_args(argv)

    records: list[dict] = []
    usage = {name: Usage() for name, _, _ in CONFIGS}
    groups = batches(load_rows(args.limit))
    for n, batch in enumerate(groups, 1):
        recs = [{k: r[k] for k in ("id", "source", "run_id", "text", "label")} for r in batch]
        for name, mode, rerank in CONFIGS:
            labels, u = audit_batch(batch, args.model, mode, rerank)
            usage[name] += u
            for rec, lab in zip(recs, labels):
                rec[name] = lab
        for rec in recs:
            rec["same_passages"] = len({tuple(rec[name].pop("passages")) for name, _, _ in CONFIGS}) == 1
        records += recs
        print(f"batch {n}/{len(groups)}: {len(batch)} rows", flush=True)

    report = render(records, usage, args.model)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report)
    args.out.with_suffix(".jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
