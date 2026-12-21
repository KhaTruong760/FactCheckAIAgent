import re

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from agents import audit
from agents.audit import SentenceJudgement, SentenceJudgements
from evals import audit_replay


class FlagEverything:
    """Stands in for ChatAnthropic: labels every sentence UNSUPPORTED, so no quote is needed."""
    def with_structured_output(self, schema, **kwargs):
        def run(messages):
            indexes = map(int, re.findall(r'<sentence index="(\d+)"', messages[1][1]))
            verdicts = [SentenceJudgement(index=i, passage_id=None, quote="", reason="r", label="UNSUPPORTED")
                        for i in indexes]
            raw = AIMessage(content="", usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
                            response_metadata={"model_name": "claude-sonnet-5-5", "stop_reason": "end_turn"})
            return {"raw": raw, "parsed": SentenceJudgements(verdicts=verdicts), "parsing_error": None}
        return RunnableLambda(run)


def test_repeated_full_page_config_runs_offline_and_checks_d8(monkeypatch, tmp_path):
    monkeypatch.setattr(audit, "chat_model", lambda model_id, **kwargs: FlagEverything())
    out = tmp_path / "replay.md"
    audit_replay.main(["--configs", "full-page", "full-page", "--limit", "30", "--model", "claude-sonnet-5-5",
                       "--out", str(out)])

    report = out.read_text()
    assert "full cited pages (D8 judge) #2" in report
    assert "## Good enough to judge the Week 5 ablations?" in report
    assert "| no |" in report  # flagging everything fails the bar
    # identical input in both runs, so every row counts toward the noise floor
    assert "Passages identical in both configs: 30 sentences" in report


def test_config_names_number_repeats():
    assert audit_replay.config_names(["bm25", "full-page", "full-page", "full-page"]) == [
        "bm25 top 3 (in-graph audit)", "full cited pages (D8 judge)",
        "full cited pages (D8 judge) #2", "full cited pages (D8 judge) #3"]
