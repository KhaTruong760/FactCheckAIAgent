"""JSONL run trace: one line per node update, so revision rounds can be read back after a run.

Each line is the node's own return value (its partial state update) plus a
timestamp. Evidence is logged as id -> URL only; full pages would make every
trace megabytes long and are already in the checkpoint.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from pydantic_core import to_jsonable_python


class JsonlTrace:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._file = path.open("a")  # append, so a resumed run continues its trace

    def write(self, node: str, delta: dict | None) -> None:
        self._file.write(json.dumps(trace_record(node, delta), default=to_jsonable_python) + "\n")
        self._file.flush()  # keep what we have if the run is killed

    def close(self) -> None:
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def trace_record(node: str, delta: dict | None) -> dict:
    record = {"ts": datetime.now(timezone.utc).isoformat(), "node": node}
    for key, value in (delta or {}).items():
        if key == "evidence":
            value = {eid: ev.url if ev else None for eid, ev in value.items()}
        record[key] = value
    return record


def read_trace(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]
