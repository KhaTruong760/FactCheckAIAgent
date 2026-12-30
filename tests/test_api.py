import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from api.server import RunRecord, create_app
from app import run
from graph import builder
from graph.checkpoint import sqlite_checkpointer
from graph.context import RunContext


@pytest.fixture
def make_client(tmp_path):
    """A TestClient on the stub graph (or `nodes` overrides), with runs/ under tmp_path."""
    clients = []

    def make(nodes=None, **kwargs):
        client = TestClient(create_app(nodes={} if nodes is None else nodes, runs_dir=tmp_path, **kwargs))
        clients.append(client.__enter__())  # runs the lifespan: opens the checkpointer
        return client
    yield make
    for c in clients:
        c.__exit__(None, None, None)


def events(client, run_id, last_event_id=None) -> list[dict]:
    """Read the SSE stream to the end; each event as its data dict plus its SSE id."""
    headers = {"Last-Event-ID": str(last_event_id)} if last_event_id is not None else {}
    out, frame = [], {}
    with client.stream("GET", f"/runs/{run_id}/events", headers=headers) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            if line.startswith("id: "):
                frame["id"] = int(line[4:])
            elif line.startswith("event: "):
                frame["event"] = line[7:]
            elif line.startswith("data: "):
                frame["data"] = json.loads(line[6:])
            elif not line and frame:
                assert frame["event"] == frame["data"]["type"]
                out.append({**frame["data"], "_id": frame.get("id")})  # the review frame has no id
                frame = {}
    return out


def start(client, topic="Eiffel", **body) -> str:
    resp = client.post("/runs", json={"topic": topic, **body})
    assert resp.status_code == 201, resp.text
    return resp.json()["run_id"]


def test_run_streams_start_progress_nodes_then_done(make_client):
    client = make_client()
    run_id = start(client)
    evs = events(client, run_id)
    assert [e["_id"] for e in evs] == list(range(len(evs)))
    assert evs[0] == {"type": "start", "run_id": run_id, "topic": "Eiffel", "mode": "topic", "resumed": False, "_id": 0}
    assert evs[-1]["type"] == "done" and evs[-1]["usage"]["total"]["input_tokens"] == 6  # stub usage, one per LLM call
    nodes = [e["node"] for e in evs if e["type"] == "node"]
    assert nodes[0] == "plan" and nodes[-1] == "finalize"
    assert any(e["type"] == "progress" and e["node"] == "research" for e in evs)


def test_node_events_carry_evidence_as_urls_only(make_client):
    client = make_client()
    evs = events(client, start(client))
    research = [e for e in evs if e["type"] == "node" and e["node"] == "research"]
    assert research and all(isinstance(url, str) for e in research for url in e["evidence"].values())


def test_reconnect_replays_after_last_event_id(make_client):
    client = make_client()
    run_id = start(client)
    full = events(client, run_id)
    assert events(client, run_id, last_event_id=3) == full[4:]


def test_result_has_report_claims_evidence_and_usage(make_client):
    client = make_client()
    run_id = start(client, "The Eiffel Tower opened in 1889", mode="claim")
    events(client, run_id)
    body = client.get(f"/runs/{run_id}").json()
    assert body["status"] == "done" and body["mode"] == "claim"
    assert body["markdown"].startswith("# Fact check: The Eiffel Tower opened in 1889")
    assert set(body["report"]["claim_ids"]) <= set(body["claims"])
    assert all(ev["text"] for ev in body["evidence"].values())  # full pages here, for hover-to-quote
    assert body["verdicts"] and body["sentence_verdicts"]
    assert set(body["usage"]["by_node"]) == {"plan", "research", "critique", "write", "audit"}
    assert body["elapsed_s"] is not None


def test_run_options_reach_the_graph(make_client):
    def critique(state):
        out = builder.critique(state)
        out["verdicts"] = {c: v.model_copy(update={"label": "UNSUPPORTED"}) for c, v in out["verdicts"].items()}
        return out
    client = make_client({"critique": critique})
    evs = events(client, start(client, max_rounds=1))
    checks = [e["kind"] for e in evs if e["type"] == "progress" and e["node"] == "ground_check"]
    assert checks == ["revise", "pass"]


@pytest.mark.parametrize("body", [{"topic": "x"}, {"topic": "Eiffel", "mode": "essay"},
                                  {"topic": "Eiffel", "max_rounds": 9}])
def test_bad_requests_are_rejected(make_client, body):
    assert make_client().post("/runs", json=body).status_code == 422


def test_unknown_runs_are_404(make_client):
    client = make_client()
    assert client.get("/runs/nope").status_code == 404
    assert client.get("/runs/nope/events").status_code == 404
    assert client.post("/runs/nope/resume").status_code == 404
    assert client.get("/runs/..%2Fetc").status_code in (400, 404)


def test_failed_run_reports_error_and_resumes(make_client):
    broken = {"on": True}

    def research(task):
        if broken["on"] and task["sub_question"].id == "q2":
            raise RuntimeError("search API down")
        return builder.research(task)

    client = make_client({"research": research})
    run_id = start(client)
    evs = events(client, run_id)
    assert evs[-1]["type"] == "error" and "search API down" in evs[-1]["message"]
    assert client.get(f"/runs/{run_id}").json()["status"] == "failed"

    broken["on"] = False
    assert client.post(f"/runs/{run_id}/resume").status_code == 202
    evs = events(client, run_id)
    assert evs[0]["resumed"] is True and evs[-1]["type"] == "done"
    assert [e["node"] for e in evs if e["type"] == "node"].count("plan") == 0  # finished steps don't rerun
    assert client.get(f"/runs/{run_id}").json()["status"] == "done"
    assert client.post(f"/runs/{run_id}/resume").status_code == 409


def test_concurrent_runs_are_capped(make_client):
    release = threading.Event()

    def research(task):
        release.wait(timeout=10)
        return builder.research(task)

    client = make_client({"research": research}, max_active_runs=1)
    first = start(client)
    assert client.post("/runs", json={"topic": "Louvre"}).status_code == 429
    release.set()
    assert events(client, first)[-1]["type"] == "done"
    start(client, "Louvre")


def test_real_nodes_need_api_keys(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with TestClient(create_app(nodes=None, runs_dir=tmp_path)) as client:
        resp = client.post("/runs", json={"topic": "Eiffel"})
    assert resp.status_code == 503 and "ANTHROPIC_API_KEY" in resp.json()["detail"]


def test_runs_from_the_cli_are_readable(make_client, tmp_path):
    with sqlite_checkpointer(tmp_path / "checkpoints.sqlite") as cp:
        run("Eiffel", RunContext(), run_id="cli1", nodes={}, checkpointer=cp)
    body = make_client().get("/runs/cli1").json()
    assert body["status"] == "done" and body["markdown"]
    assert body["usage"]["by_node"] is None and body["usage"]["total"]["input_tokens"] == 6
    # not timed by this server: wall-clock comes from the checkpoints instead
    assert isinstance(body["elapsed_s"], float) and 0 <= body["elapsed_s"] < 5


# --- human review ---

def partial_critique(state):
    """The stub critic, but it leaves both claims PARTIAL, so every run that allows it gets reviewed."""
    out = builder.critique(state)
    out["verdicts"] = {c: v.model_copy(update={"label": "PARTIAL", "reason": "no date"}) for c, v in out["verdicts"].items()}
    return out


Q1, Q2 = "q1-r0-c1", "q2-r0-c1"


def paused_run(client) -> str:
    run_id = start(client, max_rounds=0)
    evs = events(client, run_id)
    assert evs[-1] == {"type": "review", "run_id": run_id, "_id": None}  # the stream ends at the pause
    return run_id


def test_partial_claims_pause_the_run_until_decided(make_client):
    client = make_client({"critique": partial_critique})
    run_id = paused_run(client)
    body = client.get(f"/runs/{run_id}").json()
    assert body["status"] == "review" and body["report"] is None
    assert body["review_claim_ids"] == [Q1, Q2]

    resp = client.post(f"/runs/{run_id}/review", json={"decisions": {Q1: "approve", Q2: "reject"}})
    assert resp.status_code == 202, resp.text
    evs = events(client, run_id)
    # one continuous log: it still starts at the plan, and the answered pause is not replayed
    nodes = [e["node"] for e in evs if e["type"] == "node"]
    assert nodes == ["plan", "research", "research", "critique", "ground_check", "review", "write", "audit", "finalize"]
    assert [e["type"] for e in evs].count("review") == 0 and evs[-1]["type"] == "done"
    assert evs[-1]["usage"]["total"]["input_tokens"] == 6  # the steps before the pause are counted too

    body = client.get(f"/runs/{run_id}").json()
    assert body["status"] == "done" and body["review_claim_ids"] == []
    assert body["report"]["claim_ids"] == [Q1] and body["unverified_claim_ids"] == [Q2]
    assert body["verdicts"][Q1]["label"] == "SUPPORTED"
    assert body["verdicts"][Q2]["label"] == "UNSUPPORTED"
    assert body["verdicts"][Q1]["reason"] == "Approved by a human reviewer (critic: PARTIAL). no date"


def test_review_can_be_skipped(make_client):
    client = make_client({"critique": partial_critique})
    run_id = paused_run(client)
    assert client.post(f"/runs/{run_id}/review", json={"decisions": {}}).status_code == 202
    assert events(client, run_id)[-1]["type"] == "done"
    body = client.get(f"/runs/{run_id}").json()
    assert body["report"]["claim_ids"] == [] and body["unverified_claim_ids"] == [Q1, Q2]
    assert body["verdicts"][Q1]["label"] == "PARTIAL"


def test_paused_run_survives_a_server_restart(tmp_path):
    def server():
        return TestClient(create_app(nodes={"critique": partial_critique}, runs_dir=tmp_path))

    with server() as client:
        run_id = paused_run(client)
    with server() as client:
        assert client.get(f"/runs/{run_id}").json()["status"] == "review"
        assert client.post(f"/runs/{run_id}/review", json={"decisions": {Q2: "approve"}}).status_code == 202
        evs = events(client, run_id)
        assert evs[0]["resumed"] is True and evs[-1]["type"] == "done"
        assert [e["node"] for e in evs if e["type"] == "node"] == ["review", "write", "audit", "finalize"]
        assert client.get(f"/runs/{run_id}").json()["report"]["claim_ids"] == [Q2]


def test_bad_reviews_are_rejected_and_leave_the_run_paused(make_client):
    client = make_client({"critique": partial_critique})
    run_id = paused_run(client)
    url = f"/runs/{run_id}/review"
    assert client.post(url, json={"decisions": {"nope": "approve"}}).status_code == 422
    assert client.post(url, json={"decisions": {Q1: "maybe"}}).status_code == 422
    assert client.post(f"/runs/{run_id}/resume").status_code == 409  # needs decisions, not a plain resume
    assert client.get(f"/runs/{run_id}").json()["status"] == "review"

    assert client.post(url, json={"decisions": {Q1: "approve"}}).status_code == 202
    events(client, run_id)
    assert client.post(url, json={"decisions": {Q1: "approve"}}).status_code == 409
    assert client.post("/runs/nope/review", json={"decisions": {}}).status_code == 404


def test_paused_runs_do_not_use_up_the_run_limit(make_client):
    client = make_client({"critique": partial_critique}, max_active_runs=1)
    paused_run(client)
    paused_run(client)


def test_elapsed_time_leaves_out_the_wait_for_the_reviewer():
    rec = RunRecord("r", RunContext(), started_at=100.0)
    rec.pause()
    rec.paused_at = 130.0
    rec.unpause()
    assert rec.running and time.time() - rec.started_at == pytest.approx(30, abs=1)
