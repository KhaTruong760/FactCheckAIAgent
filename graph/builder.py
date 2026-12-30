"""Graph wiring for the fact-check pipeline.

LLM nodes are stubs that return fixed data, so the topology (fan-out, revision
loop, write/audit retry) can be tested before any prompts exist. Replace them
one at a time with the real agents via build_graph(nodes={...}). ground_check
and review need no LLM, so the real ones from agents/ are the default.
"""
from datetime import datetime, timezone

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send

from agents.ground_check import ground_check
from agents.review import review, review_queue
from graph.context import RunContext
from graph.progress import emit
from graph.state import PASSING, FactCheckInput, FactCheckOutput, FactCheckState, ResearchTask, initial_run_fields
from schemas import (
    Claim,
    Evidence,
    Report,
    SentenceVerdict,
    SubQuestion,
    Usage,
    Verdict,
)

MAX_WRITE_ATTEMPTS = 2   # write -> audit cycles before we finalize anyway


# --- stub LLM nodes (to be replaced by agents/*) ---

def plan(state: FactCheckState) -> dict:
    topic = state["topic"]
    return {
        "sub_questions": [
            SubQuestion(id="q1", text=f"What are the key facts about {topic}?"),
            SubQuestion(id="q2", text=f"What do primary sources say about {topic}?"),
        ],
        **initial_run_fields(),
        "usage": Usage(input_tokens=1),
    }


def research(task: ResearchTask) -> dict:
    sq, rnd = task["sub_question"], task["round"]
    eid, cid = f"{sq.id}-r{rnd}-e1", f"{sq.id}-r{rnd}-c1"
    # one event, so the stub graph exercises the custom stream too (runner tests, offline UI work)
    emit("research", "done", f"{sq.id}: 1 claims from 1 pages", sub_question_id=sq.id, round=rnd, claims=1, pages=1)
    evidence = Evidence(
        id=eid,
        url=f"https://example.com/{eid}",
        title="stub source",
        published_at=None,
        retrieved_at=datetime.now(timezone.utc),
        text=f"Stub evidence for: {sq.text}",
        domain_score=0.5,
    )
    claims: dict[str, Claim | None] = {
        cid: Claim(id=cid, text=f"Stub claim for {sq.id}", evidence_ids=[eid], sub_question_id=sq.id)
    }
    if task["revision"]:
        # a revision replaces the claims it was asked to fix
        claims.update({old: None for old in task["revision"].claim_ids})
    return {"evidence": {eid: evidence}, "claims": claims, "usage": Usage(input_tokens=1)}


def critique(state: FactCheckState) -> dict:
    # only judge claims that don't have a verdict yet
    pending = [c for cid, c in state["claims"].items() if cid not in state["verdicts"]]
    verdicts = {
        c.id: Verdict(
            claim_id=c.id,
            label="SUPPORTED",
            confidence=1.0,
            quote=state["evidence"][c.evidence_ids[0]].text if c.evidence_ids else "",
            evidence_id=c.evidence_ids[0] if c.evidence_ids else None,
            reason="stub",
        )
        for c in pending
    }
    return {"verdicts": verdicts, "usage": Usage(input_tokens=1)}


def write(state: FactCheckState, runtime: Runtime[RunContext] | None = None) -> dict:
    ctx = (runtime and runtime.context) or RunContext()
    if ctx.critic:
        ids = [cid for cid, v in state["verdicts"].items() if v.label in PASSING]
    else:
        ids = [cid for cid, c in state["claims"].items() if c is not None]
    report = Report(
        title=f"Fact check: {state['topic']}",
        markdown="\n".join(state["claims"][cid].text for cid in ids),
        claim_ids=ids,
    )
    return {"report": report, "write_attempts": state["write_attempts"] + 1, "usage": Usage(input_tokens=1)}


def audit(state: FactCheckState) -> dict:
    lines = state["report"].markdown.splitlines()
    sentence_verdicts = [
        SentenceVerdict(sentence_index=i, text=line, label="SUPPORTED", evidence_id=None, quote="stub")
        for i, line in enumerate(lines)
    ]
    return {"sentence_verdicts": sentence_verdicts, "usage": Usage(input_tokens=1)}


# --- deterministic nodes (no LLM; ground_check and review live in agents/) ---

def finalize(state: FactCheckState) -> dict:
    unverified = sorted(
        cid for cid in state["claims"]
        if cid not in state["verdicts"] or state["verdicts"][cid].label not in PASSING
    )
    return {"unverified_claim_ids": unverified}


# --- routers ---

def route_after_plan(state: FactCheckState) -> list[Send]:
    return [
        Send("research", ResearchTask(run_id=state["run_id"], round=0, sub_question=sq, revision=None))
        for sq in state["sub_questions"]
    ]


def route_after_research(state: FactCheckState, runtime: Runtime[RunContext]) -> str:
    # the no-Critic ablation: claims go straight to the writer, unchecked
    ctx = runtime.context or RunContext()
    return "critique" if ctx.critic else "write"


def route_after_ground_check(state: FactCheckState, runtime: Runtime[RunContext]) -> str | list[Send]:
    if not state["revision_requests"]:
        ctx = runtime.context or RunContext()
        return "review" if ctx.review and review_queue(state) else "write"
    by_id = {sq.id: sq for sq in state["sub_questions"]}
    return [
        Send("research", ResearchTask(
            run_id=state["run_id"],
            round=state["round"],
            sub_question=by_id[r.sub_question_id],
            revision=r,
        ))
        for r in state["revision_requests"]
    ]


def route_after_audit(state: FactCheckState) -> str:
    failed = any(sv.label not in PASSING for sv in state["sentence_verdicts"])
    if failed and state["write_attempts"] < MAX_WRITE_ATTEMPTS:
        return "write"
    return "finalize"


# --- assembly ---

DEFAULT_NODES = {
    "plan": plan,
    "research": research,
    "critique": critique,
    "ground_check": ground_check,
    "review": review,
    "write": write,
    "audit": audit,
    "finalize": finalize,
}


def build_graph(nodes: dict | None = None, checkpointer=None):
    """Compile the pipeline. `nodes` overrides individual node functions by name."""
    unknown = set(nodes or {}) - set(DEFAULT_NODES)
    if unknown:
        raise ValueError(f"Unknown node override(s): {sorted(unknown)}")
    impl = {**DEFAULT_NODES, **(nodes or {})}

    g = StateGraph(
        FactCheckState,
        input_schema=FactCheckInput,
        output_schema=FactCheckOutput,
        context_schema=RunContext,
    )
    for name, fn in impl.items():
        g.add_node(name, fn)

    g.add_edge(START, "plan")
    g.add_conditional_edges("plan", route_after_plan, ["research"])
    g.add_conditional_edges("research", route_after_research, ["critique", "write"])
    g.add_edge("critique", "ground_check")
    g.add_conditional_edges("ground_check", route_after_ground_check, ["research", "review", "write"])
    g.add_edge("review", "write")
    g.add_edge("write", "audit")
    g.add_conditional_edges("audit", route_after_audit, ["write", "finalize"])
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)
