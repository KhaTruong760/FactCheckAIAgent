"""Checkpointers that persist graph state after every step, keyed by thread_id = run_id.

A run killed mid-way resumes from its last checkpoint with
`graph.invoke(None, {"configurable": {"thread_id": run_id}})`: finished steps
(including finished parallel research branches) are not run again.
"""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver

import schemas

# state values the serializer may rebuild from a checkpoint; anything else is refused
STATE_TYPES = ("SubQuestion", "Evidence", "Claim", "Verdict", "RevisionRequest", "SentenceVerdict", "Usage",
               "Report")
SERDE = JsonPlusSerializer(allowed_msgpack_modules=[(schemas.__name__, name) for name in STATE_TYPES])


@contextmanager
def sqlite_checkpointer(path: Path) -> Iterator[SqliteSaver]:
    path.parent.mkdir(parents=True, exist_ok=True)
    # research branches run on worker threads
    conn = sqlite3.connect(path, check_same_thread=False)
    try:
        yield SqliteSaver(conn, serde=SERDE)
    finally:
        conn.close()


def memory_checkpointer() -> InMemorySaver:
    return InMemorySaver(serde=SERDE)
