from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from graph.progress import emit, stream_writer


class S(TypedDict):
    x: int


def test_emit_outside_a_graph_run_is_dropped():
    emit("research", "start", "q1: researching")  # no runnable context: must not raise
    stream_writer()({"anything": 1})


def test_emit_inside_a_graph_reaches_the_custom_stream():
    def node(state):
        emit("plan", "done", "planned 3 sub-questions", count=3)
        return {"x": 1}

    g = StateGraph(S)
    g.add_node("plan", node)
    g.add_edge(START, "plan")
    g.add_edge("plan", END)
    events = list(g.compile().stream({"x": 0}, stream_mode="custom"))
    assert events == [{"node": "plan", "kind": "done", "message": "planned 3 sub-questions", "count": 3}]
