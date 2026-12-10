"""Critic eval: per-class P/R/F1 and confusion matrix on SciFact claims.

    python -m evals.run_eval                  # writes evals/results/critic_<date>.md and .jsonl
    python -m evals.run_eval --limit 9        # quick smoke run on the first 9 claims

Calls judge_claims() directly, one claim per call, so the Critic runs as a plain
claim-vs-evidence classifier with no graph. Scoring follows D4: the headline is
strict macro-F1 over the three gold classes (PARTIAL counts as wrong), with lenient
macro-F1 (PARTIAL read as SUPPORTED) beside it. The .jsonl keeps every prediction
with its reason and quote, for reading misses without paying for the model again.

A claim the Critic refuses, answers unparseably or leaves out of its answer is scored
as ERROR (always wrong) and listed; any other exception (bad API key, network) stops
the run.
"""
import argparse
import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from agents.critique import NO_VERDICT, PROMPT, CriticRefused, judge_claims
from evals.metrics import accuracy, confusion_matrix, macro_f1, partial_as_supported, per_class
from evals.scifact import OUT as SCIFACT, ClaimExample, load_examples
from graph.context import RunContext
from schemas import Usage, Verdict

RESULTS = Path(__file__).parent / "results"
LABELS = ["SUPPORTED", "UNSUPPORTED", "CONTRADICTED"]  # gold classes; macro-F1 averages over these
COLUMNS = ["SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED"]  # predicted labels, in table order
ERROR = "ERROR"

Judge = Callable[[ClaimExample], tuple[Verdict, Usage]]


def critic_judge(model_id: str, max_tool_calls: int, rerank: bool) -> Judge:
    def judge(ex: ClaimExample) -> tuple[Verdict, Usage]:
        verdicts, usage = judge_claims([ex.claim], ex.evidence, model_id,
                                       max_tool_calls=max_tool_calls, rerank=rerank)
        return verdicts[ex.claim.id], usage
    return judge


def predict(examples: list[ClaimExample], judge: Judge, concurrency: int) -> tuple[list[dict], Usage]:
    """One row per example, in input order, plus the summed usage."""
    def one(ex: ClaimExample) -> tuple[dict, Usage]:
        row = {"id": ex.claim.id, "claim": ex.claim.text, "gold": ex.gold}
        start = time.perf_counter()
        try:
            verdict, usage = judge(ex)
        except (CriticRefused, ValueError) as e:
            row |= {"label": ERROR, "confidence": None, "evidence_id": None, "quote": "", "reason": str(e)}
            usage = Usage()
        else:
            row |= verdict.model_dump(include={"label", "confidence", "evidence_id", "quote", "reason"})
            if verdict.reason.startswith(NO_VERDICT):  # the pipeline reads this as UNSUPPORTED; here it's a failure
                row["label"] = ERROR
        row["seconds"] = round(time.perf_counter() - start, 2)
        return row, usage

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(one, examples))
    total = Usage()
    for _, usage in results:
        total += usage
    return [row for row, _ in results], total


def score(rows: list[dict]) -> dict:
    gold = [r["gold"] for r in rows]
    strict = [r["label"] for r in rows]
    lenient = partial_as_supported(strict)
    per_class_strict = per_class(gold, strict, LABELS)
    return {
        "strict": {"macro_f1": macro_f1(per_class_strict), "accuracy": accuracy(gold, strict)},
        "lenient": {"macro_f1": macro_f1(per_class(gold, lenient, LABELS)), "accuracy": accuracy(gold, lenient)},
        "per_class": per_class_strict,
        "confusion": confusion_matrix(gold, strict),
    }


def _short(text: str, n: int = 90) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n] + "..."


def render(rows: list[dict], scores: dict, usage: Usage, setup: str, wall_seconds: float) -> str:
    support = {label: s["support"] for label, s in scores["per_class"].items()}
    columns = COLUMNS + ([ERROR] if any(r["label"] == ERROR for r in rows) else [])
    seconds = sorted(r["seconds"] for r in rows)
    lines = [
        f"# Critic eval, {date.today().isoformat()}",
        "",
        f"{len(rows)} SciFact dev claims "
        f"({', '.join(f'{n} {label}' for label, n in support.items())}). {setup}",
        "",
        "| scoring | macro-F1 | accuracy |",
        "|---|---|---|",
        f"| strict: PARTIAL is wrong (headline, D4) | {scores['strict']['macro_f1']:.3f} "
        f"| {scores['strict']['accuracy']:.3f} |",
        f"| lenient: PARTIAL read as SUPPORTED | {scores['lenient']['macro_f1']:.3f} "
        f"| {scores['lenient']['accuracy']:.3f} |",
        "",
        f"Cost ${usage.cost_usd:.2f} ({usage.input_tokens:,} input tokens, {usage.cache_read_tokens:,} "
        f"of them cache reads; {usage.output_tokens:,} output). Wall time {wall_seconds:.0f} s, "
        f"p50 {seconds[len(seconds) // 2]:.1f} s per claim.",
        "",
        "## Per class (strict)",
        "",
        "| gold label | precision | recall | F1 | support |",
        "|---|---|---|---|---|",
    ]
    for label, s in scores["per_class"].items():
        lines.append(f"| {label} | {s['precision']:.2f} | {s['recall']:.2f} | {s['f1']:.2f} | {s['support']} |")
    lines += [
        "",
        "## Confusion matrix",
        "",
        "Rows are gold labels, columns are predictions.",
        "",
        "| gold \\ predicted | " + " | ".join(columns) + " |",
        "|---|" + "---|" * len(columns),
    ]
    for label in LABELS:
        row = scores["confusion"].get(label, {})
        lines.append(f"| {label} | " + " | ".join(str(row.get(c, 0)) for c in columns) + " |")

    wrong = [r for r in rows if r["label"] != r["gold"] and r["label"] != ERROR]
    lines += ["", f"## Wrong predictions ({len(wrong)})", ""]
    lines += [f"- {r['id']} gold {r['gold']} -> {r['label']} ({r['confidence']:.2f}): "
              f"\"{_short(r['claim'])}\" Reason: {_short(r['reason'], 160)}" for r in wrong]
    errors = [r for r in rows if r["label"] == ERROR]
    if errors:
        lines += ["", f"## Errors ({len(errors)})", ""]
        lines += [f"- {r['id']}: {_short(r['reason'], 160)}" for r in errors]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    defaults = RunContext()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", type=Path, default=SCIFACT)
    p.add_argument("--limit", type=int, default=None, help="only the first N claims")
    p.add_argument("--model", default=defaults.critic_model)
    p.add_argument("--max-tool-calls", type=int, default=defaults.max_critic_tool_calls)
    p.add_argument("--no-rerank", dest="rerank", action="store_false")
    p.add_argument("--concurrency", type=int, default=4, help="claims judged at once")
    p.add_argument("--out", type=Path, default=RESULTS / f"critic_{date.today().isoformat()}.md")
    args = p.parse_args(argv)

    examples = load_examples(args.data, limit=args.limit)
    start = time.perf_counter()
    rows, usage = predict(examples, critic_judge(args.model, args.max_tool_calls, args.rerank),
                          args.concurrency)
    wall = time.perf_counter() - start

    setup = (f"Critic `{args.model}`, prompt `{PROMPT}`, up to {args.max_tool_calls} retrieves per claim, "
             f"rerank {'on' if args.rerank else 'off'}.")
    report = render(rows, score(rows), usage, setup, wall)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report)
    args.out.with_suffix(".jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
