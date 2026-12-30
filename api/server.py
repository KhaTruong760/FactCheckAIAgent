"""HTTP API: start a fact-check, watch it live over SSE, read the result.

    POST /runs                  {"topic": "...", "mode": "topic"|"claim"}  -> {"run_id": ...}
    GET  /runs/{id}/events      Server-Sent Events, replayed from the start (or after Last-Event-ID)
    GET  /runs/{id}             status plus the run's state: report, claims, evidence, verdicts, usage
    POST /runs/{id}/resume      continue a failed or interrupted run from its last checkpoint
    POST /runs/{id}/review      {"decisions": {claim_id: "approve"|"reject"}}  answer a run paused for human review

Run with `uvicorn api.server:app --reload`. FACTCHECK_STUB=1 swaps in the stub nodes
from graph/builder.py: no API keys, no cost, instant runs, for working on the UI.

Each run executes in a background task, not inside the SSE request, so closing the tab
doesn't kill a paid run. Its events are kept in memory: every viewer and every
reconnect replays them from the event id it last saw. Graph state lives in the same
runs/checkpoints.sqlite as the CLI's, so runs started from either can be read or resumed
by the other; the in-memory event log and per-node usage only cover runs started by this
server process.

A run with claims the critic left PARTIAL pauses in status "review" (agents/review.py). Its
event stream ends there; after the decisions are posted, the same stream replays and carries on.
"""
import asyncio
import json
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from pydantic_core import to_jsonable_python

from agents.review import Decision
from app import REQUIRED_KEYS, REAL_NODES, UnknownRun, astream_run, render_markdown
from graph.builder import build_graph
from graph.checkpoint import async_sqlite_checkpointer
from graph.context import RunContext
from graph.trace import JsonlTrace, trace_record
from schemas import Usage

log = logging.getLogger(__name__)

HEARTBEAT_S = 15  # SSE comment line while a run is quiet, so proxies don't close the stream
RUN_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")  # run ids name trace files: no path tricks


class RunRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500, description="the subject to research, or the claim to check")
    mode: Literal["topic", "claim"] = "topic"
    max_rounds: int | None = Field(None, ge=0, le=3, description="revision rounds; default from RunContext")
    max_sub_questions: int | None = Field(None, ge=1, le=8)


class ReviewRequest(BaseModel):
    decisions: dict[str, Decision] = Field(description="by claim id; a claim left out stays out of the report")


@dataclass
class RunRecord:
    """One run started by this process: its event log, and a signal for viewers waiting on the next event."""
    run_id: str
    ctx: RunContext
    status: Literal["running", "review", "done", "failed"] = "running"
    error: str | None = None
    events: list[dict] = field(default_factory=list)
    usage: dict[str, Usage] = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    paused_at: float | None = None  # set while waiting for a reviewer
    changed: asyncio.Event = field(default_factory=asyncio.Event)

    def add(self, event: dict) -> None:
        self.events.append(event)
        self.notify()

    def notify(self) -> None:
        # wake everyone waiting, then give later waiters a fresh event to wait on
        self.changed.set()
        self.changed = asyncio.Event()

    def pause(self) -> None:
        self.status, self.paused_at = "review", time.time()
        self.notify()

    def unpause(self) -> None:
        self.started_at += time.time() - self.paused_at  # elapsed time leaves out the wait for a person
        self.status, self.paused_at = "running", None

    def add_usage(self, by_node: dict[str, Usage]) -> None:
        for node, usage in by_node.items():
            self.usage[node] = self.usage.get(node, Usage()) + usage

    @property
    def running(self) -> bool:
        return self.status == "running"


def create_app(nodes: dict | None = None, runs_dir: Path = Path("runs"), max_active_runs: int = 2,
               cors_origins: list[str] = ("http://localhost:5173",)) -> FastAPI:
    """nodes=None runs the real agents; {} runs the stubs (see FACTCHECK_STUB)."""
    runs: dict[str, RunRecord] = {}
    tasks: set[asyncio.Task] = set()  # strong refs: the loop only keeps weak ones

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        async with async_sqlite_checkpointer(runs_dir / "checkpoints.sqlite") as cp:
            api.state.checkpointer = cp
            # only for reading state back; each run compiles its own in astream_run
            api.state.graph = build_graph(REAL_NODES if nodes is None else nodes, checkpointer=cp)
            yield
            for task in tasks:
                task.cancel()  # each finished step is checkpointed, so these can be resumed later

    api = FastAPI(title="FactCheck AI Agent", lifespan=lifespan)
    api.add_middleware(CORSMiddleware, allow_origins=list(cors_origins), allow_methods=["*"], allow_headers=["*"])

    def check_capacity() -> None:
        if nodes is None:
            missing = [k for k in REQUIRED_KEYS if not os.getenv(k)]
            if missing:
                raise HTTPException(503, f"Server is missing {', '.join(missing)}")
        if sum(r.running for r in runs.values()) >= max_active_runs:
            raise HTTPException(429, f"{max_active_runs} runs already in progress; try again when one finishes")

    def start(topic: str | None, run_id: str, ctx: RunContext, mode: str = "topic",
              decisions: dict[str, Decision] | None = None) -> None:
        check_capacity()
        rec = runs[run_id] = RunRecord(run_id, ctx)
        rec.add({"type": "start", "run_id": run_id, "topic": topic, "mode": mode, "resumed": topic is None})
        launch(rec, topic, mode, decisions)

    def launch(rec: RunRecord, topic: str | None, mode: str, decisions: dict[str, Decision] | None) -> None:
        task = asyncio.create_task(drive(rec, topic, mode, decisions))
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    async def drive(rec: RunRecord, topic: str | None, mode: str, decisions: dict[str, Decision] | None) -> None:
        try:
            with JsonlTrace(runs_dir / f"{rec.run_id}.jsonl") as trace:
                async for event in astream_run(topic, rec.ctx, run_id=rec.run_id, nodes=nodes, mode=mode,
                                               checkpointer=api.state.checkpointer, trace=trace,
                                               decisions=decisions):
                    if event["type"] == "review":
                        rec.add_usage(event["usage"])
                        rec.pause()
                    elif event["type"] == "done":
                        rec.add_usage(event["usage"])
                        rec.status, rec.finished_at = "done", time.time()
                        rec.add(done_event(rec))
                    else:
                        rec.add(to_wire(event))
        except asyncio.CancelledError:
            rec.status, rec.error, rec.finished_at = "failed", "server shut down", time.time()
            raise
        except Exception as e:
            log.exception("run %s failed", rec.run_id)
            rec.status, rec.error, rec.finished_at = "failed", f"{type(e).__name__}: {e}", time.time()
            rec.add({"type": "error", "run_id": rec.run_id, "message": rec.error, "resumable": True})

    async def snapshot(run_id: str):
        snap = await api.state.graph.aget_state({"configurable": {"thread_id": run_id}})
        return snap if snap.values else None

    def check_id(run_id: str) -> None:
        if not RUN_ID.match(run_id):
            raise HTTPException(400, "Bad run id")

    @api.get("/health")
    async def health():
        return {"ok": True, "stub": nodes is not None}

    @api.post("/runs", status_code=201)
    async def create_run(req: RunRequest):
        overrides = {k: v for k, v in req.model_dump(include={"max_rounds", "max_sub_questions"}).items()
                     if v is not None}
        run_id = uuid.uuid4().hex[:8]
        start(req.topic, run_id, RunContext(review=True, **overrides), req.mode)
        return {"run_id": run_id}

    @api.post("/runs/{run_id}/resume", status_code=202)
    async def resume_run(run_id: str):
        check_id(run_id)
        if run_id in runs and runs[run_id].running:
            raise HTTPException(409, "Run is still in progress")
        snap = await snapshot(run_id)
        if snap is None:
            raise HTTPException(404, f"No checkpoint for run {run_id!r}")
        if snap.interrupts:
            raise HTTPException(409, "Run is waiting for review")
        if not snap.next:
            raise HTTPException(409, "Run already finished")
        # RunContext isn't checkpointed: a resumed run continues on the defaults
        start(None, run_id, RunContext(review=True), snap.values.get("mode", "topic"))
        return {"run_id": run_id}

    @api.post("/runs/{run_id}/review", status_code=202)
    async def review_run(run_id: str, req: ReviewRequest):
        check_id(run_id)
        snap = await snapshot(run_id)
        if snap is None:
            raise HTTPException(404, f"No checkpoint for run {run_id!r}")
        # the record is read after the await: of two reviewers answering at once, the second gets a 409
        rec = runs.get(run_id)
        if not snap.interrupts or (rec and rec.status != "review"):
            raise HTTPException(409, "Run is not waiting for review")
        unknown = set(req.decisions) - set(review_claim_ids(snap))
        if unknown:
            raise HTTPException(422, f"Not up for review: {', '.join(sorted(unknown))}")
        mode = snap.values.get("mode", "topic")
        if rec is None:  # paused before this server started
            start(None, run_id, RunContext(review=True), mode, req.decisions)
        else:
            check_capacity()
            rec.unpause()
            launch(rec, None, mode, req.decisions)
        return {"run_id": run_id}

    @api.get("/runs/{run_id}")
    async def get_run(run_id: str):
        check_id(run_id)
        rec, snap = runs.get(run_id), await snapshot(run_id)
        if rec is None and snap is None:
            raise HTTPException(404, f"No run {run_id!r}")
        view = run_view(run_id, rec, snap)
        if rec is None:
            history = api.state.graph.aget_state_history({"configurable": {"thread_id": run_id}})
            view["elapsed_s"] = checkpoint_span([s.created_at async for s in history])
        return to_jsonable_python(view)

    @api.get("/runs/{run_id}/events")
    async def run_events(run_id: str, request: Request):
        check_id(run_id)
        rec = runs.get(run_id)
        if rec is None:
            raise HTTPException(404, f"No live events for run {run_id!r}; GET /runs/{run_id} for its result")
        last = request.headers.get("last-event-id", "")
        after = int(last) if last.isdigit() else -1  # EventSource sends this when it reconnects
        return StreamingResponse(sse(rec, after + 1), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return api


async def sse(rec: RunRecord, start: int):
    """The run's events from index `start` as SSE frames, live until the run finishes or pauses for review."""
    i = start
    while True:
        waiter = rec.changed  # taken before reading: an event added after this wakes us
        while i < len(rec.events):
            event = rec.events[i]
            yield f"id: {i}\nevent: {event['type']}\ndata: {json.dumps(event, default=to_jsonable_python)}\n\n"
            i += 1
        if rec.status == "review":
            # made up here, not logged: once answered, a replay shouldn't stop at the old pause.
            # No id either, so a client that reconnects continues from the last logged event
            yield f"event: review\ndata: {json.dumps({'type': 'review', 'run_id': rec.run_id})}\n\n"
        if not rec.running:
            return
        try:
            await asyncio.wait_for(waiter.wait(), HEARTBEAT_S)
        except TimeoutError:
            yield ": ping\n\n"


def to_wire(event: dict) -> dict:
    """A JSON-ready copy of an astream_run event. Node updates are slimmed as in the trace:
    evidence as id -> URL, since full pages would make each research event hundreds of KB."""
    if event["type"] == "node":
        return {"type": "node", **trace_record(event["node"], event["update"])}
    return event  # progress events are flat dicts already


def done_event(rec: RunRecord) -> dict:
    return {
        "type": "done",
        "run_id": rec.run_id,
        "elapsed_s": round(rec.finished_at - rec.started_at, 1),
        "usage": {"by_node": rec.usage, "total": sum(rec.usage.values(), Usage())},
    }


def checkpoint_span(created_at: list[str | None]) -> float | None:
    """Seconds from a run's first checkpoint to its last, for runs this process didn't
    time itself. A run resumed later counts the time it sat stopped."""
    times = [datetime.fromisoformat(t) for t in created_at if t]
    if len(times) < 2:
        return None
    return round((max(times) - min(times)).total_seconds(), 1)


def review_claim_ids(snap) -> list[str]:
    """The claims a paused run asks a person about; [] for any other run."""
    return [cid for i in snap.interrupts for cid in i.value["claim_ids"]] if snap else []


def run_view(run_id: str, rec: RunRecord | None, snap) -> dict:
    """Everything the UI shows for a run: status, report, the claims and evidence behind it, cost."""
    state = snap.values if snap else {}
    if rec is not None:
        status = rec.status
    else:  # started by the CLI or an earlier server process
        status = "done" if not snap.next else "review" if snap.interrupts else "interrupted"
    report = state.get("report")
    claims, evidence = state.get("claims", {}), state.get("evidence", {})
    unverified = state.get("unverified_claim_ids", [])
    return {
        "run_id": run_id,
        "status": status,
        "error": rec.error if rec else None,
        "topic": state.get("topic"),
        "mode": state.get("mode", "topic"),
        "elapsed_s": round(rec.finished_at - rec.started_at, 1) if rec and rec.finished_at else None,
        "round": state.get("round", 0),
        "sub_questions": state.get("sub_questions", []),
        "report": report,
        "markdown": render_markdown(report, claims, evidence, unverified) if report else None,
        "claims": claims,
        "evidence": evidence,
        "verdicts": state.get("verdicts", {}),
        "sentence_verdicts": state.get("sentence_verdicts", []),
        "unverified_claim_ids": unverified,
        "review_claim_ids": review_claim_ids(snap),
        "usage": {"by_node": rec.usage if rec else None, "total": state.get("usage", Usage())},
    }


app = create_app(
    nodes={} if os.getenv("FACTCHECK_STUB") == "1" else None,
    runs_dir=Path(os.getenv("FACTCHECK_RUNS_DIR", "runs")),
    max_active_runs=int(os.getenv("FACTCHECK_MAX_ACTIVE_RUNS", "2")),
    cors_origins=os.getenv("FACTCHECK_CORS_ORIGINS", "http://localhost:5173").split(","),
)
