"""Hand-labelled citation gold set: report sentences and flagged claims vs the pages they cite.

    python -m evals.citations sample     # finished runs in runs/ -> evals/datasets/citations/citations.jsonl
    python -m evals.citations sample --add   # later: append rows from new runs, keeping existing labels
    python -m evals.citations label      # label the unlabelled rows, one at a time; resumable
    python -m evals.citations stats      # label counts and citation precision
    python -m evals.citations report     # pipeline vs chatbot -> evals/results/citations_<date>.md

Two strata, because the set serves two evals (see GUIDE.md beside the data):
    random   report sentences with a citation, sampled at random. Citation precision
             is computed on these only, so it describes what readers actually see.
    flagged  claims the Critic did not pass, from any point in a run, including ones
             dropped by a revision round. They give the Critic eval enough PARTIAL,
             UNSUPPORTED and CONTRADICTED cases.

Each row holds the full text of its cited pages as the pipeline saw them, so labels
never drift when a live page changes. The pipeline's own label is stored as
`pipeline_label` but never shown while labelling.
"""
import argparse
import json
import pydoc
import random
import re
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path

from agents.audit import split_sentences
from agents.writer import CITATION
from retrieval.chunking import sentence_spans

OUT = Path(__file__).parent / "datasets" / "citations" / "citations.jsonl"
RESULTS = Path(__file__).parent / "results"
LABELS = {"s": "SUPPORTED", "p": "PARTIAL", "u": "UNSUPPORTED", "c": "CONTRADICTED"}
EXCERPTS = 4  # page sentences shown per page; [f] opens the whole page
STOPWORDS = set("that this with from were have been which their there about into than these those also more "
                "most only other such some when what will would could should".split())


# --- sample ---

def pairs_from_run(run_id: str, history: list[dict]) -> tuple[list[dict], list[dict]]:
    """(random-stratum candidates, flagged candidates) from one run's state history, newest first."""
    final = history[0]
    evidence: dict = {}
    claims: dict = {}
    verdicts: dict = {}
    for values in history:  # newest first, so setdefault keeps the latest version of each item
        for eid, ev in (values.get("evidence") or {}).items():
            if ev is not None:
                evidence.setdefault(eid, ev)
        for cid, c in (values.get("claims") or {}).items():
            if c is not None:
                claims.setdefault(cid, c)
        for cid, v in (values.get("verdicts") or {}).items():
            if v is not None:
                verdicts.setdefault(cid, v)

    def row(stratum: str, text: str, evidence_ids: list[str], pipeline_label: str | None) -> dict:
        eids = [eid for eid in dict.fromkeys(evidence_ids) if eid in evidence]
        return {"stratum": stratum, "run_id": run_id, "topic": final.get("topic", ""), "text": text,
                "evidence_ids": eids,
                "pages": [{"id": eid, "title": evidence[eid].title, "url": evidence[eid].url,
                           "published_at": evidence[eid].published_at and evidence[eid].published_at.isoformat(),
                           "text": evidence[eid].text} for eid in eids],
                "pipeline_label": pipeline_label}

    sentences = []
    report = final.get("report")
    if report is not None:
        audit = {sv.sentence_index: sv.label for sv in final.get("sentence_verdicts") or []}
        for i, sentence in enumerate(split_sentences(report.markdown)):
            cited = [m.group(2) for m in CITATION.finditer(sentence)]
            eids = [eid for cid in cited if cid in claims for eid in claims[cid].evidence_ids]
            text = " ".join(CITATION.sub("", sentence).split())
            if eids and text:
                sentences.append(row("random", text, eids, audit.get(i)))

    flagged = [row("flagged", claims[cid].text, claims[cid].evidence_ids, v.label)
               for cid, v in verdicts.items() if v.label != "SUPPORTED" and cid in claims]
    return [r for r in sentences if r["pages"]], [r for r in flagged if r["pages"]]


def spread_sample(by_run: list[list[dict]], n: int, rng: random.Random) -> list[dict]:
    """n rows taken round-robin across runs, so no single topic dominates."""
    pools = [rng.sample(rows, len(rows)) for rows in by_run if rows]
    picked: list[dict] = []
    while len(picked) < n and any(pools):
        for pool in pools:
            if pool and len(picked) < n:
                picked.append(pool.pop())
    return picked


def load_histories(runs_dir: Path) -> dict[str, list[dict]]:
    """State history (newest first) of every finished run in runs_dir's checkpoint database."""
    from app import REAL_NODES  # imported here so labelling and tests don't load the agents
    from graph.builder import build_graph
    from graph.checkpoint import sqlite_checkpointer

    db = runs_dir / "checkpoints.sqlite"
    if not db.exists():
        raise SystemExit(f"No runs yet: {db} does not exist. Run `python app.py \"topic\"` first.")
    with sqlite3.connect(db) as conn:
        run_ids = [r[0] for r in conn.execute("SELECT DISTINCT thread_id FROM checkpoints")]
    histories = {}
    with sqlite_checkpointer(db) as cp:
        graph = build_graph(REAL_NODES, checkpointer=cp)
        for run_id in run_ids:
            history = [s.values for s in graph.get_state_history({"configurable": {"thread_id": run_id}})]
            if history and history[0].get("report") is not None:  # unfinished runs have no report to sample
                histories[run_id] = history
    return histories


def sample(runs_dir: Path, out: Path, n_random: int, n_flagged: int, seed: int, add: bool = False) -> None:
    """Write sampled rows to out; with add, append rows from runs not sampled yet and keep existing rows."""
    existing = read_rows(out) if out.exists() else []
    if existing and not add and any(r.get("label") for r in existing):
        raise SystemExit(f"{out} already has labels; use --add to sample new runs into it, "
                         f"or move it aside to start over.")
    if not add:
        existing = []
    seen = {r["run_id"] for r in existing}
    histories = {k: h for k, h in load_histories(runs_dir).items() if k not in seen}
    candidates = [pairs_from_run(run_id, h) for run_id, h in sorted(histories.items())]
    rng = random.Random(seed)
    rows = (spread_sample([s for s, _ in candidates], n_random, rng)
            + spread_sample([f for _, f in candidates], n_flagged, rng))
    rng.shuffle(rows)  # mix the strata so the labeller can't tell which is which
    for i, r in enumerate(rows, len(existing) + 1):
        r.update(id=f"cit-{i:03d}", label=None, evidence_id=None, quote="", certainty=None, note="")
    write_rows(out, existing + rows)
    got = Counter(r["stratum"] for r in rows)
    print(f"{len(histories)} new finished runs -> {len(rows)} new rows ({got['random']} random of {n_random} "
          f"asked, {got['flagged']} flagged of {n_flagged}) in {out}; {len(existing)} existing rows kept")


# --- label ---

def excerpts(page_text: str, claim: str, k: int = EXCERPTS) -> list[str]:
    """The k page sentences sharing the most words with the claim, in page order, matches in bold."""
    terms = {w for w in re.findall(r"[a-z0-9]+", claim.lower()) if len(w) > 3 and w not in STOPWORDS}
    sents = [page_text[s:e] for s, e in sentence_spans(page_text)]
    scored = sorted(range(len(sents)), key=lambda i: -len(terms & set(re.findall(r"[a-z0-9]+", sents[i].lower()))))
    top = sorted(scored[:k])
    pattern = re.compile(r"\b(" + "|".join(map(re.escape, sorted(terms, key=len, reverse=True))) + r")\b", re.I)
    return [pattern.sub("\033[1;33m\\1\033[0m", sents[i]) if terms else sents[i] for i in top]


def quote_on_page(quote: str, page_text: str) -> bool:
    return " ".join(quote.split()) in " ".join(page_text.split())


def show(row: dict, done: int, total: int) -> None:
    print("\033[2J\033[H", end="")  # clear the screen
    print(f"[{done + 1}/{total}] {row['id']}   topic: {row['topic']}\n")
    print(f"\033[1mCLAIM\033[0m  {row['text']}\n")
    for page in row["pages"]:
        print(f"\033[1m── {page['id']}\033[0m  {page['title']}  ({page['url']})  published {page.get('published_at') or 'unknown'}")
        for s in excerpts(page["text"], row["text"]):
            print(f"   … {s}")
        print()


def ask(prompt: str, choices: set[str] | None = None, default: str = "") -> str:
    while True:
        answer = input(prompt).strip()
        if not answer and default:
            return default
        if choices is None or answer.lower() in choices:
            return answer.lower() if choices else answer
        print(f"  choose one of: {', '.join(sorted(choices))}")


def label(out: Path, ids: list[str] | None = None) -> None:
    """Label the unlabelled rows, or relabel just the rows in `ids`. A row keeps its old label until the new one is in."""
    rows = read_rows(out)
    if ids:
        missing = set(ids) - {r["id"] for r in rows}
        if missing:
            raise SystemExit(f"Not in {out}: {', '.join(sorted(missing))}")
        todo = [r for r in rows if r["id"] in ids]
        total, done = len(todo), 0
    else:
        todo = [r for r in rows if r["label"] is None]
        total, done = len(rows), len(rows) - len(todo)
    for row in todo:
        show(row, done, total)
        while True:
            key = ask("label [s]upported [p]artial [u]nsupported [c]ontradicted · [f]ull page · "
                      "[n]ext (skip for now) · [q]uit > ", set(LABELS) | {"f", "n", "q"})
            if key == "f":
                pydoc.pager("\n\n".join(f"== {p['id']}  {p['title']}\n{p['url']}\npublished {p.get('published_at') or 'unknown'}\n\n{p['text']}" for p in row["pages"]))
                show(row, done, total)
                continue
            break
        if key == "q":
            break
        if key == "n":
            continue

        ids = [p["id"] for p in row["pages"]]
        evidence_id, quote = None, ""
        if LABELS[key] != "UNSUPPORTED":
            evidence_id = ids[0] if len(ids) == 1 else ask(f"page that settles it {ids} > ", set(ids))
            page_text = next(p["text"] for p in row["pages"] if p["id"] == evidence_id)
            while True:
                quote = ask("exact quote (paste) > ")
                if quote_on_page(quote, page_text) or ask("  not found on the page; keep anyway? [y/n] > ",
                                                          {"y", "n"}) == "y":
                    break
        row.update(label=LABELS[key], evidence_id=evidence_id, quote=quote,
                   certainty={"s": "sure", "u": "unsure"}[ask("certainty [s]ure [u]nsure (default sure) > ",
                                                              {"s", "u"}, default="s")],
                   note=ask("note (optional) > "))
        write_rows(out, rows)  # save after every row, so quitting or a crash loses nothing
        done += 1
    print(f"{sum(r['label'] is not None for r in rows)}/{len(rows)} labelled in {out}")


# --- stats ---

def stats(out: Path) -> None:
    rows = read_rows(out)
    labelled = [r for r in rows if r["label"]]
    print(f"{len(labelled)}/{len(rows)} labelled\n")
    for stratum in ("random", "flagged"):
        counts = Counter(r["label"] for r in labelled if r["stratum"] == stratum)
        print(f"{stratum:<8} " + "  ".join(f"{lab} {counts[lab]}" for lab in LABELS.values()))
    rand = [r for r in labelled if r["stratum"] == "random"]
    if rand:
        strict = sum(r["label"] == "SUPPORTED" for r in rand) / len(rand)
        lenient = sum(r["label"] in ("SUPPORTED", "PARTIAL") for r in rand) / len(rand)
        print(f"\ncitation precision (random stratum, n={len(rand)}): strict {strict:.2f}, "
              f"PARTIAL counted as supported {lenient:.2f}")
    unsure = sum(r["certainty"] == "unsure" for r in labelled)
    print(f"unsure: {unsure}")


# --- report ---

def precision(rows: list[dict]) -> dict:
    """Citation precision over labelled random-stratum rows, strict and with PARTIAL as supported."""
    n = len(rows)
    strict = sum(r["label"] == "SUPPORTED" for r in rows)
    lenient = sum(r["label"] in ("SUPPORTED", "PARTIAL") for r in rows)
    return {"n": n, "strict": strict / n if n else 0.0, "lenient": lenient / n if n else 0.0,
            "strict_ci": wilson(strict, n), "lenient_ci": wilson(lenient, n),
            "counts": Counter(r["label"] for r in rows)}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval: stays sensible near 0 and 1, where our precisions sit."""
    if not n:
        return 0.0, 0.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def report(paths: dict[str, Path], out: Path) -> None:
    """Citation precision per system (name -> its rows file); missing files are skipped."""
    systems = {name: read_rows(path) for name, path in paths.items() if path.exists()}
    random_rows = {name: [r for r in rows if r["stratum"] == "random"] for name, rows in systems.items()}
    labelled = {name: [r for r in rows if r["label"]] for name, rows in random_rows.items()}
    # topics every system with labels has labels for, so a gap isn't just a topic-mix difference
    shared = set.intersection(*({r["topic"] for r in rows} for rows in labelled.values() if rows))
    overall = {name: precision(rows) for name, rows in labelled.items()}
    matched = {name: precision([r for r in rows if r["topic"] in shared]) for name, rows in labelled.items()}

    def row(name: str, p: dict) -> str:
        if not p["n"]:
            return f"| {name} | 0 | – | – |"
        return (f"| {name} | {p['n']} | {p['strict']:.2f} ({p['strict_ci'][0]:.2f}–{p['strict_ci'][1]:.2f}) "
                f"| {p['lenient']:.2f} ({p['lenient_ci'][0]:.2f}–{p['lenient_ci'][1]:.2f}) |")

    header = ["| system | n | strict: SUPPORTED only | lenient: PARTIAL counted as supported |", "|---|---|---|---|"]
    lines = [
        f"# Citation precision, {date.today().isoformat()}",
        "",
        "Share of cited report sentences whose cited pages state the sentence, hand-labelled per "
        "`evals/datasets/citations/GUIDE.md`. Random stratum only (the `flagged` stratum is for the Critic eval). "
        "Brackets are 95% Wilson intervals.",
        "",
        "Random rows labelled: " + "; ".join(f"{name} (`{paths[name].name}`) {len(labelled[name])}/{len(rows)}"
                                             for name, rows in random_rows.items()) + ".",
        "",
        f"## Same topics only ({len(shared)} topics every labelled system covers)",
        "",
        *header,
        *(row(name, p) for name, p in matched.items()),
        "",
        "## All labelled rows",
        "",
        *header,
        *(row(name, p) for name, p in overall.items()),
        "",
        "## Label counts (all labelled rows)",
        "",
        "| system | " + " | ".join(LABELS.values()) + " |",
        "|---|" + "---|" * len(LABELS),
        *(f"| {name} | " + " | ".join(str(p["counts"][lab]) for lab in LABELS.values()) + " |"
          for name, p in overall.items()),
        "",
        "## Per topic (strict)",
        "",
        "| topic | " + " | ".join(f"{name} n | {name}" for name in systems) + " |",
        "|---|" + "---|---|" * len(systems),
    ]
    for topic in sorted({r["topic"] for rows in random_rows.values() for r in rows}):
        cells = []
        for name in systems:
            p = precision([r for r in labelled[name] if r["topic"] == topic])
            cells += [str(p["n"]), f"{p['strict']:.2f}" if p["n"] else "–"]
        lines.append(f"| {topic} | " + " | ".join(cells) + " |")

    for name, rows in labelled.items():
        misses = [r for r in rows if r["label"] != "SUPPORTED"]
        lines += ["", f"## Not SUPPORTED: {name} ({len(misses)})", ""]
        lines += [f"- {r['id']} {r['label']}: \"{_short(r['text'], 140)}\""
                  + (f" Note: {_short(r['note'], 140)}" if r.get("note") else "") for r in misses]

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print(f"wrote {out}")


def _short(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n] + "..."


# --- io ---

def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"{path} does not exist. Run `python -m evals.citations sample` first.")
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    tmp.replace(path)  # atomic: a crash mid-write never leaves a half-written file


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", type=Path, default=OUT)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", help="sample unlabelled rows from finished runs")
    s.add_argument("--runs-dir", type=Path, default=Path("runs"))
    s.add_argument("--random", type=int, default=35, help="report sentences to sample")
    s.add_argument("--flagged", type=int, default=15, help="Critic-flagged claims to sample")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--add", action="store_true", help="append rows from runs not in the file yet; keep labels")
    lab = sub.add_parser("label", help="label unlabelled rows interactively")
    lab.add_argument("--ids", nargs="+", metavar="ID", help="relabel these rows instead, e.g. cit-037")
    sub.add_parser("stats", help="label counts and citation precision")
    r = sub.add_parser("report", help="pipeline vs chatbot citation precision -> evals/results/")
    r.add_argument("--single-agent", type=Path, default=OUT.parent / "single_agent.jsonl")
    r.add_argument("--chatbot", type=Path, default=OUT.parent / "chatbot.jsonl")
    r.add_argument("--out", type=Path, default=RESULTS / f"citations_{date.today().isoformat()}.md")
    args = p.parse_args(argv)

    if args.cmd == "sample":
        sample(args.runs_dir, args.data, args.random, args.flagged, args.seed, args.add)
    elif args.cmd == "label":
        label(args.data, args.ids)
    elif args.cmd == "report":
        report({"pipeline": args.data, "single agent": args.single_agent, "chatbot": args.chatbot}, args.out)
    else:
        stats(args.data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
