"""Export saved runs as the UI's pre-run examples: `python -m api.export_examples ID [ID ...]`.

Each example is one static file the landing page can replay with no API and no cost:

    ui/public/examples/<id>.json   {"run": GET /runs/<id> as the API returns it,
                                    "trace": runs/<id>.jsonl, one record per node update}
    ui/public/examples/index.json  the cards: id, topic, title, rounds, sentences, cost, time

The run gives the report, evidence and verdicts; the trace drives the pipeline replay.
Running it again replaces the whole set, so the arguments are the full list to ship.
"""
import argparse
import json
import sys
from pathlib import Path

from pydantic_core import to_jsonable_python

from api.server import checkpoint_span, run_view
from graph.builder import build_graph
from graph.checkpoint import sqlite_checkpointer
from graph.trace import read_trace

OUT_DIR = Path("ui/public/examples")


def export(run_ids: list[str], runs_dir: Path = Path("runs"), out_dir: Path = OUT_DIR) -> list[dict]:
    """Write one file per run plus index.json; return the index entries."""
    with sqlite_checkpointer(runs_dir / "checkpoints.sqlite") as cp:
        graph = build_graph({}, checkpointer=cp)  # only reads state: node implementations don't matter
        examples = []
        for run_id in run_ids:
            config = {"configurable": {"thread_id": run_id}}
            snap = graph.get_state(config)
            trace_path = runs_dir / f"{run_id}.jsonl"
            if not snap.values or not trace_path.exists():
                raise SystemExit(f"{run_id}: needs both a checkpoint and {trace_path}")
            if snap.next:
                raise SystemExit(f"{run_id}: run hasn't finished")
            view = run_view(run_id, None, snap)
            view["elapsed_s"] = checkpoint_span([s.created_at for s in graph.get_state_history(config)])
            examples.append({"run": to_jsonable_python(view), "trace": read_trace(trace_path)})

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.json"):
        old.unlink()
    index = []
    for ex in examples:
        run = ex["run"]
        (out_dir / f"{run['run_id']}.json").write_text(json.dumps(ex, separators=(",", ":")) + "\n")
        sentences = run["sentence_verdicts"]
        index.append({
            "id": run["run_id"],
            "topic": run["topic"],
            "mode": run["mode"],
            "title": run["report"]["title"],
            "rounds": run["round"],
            "sentences": len(sentences),
            "supported": sum(s["label"] == "SUPPORTED" for s in sentences),
            "cost_usd": round(run["usage"]["total"]["cost_usd"], 2),
            "elapsed_s": run["elapsed_s"],
        })
    (out_dir / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    return index


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_ids", nargs="+")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    for ex in export(args.run_ids, args.runs_dir, args.out):
        print(f"{ex['id']}  {ex['rounds']} rounds  ${ex['cost_usd']:.2f}  {ex['topic']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
