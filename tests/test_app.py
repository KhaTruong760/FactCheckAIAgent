import asyncio
import threading
from datetime import date, datetime, timezone

import pytest

import app
from app import ReviewPending, UnknownRun, astream_run, format_usage, main, parse_args, render_markdown, run
from graph import builder
from graph.checkpoint import async_sqlite_checkpointer, sqlite_checkpointer
from graph.context import RunContext
from graph.trace import JsonlTrace, read_trace
from schemas import Claim, Evidence, Report, Usage


def _ev(eid, title="Page", published_at=None):
    return Evidence(id=eid, url=f"https://example.com/{eid}", title=title, published_at=published_at,
                    retrieved_at=datetime.now(timezone.utc), text="t", domain_score=0.5)


def _claim(cid, *evidence_ids):
    return Claim(id=cid, text=f"Claim {cid}.", evidence_ids=list(evidence_ids), sub_question_id="q1")


EVIDENCE = {"e1": _ev("e1", "Official site", date(2024, 5, 1)), "e2": _ev("e2", "")}
CLAIMS = {"a": _claim("a", "e2"), "b": _claim("b", "e1", "e2"), "c": _claim("c", "e2")}


def _report(markdown):
    return Report(title="Eiffel Tower", markdown=markdown, claim_ids=[])


# --- render_markdown ---

def test_citations_become_numbered_sources_in_first_use_order():
    out = render_markdown(_report("X [claim:a]. Y [claim:b]."), CLAIMS, EVIDENCE)
    assert out.startswith("# Eiffel Tower\n\nX [1]. Y [2][1].\n")
    assert "1. [https://example.com/e2](https://example.com/e2)\n" in out  # blank title falls back to URL
    assert "2. [Official site](https://example.com/e1) (2024-05-01)\n" in out


def test_adjacent_claims_from_the_same_page_cite_it_once():
    out = render_markdown(_report("X [claim:a][claim:c]. Y [claim:a] [claim:c]."), CLAIMS, EVIDENCE)
    assert "X [1]. Y [1]." in out


def test_unknown_claims_are_dropped_and_no_sources_section_without_citations():
    out = render_markdown(_report("Nothing cited [claim:zzz]."), CLAIMS, EVIDENCE)
    assert "Nothing cited." in out
    assert "## Sources" not in out


def test_unverified_claims_get_their_own_section():
    out = render_markdown(_report("X [claim:a]."), CLAIMS, EVIDENCE, unverified_claim_ids=["c", "gone"])
    assert out.endswith("## Could not verify\n\n- Claim c.\n")


def test_rating_is_shown_under_the_title():
    report = Report(title="Eiffel Tower", markdown="X [claim:a].", claim_ids=[], rating="NOT_ENOUGH_EVIDENCE")
    out = render_markdown(report, CLAIMS, EVIDENCE)
    assert out.startswith("# Eiffel Tower\n\n**Verdict: Not enough evidence**\n\nX [1].")


def test_no_rating_line_in_topic_mode():
    assert "Verdict" not in render_markdown(_report("X [claim:a]."), CLAIMS, EVIDENCE)


# --- run / main on the stub graph (no network) ---

def test_run_returns_full_state_with_claims_and_evidence():
    state, _ = run("Eiffel", RunContext(), run_id="t1", nodes={})
    assert state["report"].claim_ids
    assert set(state["report"].claim_ids) <= set(state["claims"])
    assert state["evidence"]


def test_run_logs_each_node():
    seen = []
    run("Eiffel", RunContext(), nodes={}, log=seen.append)
    assert seen[0] == "  done: plan" and seen[-1] == "  done: finalize"
    assert seen.count("  done: research") == 2  # stub plan has two sub-questions


def test_run_sums_usage_per_node():
    # every stub LLM node reports Usage(input_tokens=1)
    _, by_node = run("Eiffel", RunContext(), nodes={})
    assert {n: u.input_tokens for n, u in by_node.items()} == {
        "plan": 1, "research": 2, "critique": 1, "write": 1, "audit": 1}


def test_format_usage_lists_nodes_then_total():
    text = format_usage({
        "plan": Usage(input_tokens=1_000, output_tokens=100, cost_usd=0.003),
        "research": Usage(input_tokens=90_000, output_tokens=4_000, cost_usd=0.2, cache_read_tokens=60_000),
    })
    plan, research, total = text.splitlines()
    assert plan.split()[0] == "plan" and "1,000 in" in plan
    assert "60,000 cached" in research
    assert total.split()[0] == "total" and "91,000 in" in total and "$0.2030" in total


@pytest.fixture
def stub_pipeline(monkeypatch, tmp_path):
    """Run main() on the stub nodes with fake API keys, writing runs/ under tmp_path."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(app, "REAL_NODES", {})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("TAVILY_API_KEY", "x")


def test_main_prints_report_and_cost(stub_pipeline, capsys):
    assert main(["Eiffel"]) == 0
    out, err = capsys.readouterr()
    assert out.startswith("# Fact check: Eiffel\n\nStub claim for q1")  # stub writer adds no citations
    assert "Usage by node:" in err and "total" in err


def test_main_writes_out_file(stub_pipeline, tmp_path, capsys):
    path = tmp_path / "runs" / "report.md"
    assert main(["Eiffel", "--out", str(path)]) == 0
    assert path.read_text().startswith("# Fact check: Eiffel")
    assert capsys.readouterr().out == ""


def test_main_fails_fast_without_api_keys(monkeypatch, capsys):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert main(["Eiffel"]) == 2
    assert "TAVILY_API_KEY" in capsys.readouterr().err


def test_claim_flag_runs_in_claim_mode(stub_pipeline, monkeypatch, capsys):
    seen = {}
    real_run = app.run
    def spy(*args, **kwargs):
        seen["mode"] = kwargs["mode"]
        return real_run(*args, **kwargs)
    monkeypatch.setattr(app, "run", spy)
    assert main(["The Eiffel Tower opened in 1899", "--claim"]) == 0
    assert seen["mode"] == "claim"
    assert parse_args(["x"]).claim is False


def test_args_map_onto_run_context():
    args = parse_args(["topic", "--writer-model", "claude-opus-5-5", "--max-sub-questions", "2"])
    assert (args.writer_model, args.max_sub_questions) == ("claude-opus-5-5", 2)
    assert args.planner_model == RunContext().planner_model
    with pytest.raises(SystemExit):
        parse_args(["topic", "--writer-model", "gpt-4"])
    assert parse_args(["topic"]).max_rounds == RunContext().max_rounds


@pytest.mark.parametrize("argv", [[], ["topic", "--resume", "abc"]])
def test_topic_or_resume_is_required_but_not_both(argv):
    with pytest.raises(SystemExit):
        parse_args(argv)


# --- checkpoints, resume and trace ---

def test_main_traces_every_node_to_jsonl(stub_pipeline, tmp_path, capsys):
    assert main(["Eiffel", "--run-id", "t1"]) == 0
    records = read_trace(tmp_path / "runs" / "t1.jsonl")
    assert [r["node"] for r in records][0] == "plan" and records[-1]["node"] == "finalize"
    research = [r for r in records if r["node"] == "research"]
    assert len(research) == 2
    # pages are logged by URL only
    assert all(isinstance(url, str) for r in research for url in r["evidence"].values())


def test_trace_shows_revision_rounds(tmp_path):
    def critique(state):
        out = builder.critique(state)
        out["verdicts"] = {cid: v.model_copy(update={"label": "UNSUPPORTED"}) for cid, v in out["verdicts"].items()}
        return out

    with JsonlTrace(tmp_path / "t.jsonl") as trace:
        run("Eiffel", RunContext(max_rounds=2), nodes={"critique": critique}, trace=trace)
    checks = [r for r in read_trace(tmp_path / "t.jsonl") if r["node"] == "ground_check"]
    assert [r.get("round") for r in checks] == [1, 2, None]
    assert [len(r["revision_requests"]) for r in checks] == [2, 2, 0]


def test_killed_run_resumes_from_its_checkpoint(stub_pipeline, monkeypatch, tmp_path, capsys):
    calls, kill, q1_done = [], {"on": True}, threading.Event()

    def research(task):
        # branches run on parallel threads: kill q2 only once q1 has finished
        calls.append(task["sub_question"].id)
        if task["sub_question"].id == "q2" and kill["on"]:
            q1_done.wait(timeout=5)
            raise KeyboardInterrupt
        out = builder.research(task)
        if task["sub_question"].id == "q1":
            q1_done.set()
        return out

    monkeypatch.setattr(app, "REAL_NODES", {"research": research})
    assert main(["Eiffel", "--run-id", "t1"]) == 130
    assert "python app.py --resume t1" in capsys.readouterr().err

    kill["on"] = False
    assert main(["--resume", "t1"]) == 0
    out, _ = capsys.readouterr()
    assert out.startswith("# Fact check: Eiffel\n")
    assert sorted(calls) == ["q1", "q2", "q2"]
    nodes = [r["node"] for r in read_trace(tmp_path / "runs" / "t1.jsonl")]
    assert nodes.count("plan") == 1 and nodes[-1] == "finalize"


def test_resume_of_unknown_run_fails_cleanly(stub_pipeline, capsys):
    assert main(["--resume", "nope"]) == 2
    assert "No checkpoint for run 'nope'" in capsys.readouterr().err


# --- astream_run (the API's event stream) ---

def _collect(*args, **kwargs) -> list[dict]:
    async def go():
        return [e async for e in astream_run(*args, **kwargs)]
    return asyncio.run(go())


def _always_unsupported(state):
    out = builder.critique(state)
    out["verdicts"] = {cid: v.model_copy(update={"label": "UNSUPPORTED"}) for cid, v in out["verdicts"].items()}
    return out


def test_stream_has_progress_node_and_done_events():
    events = _collect("Eiffel", RunContext(), run_id="s1", nodes={})
    nodes = [e["node"] for e in events if e["type"] == "node"]
    assert nodes[0] == "plan" and nodes[-1] == "finalize" and nodes.count("research") == 2
    progress = [e for e in events if e["type"] == "progress"]
    research = [e for e in progress if e["node"] == "research"]
    assert sorted(e["sub_question_id"] for e in research) == ["q1", "q2"]  # stub research emits one each
    assert [e["kind"] for e in progress if e["node"] == "ground_check"] == ["pass"]
    assert all(e["message"] for e in progress)
    done = events[-1]
    assert done["type"] == "done" and done["run_id"] == "s1"
    assert done["state"]["report"].claim_ids


def test_stream_ends_with_the_same_state_and_usage_as_run():
    done = _collect("Eiffel", RunContext(), run_id="s1", nodes={})[-1]
    state, by_node = run("Eiffel", RunContext(), run_id="s1", nodes={})
    assert done["usage"] == by_node
    assert done["state"]["report"] == state["report"]


def test_stream_shows_each_revision_round():
    events = _collect("Eiffel", RunContext(max_rounds=2), nodes={"critique": _always_unsupported})
    checks = [e for e in events if e["type"] == "progress" and e["node"] == "ground_check"]
    assert [e["kind"] for e in checks] == ["revise", "revise", "pass"]
    assert checks[0]["round"] == 1 and checks[0]["sub_question_ids"] == ["q1", "q2"]
    assert checks[0]["message"] == "round 1: 2 claims failed, re-researching q1, q2"


def test_stream_persists_to_sqlite_and_can_resume_only_known_runs(tmp_path):
    async def go():
        async with async_sqlite_checkpointer(tmp_path / "cp.sqlite") as cp:
            events = [e async for e in astream_run("Eiffel", RunContext(), run_id="s1", nodes={}, checkpointer=cp)]
            # a finished run resumes to the same end state without running anything again
            resumed = [e async for e in astream_run(None, RunContext(), run_id="s1", nodes={}, checkpointer=cp)]
            with pytest.raises(UnknownRun):
                [e async for e in astream_run(None, RunContext(), run_id="nope", nodes={}, checkpointer=cp)]
        return events, resumed
    events, resumed = asyncio.run(go())
    assert [e["type"] for e in resumed] == ["done"]
    assert resumed[0]["state"]["report"] == events[-1]["state"]["report"]


# --- human review ---

def _always_partial(state):
    out = builder.critique(state)
    out["verdicts"] = {cid: v.model_copy(update={"label": "PARTIAL"}) for cid, v in out["verdicts"].items()}
    return out


def test_runs_without_a_reviewer_never_pause():
    state, _ = run("Eiffel", RunContext(max_rounds=0), nodes={"critique": _always_partial})
    assert state["report"].claim_ids == [] and len(state["unverified_claim_ids"]) == 2


def test_cli_points_a_paused_run_to_the_web_ui(stub_pipeline, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(app, "REAL_NODES", {"critique": _always_partial})
    with sqlite_checkpointer(tmp_path / "runs" / "checkpoints.sqlite") as cp, pytest.raises(ReviewPending):
        run("Eiffel", RunContext(review=True, max_rounds=0), run_id="p1", checkpointer=cp)
    assert main(["--resume", "p1"]) == 2
    out, err = capsys.readouterr()
    assert out == "" and "Run p1 is waiting for human review" in err
