import json

import pytest

from api.export_examples import export
from app import run
from graph.checkpoint import sqlite_checkpointer
from graph.context import RunContext
from graph.trace import JsonlTrace


@pytest.fixture
def runs_dir(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    with sqlite_checkpointer(runs / "checkpoints.sqlite") as cp, JsonlTrace(runs / "s1.jsonl") as trace:
        run("Eiffel", RunContext(), run_id="s1", nodes={}, checkpointer=cp, trace=trace)
    return runs


def test_writes_one_file_per_run_and_an_index(runs_dir, tmp_path):
    out = tmp_path / "examples"
    (out).mkdir()
    (out / "stale.json").write_text("{}")  # from an earlier export: the arguments are the full set

    export(["s1"], runs_dir, out)

    assert sorted(p.name for p in out.iterdir()) == ["index.json", "s1.json"]
    ex = json.loads((out / "s1.json").read_text())
    assert ex["run"]["status"] == "done" and ex["run"]["topic"] == "Eiffel"
    assert ex["run"]["evidence"]  # full page texts, for the quotes
    assert [r["node"] for r in ex["trace"]][0] == "plan"
    assert isinstance(ex["run"]["elapsed_s"], float)
    [card] = json.loads((out / "index.json").read_text())
    assert card == {"id": "s1", "topic": "Eiffel", "mode": "topic", "title": "Fact check: Eiffel", "rounds": 0,
                    "sentences": 2, "supported": 2, "cost_usd": 0.0, "elapsed_s": ex["run"]["elapsed_s"]}


def test_refuses_runs_without_a_trace(runs_dir, tmp_path):
    (runs_dir / "s1.jsonl").unlink()
    with pytest.raises(SystemExit, match="needs both"):
        export(["s1"], runs_dir, tmp_path / "examples")
