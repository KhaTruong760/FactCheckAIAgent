"""Graphs for `langgraph dev` (LangGraph Studio), listed in langgraph.json.

    factcheck       the real agents, as `python app.py` runs them (needs API keys, costs money)
    factcheck_stub  the stub nodes from graph/builder.py: free and instant, for poking at the topology

No checkpointer here: the dev server brings its own. The input form asks for run_id,
topic and mode (FactCheckInput); any run_id works. RunContext knobs go in the
assistant's context in Studio, else the defaults apply.
"""
from app import REAL_NODES
from graph.builder import build_graph

factcheck = build_graph(REAL_NODES)
factcheck_stub = build_graph({})
