import json
import re

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from agents import audit
from agents.audit import SentenceJudgement, SentenceJudgements
from evals import ablations
from graph.builder import write as stub_write
from schemas import Report

DOC = re.compile(r'<untrusted_document id="(p\d+)"[^>]*>\n(.*?)\n</untrusted_document>', re.S)
SENTENCE = re.compile(r'<sentence index="(\d+)" passages="([^"]*)">')


def citing_write(state, runtime=None):
    """The stub writer, with each line citing its claim so the judge has something to check."""
    out = stub_write(state, runtime)
    report = out["report"]
    lines = [f"{state['claims'][cid].text} [claim:{cid}]." for cid in report.claim_ids]
    return {**out, "report": Report(title=report.title, markdown="\n".join(lines), claim_ids=report.claim_ids)}


class QuotingJudge:
    """Stands in for ChatAnthropic: SUPPORTED for every sentence, quoting its first page whole."""
    def __init__(self):
        self.calls = 0

    def with_structured_output(self, schema, **kwargs):
        def run(messages):
            self.calls += 1
            text = messages[1][1]
            pages = dict(DOC.findall(text))
            verdicts = [SentenceJudgement(index=int(i), passage_id=ps.split()[0], quote=pages[ps.split()[0]],
                                          reason="r", label="SUPPORTED")
                        for i, ps in SENTENCE.findall(text)]
            raw = AIMessage(content="", usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
                            response_metadata={"model_name": "claude-sonnet-5-5", "stop_reason": "end_turn"})
            return {"raw": raw, "parsed": SentenceJudgements(verdicts=verdicts), "parsing_error": None}
        return RunnableLambda(run)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(ablations, "NODES", {"write": citing_write})
    judge = QuotingJudge()
    monkeypatch.setattr(audit, "chat_model", lambda model_id, **kwargs: judge)
    args = ["--runs", str(tmp_path / "runs.jsonl"), "--judged", str(tmp_path / "judged.jsonl"),
            "--runs-dir", str(tmp_path / "cache")]
    return tmp_path, args, judge


def test_run_judge_report_end_to_end(paths):
    tmp, args, judge = paths
    ablations.main([*args, "run", "--configs", "default", "no-critic", "sequential", "--topics", "Eiffel", "Nile"])
    runs = [json.loads(line) for line in (tmp / "runs.jsonl").read_text().splitlines()]
    assert [(r["config"], r["topic"]) for r in runs] == [  # topics outer, configs inner
        ("default", "Eiffel"), ("no-critic", "Eiffel"), ("sequential", "Eiffel"),
        ("default", "Nile"), ("no-critic", "Nile"), ("sequential", "Nile")]
    assert all(r["rounds"] == 0 and r["seconds"] >= 0 for r in runs)

    ablations.main([*args, "judge"])
    judged = [json.loads(line) for line in (tmp / "judged.jsonl").read_text().splitlines()]
    assert judge.calls == 6 and all(len(j["sentences"]) == 2 for j in judged)

    out = tmp / "report.md"
    ablations.main([*args, "report", "--out", str(out)])
    report = out.read_text()
    assert "| default | 2 | 1.000" in report
    assert "**Critic** (default vs no-critic): +0.0 points" in report
    assert "**Parallel research**" in report


def test_rerunning_skips_finished_runs_and_judgements(paths):
    tmp, args, judge = paths
    for _ in range(2):
        ablations.main([*args, "run", "--configs", "default", "--topics", "Eiffel"])
        ablations.main([*args, "judge"])
    assert len((tmp / "runs.jsonl").read_text().splitlines()) == 1
    assert judge.calls == 1


def test_failed_run_is_recorded_then_retried(paths, monkeypatch):
    tmp, args, _ = paths
    def broken(state):
        raise RuntimeError("planner down")
    monkeypatch.setattr(ablations, "NODES", {"plan": broken})
    ablations.main([*args, "run", "--configs", "default", "--topics", "Eiffel"])
    monkeypatch.setattr(ablations, "NODES", {"write": citing_write})
    ablations.main([*args, "run", "--configs", "default", "--topics", "Eiffel"])

    rows = [json.loads(line) for line in (tmp / "runs.jsonl").read_text().splitlines()]
    assert rows[0]["error"] == "RuntimeError: planner down" and "error" not in rows[1]


def test_every_config_changes_one_thing_and_lifts_the_cost_cap():
    assert ablations.context("default").max_cost_usd == ablations.BASE["max_cost_usd"]
    assert ablations.context("no-critic").critic is False
    assert ablations.context("rounds-3").max_rounds == 3
    assert ablations.context("sonnet-critic").critic_model == "claude-sonnet-5-5"
    assert ablations.CONFIGS["sequential"] == ({}, 1)


def test_gold_topics_are_the_labelled_runs():
    assert "The Nile is the longest river" in ablations.gold_topics()
    assert len(ablations.gold_topics()) == 9
