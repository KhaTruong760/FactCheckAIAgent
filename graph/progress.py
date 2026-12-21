"""Progress events for the live pipeline view, sent on the graph's "custom" stream.

Nodes call emit(...) at the moments a viewer cares about ("fetched 4 pages",
"critic flagged 2 claims"); the "updates" stream already says when a node finishes.
Every event is a flat, JSON-ready dict:

    {"node": "research", "kind": "tool", "message": "q2: fetched who.int (3/8 tool calls)", ...data}

`message` is for a log line, the other keys for the UI to draw from. Outside a
streamed run (evals call agents directly, the CLI streams "updates" only) events
are dropped, so nodes never need to check.
"""
from collections.abc import Callable

from langgraph.config import get_stream_writer

Writer = Callable[[dict], None]


def stream_writer() -> Writer:
    """The run's custom-stream writer, or a no-op outside a graph run.

    Capture it in the node's own thread and pass it down: tools inside a nested
    agent, or worker threads, don't see the node's run context.
    """
    try:
        return get_stream_writer()
    except RuntimeError:  # "Called get_config outside of a runnable context"
        return lambda _: None


def event(node: str, kind: str, message: str, **data) -> dict:
    return {"node": node, "kind": kind, "message": message, **data}


def emit(node: str, kind: str, message: str, **data) -> None:
    stream_writer()(event(node, kind, message, **data))
