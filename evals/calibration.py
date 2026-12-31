"""Critic calibration: turn a verdict's (label, confidence) into P(claim is supported).

    python -m evals.calibration report                  # free: the newest SciFact predictions
    python -m evals.calibration report --preds A.jsonl  # free: another predictions file
    python -m evals.calibration judge                   # paid: run the Critic on the hand-labelled citations

The Critic's own confidence is about its label ("0.95 sure this is PARTIAL"). The review
step needs something else: how likely the claim is to be supported. That is also a yes/no
question, so PARTIAL needs no special scoring rule (compare D4): a claim is supported only
if its gold label is SUPPORTED.

`report` compares three ways of getting that probability:
    raw         the confidence as stated: c for SUPPORTED, 1 - c for any other label
    label only  what share of claims with this label turned out supported
    fitted      logistic regression on the label and the confidence

The last two learn from data, so each claim is scored by a model fitted without it
(cross-validation). Scoring them on their own training claims would flatter them.
Each predictions file gets its own report: the share of supported claims differs
between datasets, and a fitted probability is only right for data with a similar share.
"""
import argparse
import json
import random
from datetime import date
from pathlib import Path

import numpy as np

from evals.audit_replay import audit_inputs
from evals.citations import read_rows
from evals.metrics import auc, brier, ece, mean, reliability_bins
from evals.run_eval import COLUMNS, ERROR, RESULTS, critic_judge, predict
from evals.scifact import ClaimExample
from graph.context import RunContext

CITATIONS = Path(__file__).parent / "datasets" / "citations" / "citations.jsonl"
FOLDS = 5
REPEATS = 20  # on ~100 claims ECE swings with how the folds fall, so shuffle many times and show the range
L2 = 1.0  # pull towards "label and confidence tell us nothing"; keeps ~100 claims from being overfitted
# +1: more confidence means more likely supported; -1: less likely; PARTIAL says neither
DIRECTION = {"SUPPORTED": 1.0, "PARTIAL": 0.0, "UNSUPPORTED": -1.0, "CONTRADICTED": -1.0}


# --- three ways to get P(supported) ---

def raw_probability(row: dict) -> float:
    return row["confidence"] if row["label"] == "SUPPORTED" else 1 - row["confidence"]


def fit_label_only(rows: list[dict]):
    """Share supported per label, with two pseudo-claims at the overall rate so that a
    label seen a few times (or never) doesn't get 0% or 100%."""
    base = mean([float(supported(r)) for r in rows])
    rates = {}
    for label in COLUMNS:
        hits = [supported(r) for r in rows if r["label"] == label]
        rates[label] = (sum(hits) + 2 * base) / (len(hits) + 2)
    return lambda row: rates[row["label"]]


def features(row: dict) -> list[float]:
    """Intercept, one flag per label, and the confidence as signed log-odds."""
    c = min(max(row["confidence"], 0.01), 0.99)  # log-odds of 0 and 1 are infinite
    flags = [float(row["label"] == label) for label in COLUMNS]
    return [1.0, *flags, DIRECTION[row["label"]] * float(np.log(c / (1 - c)))]


def fit_logistic(rows: list[dict]):
    """Ridge-penalized logistic regression by Newton's method. A step that makes the fit worse is
    halved: with nearly every claim supported, full steps can overshoot further each time."""
    x = np.array([features(r) for r in rows])
    y = np.array([float(supported(r)) for r in rows])
    penalty = np.diag([0.0] + [L2] * (x.shape[1] - 1))  # the intercept is free to match the base rate
    w = np.zeros(x.shape[1])
    w[0] = np.log((y.sum() + 0.5) / (len(y) - y.sum() + 0.5))

    def loss(w):
        z = x @ w
        return np.logaddexp(0, z).sum() - y @ z + 0.5 * w @ penalty @ w

    for _ in range(100):
        p = _sigmoid(x @ w)
        gradient = x.T @ (p - y) + penalty @ w
        hessian = (x.T * (p * (1 - p))) @ x + penalty
        step = np.linalg.solve(hessian, gradient)
        while loss(w - step) > loss(w) + 1e-9 and np.abs(step).max() >= 1e-8:
            step /= 2
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    else:
        raise ValueError("Logistic fit did not converge")
    return lambda row: float(_sigmoid(np.array(features(row)) @ w))


def _sigmoid(z):
    return 1 / (1 + np.exp(-z))


# --- scoring ---

def supported(row: dict) -> bool:
    return row["gold"] == "SUPPORTED"


def cross_validate(rows: list[dict], fit, folds: int = FOLDS, seed: int = 0) -> list[float]:
    """P(supported) for each row, in row order, from a model that never saw that row.
    Each (Critic label, outcome) group is dealt evenly over the folds. Otherwise holding out a
    supported claim lowers its label's learned rate, and so its own prediction, which makes
    the model look wrong in both directions."""
    rng = random.Random(seed)
    fold_of: dict[int, int] = {}
    dealt = 0
    groups: dict[tuple, list[int]] = {}
    for i, r in enumerate(rows):
        groups.setdefault((r["label"], supported(r)), []).append(i)
    for group in groups.values():
        rng.shuffle(group)
        for i in group:
            fold_of[i] = dealt % folds
            dealt += 1
    probs = [0.0] * len(rows)
    for fold in range(folds):
        model = fit([r for i, r in enumerate(rows) if fold_of[i] != fold])
        for i, r in enumerate(rows):
            if fold_of[i] == fold:
                probs[i] = model(r)
    return probs


def evaluate(rows: list[dict]) -> dict[str, list[list[float]]]:
    """Per method, one list of probabilities per shuffle of the folds. raw learns nothing, so it has one."""
    return {
        "raw": [[raw_probability(r) for r in rows]],
        "label only": [cross_validate(rows, fit_label_only, seed=s) for s in range(REPEATS)],
        "fitted": [cross_validate(rows, fit_logistic, seed=s) for s in range(REPEATS)],
    }


def spread(values: list[float]) -> str:
    text = f"{mean(values):.3f}"
    return text if len(values) == 1 else f"{text} ({min(values):.3f}-{max(values):.3f})"


# --- output ---

def render(rows: list[dict], runs: dict[str, list[list[float]]], source: str, skipped: int, diagram: str) -> str:
    outcome = [supported(r) for r in rows]
    probs = averaged(runs)
    lines = [
        f"# Critic calibration, {date.today().isoformat()}",
        "",
        f"{len(rows)} claims from `{source}`, {sum(outcome)} supported ({mean([float(y) for y in outcome]):.0%})."
        + (f" {skipped} Critic errors left out." if skipped else ""),
        f"Learned methods are scored with {FOLDS}-fold cross-validation, shuffled {REPEATS} times: mean (min-max). "
        "Bins, labels and the diagram use each claim's average probability over the shuffles.",
        "",
        "| P(supported) from | ECE | Brier | AUC |",
        "|---|---|---|---|",
    ]
    for name, repeats in runs.items():
        cells = [spread([metric(ps, outcome) for ps in repeats]) for metric in (ece, brier, auc)]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", f"![Reliability diagram]({diagram})", "", "## By label", "",
              "| Critic label | claims | actually supported | mean raw | mean fitted |", "|---|---|---|---|---|"]
    for label in COLUMNS:
        idx = [i for i, r in enumerate(rows) if r["label"] == label]
        if idx:
            lines.append(f"| {label} | {len(idx)} | {mean([float(outcome[i]) for i in idx]):.2f} | "
                         f"{mean([probs['raw'][i] for i in idx]):.2f} | {mean([probs['fitted'][i] for i in idx]):.2f} |")
    for name in ("raw", "fitted"):
        lines += ["", f"## Bins: {name}", "", "| P(supported) | claims | mean predicted | actually supported |",
                  "|---|---|---|---|"]
        lines += [f"| {b['lo']:.1f}-{b['hi']:.1f} | {b['count']} | {b['confidence']:.2f} | {b['accuracy']:.2f} |"
                  for b in reliability_bins(probs[name], outcome)]
    return "\n".join(lines) + "\n"


def averaged(runs: dict[str, list[list[float]]]) -> dict[str, list[float]]:
    return {name: [mean(ps) for ps in zip(*repeats)] for name, repeats in runs.items()}


def draw(probs: dict[str, list[float]], outcome: list[bool]) -> str:
    """Reliability diagram as SVG: predicted vs. actual share supported, one dot per bin,
    dot area by number of claims. On the diagonal is calibrated; below it is overconfident."""
    size, pad = 360, 50
    x = lambda v: pad + v * size
    y = lambda v: pad + (1 - v) * size
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size + 2 * pad} {size + 2 * pad}" '
             'font-family="sans-serif" font-size="12">', '<rect width="100%" height="100%" fill="white"/>']
    for t in (0, 0.25, 0.5, 0.75, 1):
        parts += [f'<path d="M{x(t)} {y(0)}V{y(1)}M{x(0)} {y(t)}H{x(1)}" stroke="#e5e5e5"/>',
                  f'<text x="{x(t)}" y="{y(0) + 18}" text-anchor="middle">{t}</text>',
                  f'<text x="{x(0) - 8}" y="{y(t) + 4}" text-anchor="end">{t}</text>']
    parts += [f'<path d="M{x(0)} {y(0)}L{x(1)} {y(1)}" stroke="#888" stroke-dasharray="4"/>',
              f'<text x="{x(0.5)}" y="{y(0) + 38}" text-anchor="middle">Predicted P(supported)</text>',
              f'<text transform="translate(14 {y(0.5)}) rotate(-90)" text-anchor="middle">Actually supported</text>']
    for i, (name, color) in enumerate((("raw", "#d95f02"), ("fitted", "#1b6ca8"))):
        parts += [f'<circle cx="{x(0) + 10 + i * 80}" cy="{pad - 20}" r="5" fill="{color}"/>',
                  f'<text x="{x(0) + 20 + i * 80}" y="{pad - 16}">{name}</text>']
        for b in reliability_bins(probs[name], outcome):
            radius = 3 + 20 * (b["count"] / len(outcome)) ** 0.5
            parts.append(f'<circle cx="{x(b["confidence"]):.1f}" cy="{y(b["accuracy"]):.1f}" r="{radius:.1f}" '
                         f'fill="{color}" fill-opacity="0.6"><title>{name}: {b["count"]} claims</title></circle>')
    return "\n".join(parts) + "\n</svg>\n"


# --- commands ---

def citation_examples(path: Path = CITATIONS, limit: int | None = None) -> list[ClaimExample]:
    """Each hand-labelled citation as a Critic input, on its own so rows can't influence each other."""
    examples = []
    for row in [r for r in read_rows(path) if r.get("label")][:limit]:
        _, claims, evidence = audit_inputs([row])
        claim = claims["r0"].model_copy(update={"id": row["id"], "sub_question_id": row["id"]})
        examples.append(ClaimExample(claim=claim, evidence=evidence, gold=row["label"]))
    return examples


def judge(out: Path, limit: int | None, concurrency: int) -> None:
    ctx = RunContext()
    rows, usage = predict(citation_examples(limit=limit),
                          critic_judge(ctx.critic_model, ctx.max_critic_tool_calls, ctx.rerank), concurrency)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"{len(rows)} verdicts, ${usage.cost_usd:.2f} -> {out}")


def with_current_gold(rows: list[dict], path: Path = CITATIONS) -> list[dict]:
    """Predictions store the gold label of the day they were made; use the gold set's label as it is now,
    so relabelling a citation counts without paying for the Critic again. SciFact rows aren't in it."""
    labels = {r["id"]: r["label"] for r in read_rows(path) if r["label"]}
    return [{**r, "gold": labels.get(r["id"], r["gold"])} for r in rows]


def report(preds: Path, out: Path) -> None:
    all_rows = with_current_gold(read_rows(preds))
    rows = [r for r in all_rows if r["label"] != ERROR]
    if min(sum(map(supported, rows)), sum(not supported(r) for r in rows)) < 2:
        raise SystemExit(f"{preds} needs at least 2 supported and 2 unsupported claims")
    runs = evaluate(rows)
    svg = out.with_suffix(".svg")
    text = render(rows, runs, preds.name, len(all_rows) - len(rows), svg.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    svg.write_text(draw(averaged(runs), [supported(r) for r in rows]))
    print(text)


def newest_predictions() -> Path:
    found = sorted(RESULTS.glob("critic_[0-9]*.jsonl"))
    if not found:
        raise SystemExit("No critic_<date>.jsonl in evals/results; run python -m evals.run_eval first")
    return found[-1]


def main(argv: list[str] | None = None) -> int:
    today = date.today().isoformat()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    j = sub.add_parser("judge", help="run the Critic on the hand-labelled citations (paid)")
    j.add_argument("--limit", type=int, default=None, help="only the first N rows")
    j.add_argument("--concurrency", type=int, default=4)
    j.add_argument("--out", type=Path, default=RESULTS / f"critic_citations_{today}.jsonl")
    r = sub.add_parser("report", help="calibration report from saved predictions (free)")
    r.add_argument("--preds", type=Path, default=None, help="default: newest critic_<date>.jsonl")
    r.add_argument("--out", type=Path, default=None, help="default: calibration_<preds name>.md")
    args = p.parse_args(argv)

    if args.command == "judge":
        judge(args.out, args.limit, args.concurrency)
    else:
        preds = args.preds or newest_predictions()
        report(preds, args.out or RESULTS / f"calibration_{preds.stem}.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
