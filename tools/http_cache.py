"""Opt-in disk cache for web_search and fetch_page, for evals.

    FACTCHECK_HTTP_CACHE=evals/cache/http.sqlite python -m evals.<script>

An ablation runs the same topics under several RunContext configs, so without a
cache every config pays again for the same searches and pages, and a page that
changed or timed out between two runs shows up as a difference between configs.
With the cache on, the first run records what the web returned and every later
run replays it: same query, same results; same URL, same page (or same error).

Off unless the env var is set, so the app and tests always hit the live web.
Delete the file to start fresh. Entries never expire.
"""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

ENV_VAR = "FACTCHECK_HTTP_CACHE"
_SCHEMA = "CREATE TABLE IF NOT EXISTS entries (kind TEXT, key TEXT, value TEXT, PRIMARY KEY (kind, key))"


def _path() -> Path | None:
    value = os.getenv(ENV_VAR)
    return Path(value) if value else None


def _connect(path: Path) -> sqlite3.Connection:
    # a connection per call: research branches run in parallel threads
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.execute(_SCHEMA)
    return conn


def get(kind: str, key: str):
    """The cached JSON value for (kind, key), or None when missing or the cache is off."""
    path = _path()
    if path is None:
        return None
    with closing(_connect(path)) as conn:
        row = conn.execute("SELECT value FROM entries WHERE kind = ? AND key = ?", (kind, key)).fetchone()
    return json.loads(row[0]) if row else None


def put(kind: str, key: str, value) -> None:
    """Store a JSON-serializable value; a no-op when the cache is off."""
    path = _path()
    if path is None:
        return
    with closing(_connect(path)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO entries VALUES (?, ?, ?)", (kind, key, json.dumps(value)))
