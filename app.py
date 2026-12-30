"""CLI entry point: `python app.py "topic"` prints a cited Markdown fact-check report.

`python app.py --claim "The Eiffel Tower opened in 1889"` checks a claim instead
and opens the report with a rating (true, false, mixed, ...).

Every step is checkpointed to runs/checkpoints.sqlite and traced to
runs/<run_id>.jsonl, so a killed run continues with `python app.py --resume <run_id>`.

Uses the real planner, researcher, critic, ground_check, writer and audit;
finalize is still the version in graph/builder.py, so sentences that fail the
audit twice stay in the report.
Progress and cost go to stderr, the report to stdout (or --out).
"""
import argparse
import os
import re
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from langgraph.types import Command

from agents.audit import audit_agent
from agents.critique import critic_agent
from agents.planner import planner_agent
from agents.researcher import research_agent
from agents.review import Decision
from agents.writer import CITATION, writer_agent
from graph.builder import build_graph
from graph.checkpoint import memory_checkpointer, sqlite_checkpointer
from graph.context import RunContext
from graph.trace import JsonlTrace
from llm import PRICES
from schemas import Claim, Evidence, Report, Usage

REAL_NODES = {
    "plan": planner_agent, 
    "research": research_agent, 
    "critique": critic_agent, 
    "write": writer_agent,
    "audit": audit_agent
}

INTERRUPT = "__interrupt__"  # key of the "updates" chunk LangGraph sends when a node calls interrupt()

REQUIRED_KEYS = ("ANTHROPIC_API_KEY", "TAVILY_API_KEY")

RATING_LABELS = {
    "TRUE": "True",
    "FALSE": "False",
    "MIXED": "Mixed",
    "DISPUTED": "Disputed",
    "NOT_ENOUGH_EVIDENCE": "Not enough evidence",
}


class UnknownRun(LookupError):
    pass


class ReviewPending(RuntimeError):
    """The run is paused at the review node; it needs decisions, which only the API takes."""


def run(topic: str | None, ctx: RunContext, run_id: str | None = None, nodes: dict | None = None,
        log=lambda msg: None, mode: str = "topic", checkpointer=None,
        trace: JsonlTrace | None = None, max_concurrency: int | None = None) -> tuple[dict, dict[str, Usage]]:
    """Run the pipeline; return its full final state (not just FactCheckOutput) and usage per node.

    With topic=None, continue run_id from its last checkpoint instead of starting a new run.
    Usage per node then only covers the steps run in this call. max_concurrency=1 runs the
    research branches one after another (the Week 5 sequential baseline).

    Raises ReviewPending if the run stops for human review: with ctx.review, or when
    resuming a run the API paused there.
    """
    graph, config, inputs = _prepare(topic, run_id, nodes, mode, checkpointer, max_concurrency)
    if inputs is None and not graph.get_state(config).values:
        raise UnknownRun(f"No checkpoint for run {config['configurable']['thread_id']!r}")
    by_node: dict[str, Usage] = {}
    for update in graph.stream(inputs, config, context=ctx, stream_mode="updates"):
        if INTERRUPT in update:
            continue
        for node, delta in update.items():
            log(f"  done: {node}")
            _record(by_node, node, delta, trace)
    snap = graph.get_state(config)
    if snap.interrupts:
        raise ReviewPending(f"Run {config['configurable']['thread_id']} is waiting for human review")
    return snap.values, by_node


async def astream_run(topic: str | None, ctx: RunContext, run_id: str | None = None, nodes: dict | None = None,
                      mode: str = "topic", checkpointer=None, trace: JsonlTrace | None = None,
                      max_concurrency: int | None = None,
                      decisions: dict[str, Decision] | None = None) -> AsyncIterator[dict]:
    """run() as an async stream of events, for the API's SSE endpoint. Same arguments, except
    `checkpointer` must support async (async_sqlite_checkpointer or memory_checkpointer), and
    `decisions` (with topic=None) answers a run paused for human review: see agents/review.py.

    Yields, in order:
      {"type": "progress", "node", "kind", "message", ...}  from emit() inside nodes (graph/progress.py)
      {"type": "node", "node": name, "update": delta}       when a node finishes; delta holds Pydantic models
      {"type": "done", "run_id", "state", "usage"}          once, at the end: full final state, usage per node
      {"type": "review", "run_id", "claim_ids", "usage"}    instead of "done", if the run paused for human review
    """
    graph, config, inputs = _prepare(topic, run_id, nodes, mode, checkpointer, max_concurrency)
    if decisions is not None:
        # nested, since LangGraph reads a bare dict as {interrupt id: value} when it's empty
        inputs = Command(resume={"decisions": decisions})
    if topic is None and not (await graph.aget_state(config)).values:
        raise UnknownRun(f"No checkpoint for run {config['configurable']['thread_id']!r}")
    by_node: dict[str, Usage] = {}
    async for stream_mode, chunk in graph.astream(inputs, config, context=ctx, stream_mode=["updates", "custom"]):
        if stream_mode == "custom":
            yield {"type": "progress", **chunk}
            continue
        if INTERRUPT in chunk:
            continue
        for node, delta in chunk.items():
            _record(by_node, node, delta, trace)
            yield {"type": "node", "node": node, "update": delta}
    run_id, snap = config["configurable"]["thread_id"], await graph.aget_state(config)
    if snap.interrupts:
        yield {"type": "review", "run_id": run_id, **snap.interrupts[0].value, "usage": by_node}
    else:
        yield {"type": "done", "run_id": run_id, "state": snap.values, "usage": by_node}


def _prepare(topic, run_id, nodes, mode, checkpointer, max_concurrency):
    """Compile the graph and build (graph, config, inputs); inputs is None when resuming."""
    run_id = run_id or uuid.uuid4().hex[:8]
    # without a persistent checkpointer, this one is only here to read claims/evidence back
    graph = build_graph(REAL_NODES if nodes is None else nodes,
                        checkpointer=checkpointer or memory_checkpointer())
    config = {
        "configurable": {"thread_id": run_id},
        "recursion_limit": 50,
        # names the LangSmith trace and makes it searchable by run id (matches runs/<run_id>.jsonl)
        "run_name": "factcheck",
        "metadata": {"run_id": run_id, "mode": mode, "resumed": topic is None},
    }
    if max_concurrency:
        config["max_concurrency"] = max_concurrency
    if topic is None:
        # the resume check is left to the caller: get_state vs. aget_state
        return graph, config, None
    return graph, config, {"run_id": run_id, "topic": topic, "mode": mode}


def _record(by_node: dict[str, Usage], node: str, delta: dict | None, trace: JsonlTrace | None) -> None:
    if trace:
        trace.write(node, delta)
    # each update is that node's own return value, so its usage is the node's delta
    if delta and delta.get("usage"):
        by_node[node] = by_node.get(node, Usage()) + delta["usage"]


def format_usage(by_node: dict[str, Usage]) -> str:
    """One line per node plus a total, e.g. for stderr after a run."""
    rows = [*by_node.items(), ("total", sum(by_node.values(), Usage()))]
    width = max(len(name) for name, _ in rows)
    return "\n".join(
        f"  {name:<{width}}  {u.input_tokens:>9,} in ({u.cache_read_tokens:>9,} cached)"
        f"  {u.output_tokens:>7,} out  ${u.cost_usd:.4f}"
        for name, u in rows
    )


def render_markdown(report: Report, claims: dict[str, Claim], evidence: dict[str, Evidence],
                    unverified_claim_ids: list[str] = ()) -> str:
    """Swap [claim:ID] citations for numbered sources [1] and append the source list.

    Sources are numbered in order of first citation, and a claim backed by several
    pages cites all of them.
    """
    numbers: dict[str, int] = {}  # evidence id -> source number

    def cite(m: re.Match) -> str:
        claim = claims.get(m.group(2))
        if claim is None:
            return ""
        refs = []
        for eid in claim.evidence_ids:
            if eid in evidence:
                n = numbers.setdefault(eid, len(numbers) + 1)
                if n not in refs:
                    refs.append(n)
        return m.group(1) + "".join(f"[{n}]" for n in refs)

    body = CITATION.sub(cite, report.markdown)
    body = re.sub(r"\[(\d+)\](?:\s*\[\1\])+", r"[\1]", body)  # adjacent claims from the same page
    lines = [f"# {report.title}", ""]
    if report.rating:
        lines += [f"**Verdict: {RATING_LABELS[report.rating]}**", ""]
    lines.append(body)

    if numbers:
        lines += ["", "## Sources", ""]
        for eid, n in numbers.items():
            ev = evidence[eid]
            date = f" ({ev.published_at.isoformat()})" if ev.published_at else ""
            lines.append(f"{n}. [{ev.title or ev.url}]({ev.url}){date}")

    unverified = [claims[cid].text for cid in unverified_claim_ids if cid in claims]
    if unverified:
        lines += ["", "## Could not verify", ""]
        lines += [f"- {text}" for text in unverified]
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    defaults = RunContext()
    p = argparse.ArgumentParser(description="Research a topic and print a cited fact-check report.")
    p.add_argument("topic", nargs="?", help="what to fact-check, e.g. \"the Eiffel Tower\"")
    p.add_argument("--claim", action="store_true",
                   help="treat the input as a claim to rate, e.g. \"The Eiffel Tower opened in 1889\"")
    p.add_argument("--out", type=Path, help="write the Markdown report here instead of stdout")
    p.add_argument("--run-id", help="thread id for this run (default: random)")
    p.add_argument("--resume", metavar="RUN_ID", help="continue a killed or failed run from its last checkpoint")
    p.add_argument("--runs-dir", type=Path, default=Path("runs"), help="where checkpoints and traces go")
    p.add_argument("--max-sub-questions", type=int, default=defaults.max_sub_questions)
    p.add_argument("--max-tool-calls", type=int, default=defaults.max_research_tool_calls,
                   help="searches + fetches per sub-question")
    p.add_argument("--max-rounds", type=int, default=defaults.max_rounds, help="revision rounds after research")
    p.add_argument("--max-cost", type=float, default=defaults.max_cost_usd,
                   help="USD; no new revision round once a run has spent this much")
    for role in ("planner", "researcher", "critic", "writer"):
        p.add_argument(f"--{role}-model", default=getattr(defaults, f"{role}_model"), choices=sorted(PRICES))
    args = p.parse_args(argv)
    if (args.topic is None) == (args.resume is None):
        p.error("give a topic or --resume RUN_ID, not both")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    missing = [k for k in REQUIRED_KEYS if not os.getenv(k)]
    if missing:
        print(f"Missing {', '.join(missing)}; set them in .env", file=sys.stderr)
        return 2

    ctx = RunContext(
        planner_model=args.planner_model,
        researcher_model=args.researcher_model,
        critic_model=args.critic_model,
        writer_model=args.writer_model,
        max_sub_questions=args.max_sub_questions,
        max_research_tool_calls=args.max_tool_calls,
        max_rounds=args.max_rounds,
        max_cost_usd=args.max_cost,
    )
    
    log = lambda msg: print(msg, file=sys.stderr, flush=True)
    mode = "claim" if args.claim else "topic"
    run_id = args.resume or args.run_id or uuid.uuid4().hex[:8]
    if args.resume:
        log(f"Resuming run {run_id}...")
    else:
        log(f"Fact-checking {mode} {args.topic!r} (run {run_id})...")
    try:
        with sqlite_checkpointer(args.runs_dir / "checkpoints.sqlite") as cp, \
                JsonlTrace(args.runs_dir / f"{run_id}.jsonl") as trace:
            state, by_node = run(args.topic, ctx, run_id=run_id, log=log, mode=mode, checkpointer=cp, trace=trace)
    except UnknownRun as e:
        log(str(e))
        return 2
    except ReviewPending as e:
        log(f"{e}. Open it in the web UI to approve or reject its claims.")
        return 2
    except KeyboardInterrupt:
        log(f"Interrupted. Continue with: python app.py --resume {run_id}")
        return 130
    except Exception:
        log(f"Run failed. After fixing the cause, continue with: python app.py --resume {run_id}")
        raise

    markdown = render_markdown(state["report"], state["claims"], state["evidence"],
                               state.get("unverified_claim_ids", []))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(markdown)
        log(f"Report written to {args.out}")
    else:
        print(markdown)

    log("Usage by node:\n" + format_usage(by_node))
    return 0


if __name__ == "__main__":
    sys.exit(main())
