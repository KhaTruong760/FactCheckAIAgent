"""Week 5 ablations: the full pipeline under each config on the same topics, scored by the D8 judge.

    export FACTCHECK_HTTP_CACHE=evals/cache/http.sqlite
    python -m evals.ablations run                          # every config x topic not run yet
    python -m evals.ablations run --configs default no-critic --topics "The Nile is the longest river"
    python -m evals.ablations judge                        # score every finished run not judged yet
    python -m evals.ablations report                       # writes evals/results/ablations_<date>.md

Three steps so the expensive part can stop and continue: `run` appends one row per finished
run to evals/results/ablations_runs.jsonl (cost, latency, rounds used), with its checkpoints
and traces under evals/cache/ablations/; `judge` labels every cited sentence of each final
report against its full cited pages (DECISIONS.md D8) and appends to ablations_judged.jsonl;
`report` turns both into the quality vs cost vs latency table.

Every config differs from the default in one thing. The cost cap is lifted for all of them
(BASE), or it would stop revision rounds and blur the max_rounds sweep. `sequential` is the
default with research branches run one at a time, for the parallel vs sequential latency
comparison. Runs go one at a time so their latencies don't compete for the API.

With the HTTP cache on, searches and pages one config already fetched replay for the next,
so configs see the same web; the first run of a topic pays the live fetch latency. Search
queries are written by the model and vary between runs, so hits are partial either way.
"""
import argparse
import json
import statistics
import sys
import time
import uuid
from dataclasses import replace
from datetime import date
from pathlib import Path

from agents.audit import judge_sentences, page_passages, split_sentences
from app import run
from evals.citations import read_rows, wilson
from graph.builder import build_graph
from graph.checkpoint import sqlite_checkpointer
from graph.context import RunContext
from graph.trace import JsonlTrace
from schemas import Usage

RESULTS = Path(__file__).parent / "results"
RUNS = RESULTS / "ablations_runs.jsonl"
JUDGED = RESULTS / "ablations_judged.jsonl"
RUNS_DIR = Path(__file__).parent / "cache" / "ablations"  # checkpoints and traces; gitignored
CITATIONS = Path(__file__).parent / "datasets" / "citations" / "citations.jsonl"
JUDGE_MODEL = "claude-sonnet-5-5"  # D8: Sonnet with full pages

BASE = {"max_cost_usd": 5.00}
# name -> (RunContext overrides on top of BASE, max_concurrency)
CONFIGS = {
    "default": ({}, None),                     # Critic on, max_rounds 2, Haiku Critic
    "no-critic": ({"critic": False}, None),
    "rounds-0": ({"max_rounds": 0}, None),
    "rounds-1": ({"max_rounds": 1}, None),
    "rounds-3": ({"max_rounds": 3}, None),
    "sonnet-critic": ({"critic_model": "claude-sonnet-5-5"}, None),
    "sequential": ({}, 1),
}
# D8 replay (2026-12-21): how far to trust the judge's labels
JUDGE_FALSE_FLAGS, JUDGE_SUPPORTED = 22, 299
JUDGE_CAUGHT, JUDGE_BAD = 7, 17

NODES = None  # app.run's default (the real nodes); tests swap in stubs


def gold_topics() -> list[str]:
    """The topics of the hand-labelled pipeline runs, so judge and human labels share ground."""
    return sorted({r["topic"] for r in read_rows(CITATIONS)})


def context(name: str) -> RunContext:
    return replace(RunContext(), **BASE, **CONFIGS[name][0])


# --- run ---

def run_one(name: str, topic: str, runs_dir: Path) -> dict:
    """One pipeline run; the row records what the report needs except the judge's labels."""
    run_id = uuid.uuid4().hex[:8]
    start = time.monotonic()
    with sqlite_checkpointer(runs_dir / "checkpoints.sqlite") as cp, JsonlTrace(runs_dir / f"{run_id}.jsonl") as trace:
        state, by_node = run(topic, context(name), run_id=run_id, nodes=NODES, checkpointer=cp, trace=trace,
                             max_concurrency=CONFIGS[name][1])
    seconds = time.monotonic() - start
    total = sum(by_node.values(), Usage())
    return {"config": name, "topic": topic, "run_id": run_id, "seconds": round(seconds, 1),
            "cost_usd": round(total.cost_usd, 4), "input_tokens": total.input_tokens,
            "cache_read_tokens": total.cache_read_tokens, "output_tokens": total.output_tokens,
            "cost_by_node": {node: round(u.cost_usd, 4) for node, u in by_node.items()},
            "rounds": state["round"], "write_attempts": state["write_attempts"],
            "claims": sum(c is not None for c in state["claims"].values()),
            "unverified": len(state.get("unverified_claim_ids", []))}


def run_all(names: list[str], topics: list[str], runs_dir: Path, out: Path) -> None:
    """Topics outer, configs inner, so a stopped sweep leaves every config with the same topics done."""
    done = {(r["config"], r["topic"]) for r in rows(out) if not r.get("error")}
    todo = [(n, t) for t in topics for n in names if (n, t) not in done]
    print(f"{len(todo)} runs to do, {len(done)} done", file=sys.stderr)
    for i, (name, topic) in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {name}: {topic}", file=sys.stderr, flush=True)
        try:
            row = run_one(name, topic, runs_dir)
        except Exception as e:  # a refusal or failed branch: record it and go on; rerunning retries it
            row = {"config": name, "topic": topic, "error": f"{type(e).__name__}: {e}"}
        append(out, row)
        summary = row.get("error") or f"${row['cost_usd']:.2f}, {row['seconds']:.0f}s, round {row['rounds']}"
        print(f"  {summary}", file=sys.stderr, flush=True)


# --- judge ---

def judge_run(state: dict, model_id: str) -> tuple[list[dict], Usage]:
    """The judge's label for every cited sentence of the final report."""
    texts = split_sentences(state["report"].markdown) if state.get("report") else []
    sentences, passages = page_passages(texts, state["claims"], state["evidence"])
    cited = [s for s in sentences if s.claim_ids]
    if not cited:
        return [], Usage()
    verdicts, usage = judge_sentences(cited, passages, state["evidence"], model_id)
    return [{"index": v.sentence_index, "label": v.label, "text": v.text, "evidence_id": v.evidence_id,
             "quote": v.quote} for v in verdicts], usage


def judge_all(runs: Path, out: Path, runs_dir: Path, model_id: str) -> None:
    judged = {r["run_id"] for r in rows(out)}
    todo = [r for r in rows(runs) if not r.get("error") and r["run_id"] not in judged]
    print(f"{len(todo)} runs to judge", file=sys.stderr)
    with sqlite_checkpointer(runs_dir / "checkpoints.sqlite") as cp:
        graph = build_graph(checkpointer=cp)
        for i, row in enumerate(todo, 1):
            state = graph.get_state({"configurable": {"thread_id": row["run_id"]}}).values
            sentences, usage = judge_run(state, model_id)
            append(out, {"run_id": row["run_id"], "config": row["config"], "topic": row["topic"],
                         "judge_model": model_id, "judge_cost_usd": round(usage.cost_usd, 4), "sentences": sentences})
            print(f"[{i}/{len(todo)}] {row['config']}: {len(sentences)} sentences, ${usage.cost_usd:.2f}",
                  file=sys.stderr, flush=True)


# --- report ---

def summarize(runs: list[dict], judged: list[dict]) -> dict[str, dict]:
    """Per config: citation precision (strict, D4), coverage, cost, latency and rounds."""
    labels = {j["run_id"]: [s["label"] for s in j["sentences"]] for j in judged}
    out = {}
    for name in dict.fromkeys(r["config"] for r in runs):
        ok = [r for r in runs if r["config"] == name and not r.get("error")]
        scored = [r for r in ok if r["run_id"] in labels]
        sents = [lab for r in scored for lab in labels[r["run_id"]]]
        supported = sum(lab == "SUPPORTED" for lab in sents)
        out[name] = {
            "runs": len(ok), "failed": sum(r["config"] == name and bool(r.get("error")) for r in runs),
            "judged": len(scored), "sentences": len(sents),
            "precision": supported / len(sents) if sents else None,
            "ci": wilson(supported, len(sents)) if sents else None,
            "coverage": len(sents) / len(scored) if scored else None,
            "cost": statistics.mean(r["cost_usd"] for r in ok) if ok else None,
            "p50_seconds": statistics.median(r["seconds"] for r in ok) if ok else None,
            "rounds": statistics.mean(r["rounds"] for r in ok) if ok else None,
            "cached": (sum(r["cache_read_tokens"] for r in ok) / max(sum(r["input_tokens"] for r in ok), 1))
                      if ok else None,
        }
    return out


def headline(stats: dict[str, dict], a: str, b: str, what: str) -> str | None:
    """'what adds +X points of citation precision at +Y% cost' for config a over config b."""
    sa, sb = stats.get(a), stats.get(b)
    if not (sa and sb and sa["precision"] is not None and sb["precision"] is not None):
        return None
    def pct(key):
        return f"{100 * (sa[key] / sb[key] - 1):+.0f}%" if sb[key] else "n/a"
    return (f"- **{what}** ({a} vs {b}): {100 * (sa['precision'] - sb['precision']):+.1f} points of citation "
            f"precision at {pct('cost')} cost, {pct('p50_seconds')} p50 latency")


def render(stats: dict[str, dict], topics: int) -> str:
    def f(x, spec, none="–"):
        return none if x is None else format(x, spec)
    lines = [f"# Ablations, {date.today().isoformat()}", "",
             f"Full pipeline on {topics} topics per config. Quality is citation precision: the share of cited "
             f"report sentences the judge (`{JUDGE_MODEL}`, full cited pages, DECISIONS.md D8) labels SUPPORTED; "
             "PARTIAL counts as wrong (D4). Coverage is cited sentences per report, so a config can't score well "
             "by saying less. The cost cap is lifted for every config.", "",
             f"The judge flags {JUDGE_FALSE_FLAGS} of {JUDGE_SUPPORTED} good citations and catches {JUDGE_CAUGHT} of "
             f"{JUDGE_BAD} bad ones (D8 replay), so a true gap between configs shows at about a third of its size.", "",
             "| config | runs | citation precision (95% CI) | coverage | cost / run | p50 latency | rounds used "
             "| input cached |", "|---|---|---|---|---|---|---|---|"]
    for name, s in stats.items():
        ci = f" ({s['ci'][0]:.2f}–{s['ci'][1]:.2f})" if s["ci"] else ""
        runs = f"{s['runs']}" + (f" (+{s['failed']} failed)" if s["failed"] else "")
        lines.append(f"| {name} | {runs} | {f(s['precision'], '.3f')}{ci} | {f(s['coverage'], '.1f')} "
                     f"| ${f(s['cost'], '.2f')} | {f(s['p50_seconds'], '.0f')} s | {f(s['rounds'], '.1f')} "
                     f"| {f(s['cached'], '.0%')} |")
    heads = [headline(stats, "default", "rounds-0", "Revision loop"),
             headline(stats, "default", "no-critic", "Critic"),
             headline(stats, "sonnet-critic", "default", "Sonnet Critic"),
             headline(stats, "default", "sequential", "Parallel research")]
    heads = [h for h in heads if h]
    if heads:
        lines += ["", "## Headlines", "", *heads, "",
                  "Differences smaller than the CIs overlap, or than the judge's own call-to-call variance, "
                  "are not evidence of a difference."]
    return "\n".join(lines) + "\n"


def rows(path: Path) -> list[dict]:
    """A results file's rows; none yet before the first run."""
    return read_rows(path) if path.exists() else []


def append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=Path, default=RUNS)
    p.add_argument("--judged", type=Path, default=JUDGED)
    p.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run every config x topic not done yet")
    r.add_argument("--configs", nargs="+", choices=list(CONFIGS), default=list(CONFIGS))
    r.add_argument("--topics", nargs="+", default=None, help="default: the citation gold set's topics")
    j = sub.add_parser("judge", help="label every finished run's cited sentences")
    j.add_argument("--model", default=JUDGE_MODEL)
    o = sub.add_parser("report", help="write the results table")
    o.add_argument("--out", type=Path, default=RESULTS / f"ablations_{date.today().isoformat()}.md")
    args = p.parse_args(argv)

    if args.cmd == "run":
        run_all(args.configs, args.topics or gold_topics(), args.runs_dir, args.runs)
    elif args.cmd == "judge":
        judge_all(args.runs, args.judged, args.runs_dir, args.model)
    else:
        runs = rows(args.runs)
        report = render(summarize(runs, rows(args.judged)), len({r["topic"] for r in runs}))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report)
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
