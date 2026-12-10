import json

import pytest

from agents.critique import NO_VERDICT, CriticRefused
from evals import run_eval
from evals.run_eval import ERROR, predict, render, score
from evals.scifact import load_examples
from schemas import Usage, Verdict

RECORDS = [
    {"id": "scifact-1", "claim": "claim one", "label": "SUPPORTED",
     "docs": [{"id": "doc-1", "title": "T1", "text": "Text one."}]},
    {"id": "scifact-2", "claim": "claim two", "label": "CONTRADICTED",
     "docs": [{"id": "doc-2", "title": "T2", "text": "Text two."}]},
    {"id": "scifact-3", "claim": "claim three", "label": "UNSUPPORTED",
     "docs": [{"id": "doc-3", "title": "T3", "text": "Text three."}]},
]


@pytest.fixture
def data(tmp_path):
    path = tmp_path / "claims.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in RECORDS))
    return path


def fake_judge(labels: dict[str, str]):
    """Answers each claim with the given label; a missing claim id raises CriticRefused."""
    def judge(ex):
        if ex.claim.id not in labels:
            raise CriticRefused(f"Model declined to judge claims ['{ex.claim.id}']")
        verdict = Verdict(claim_id=ex.claim.id, label=labels[ex.claim.id], confidence=0.8,
                          quote="q", evidence_id=ex.claim.evidence_ids[0], reason="because")
        return verdict, Usage(input_tokens=100, output_tokens=10, cost_usd=0.01)
    return judge


def row(gold, label):
    return {"id": "x", "claim": "c", "gold": gold, "label": label, "confidence": 0.5,
            "reason": "r", "quote": "", "evidence_id": None, "seconds": 1.0}


def test_predict_keeps_order_and_sums_usage(data):
    examples = load_examples(data)
    judge = fake_judge({"scifact-1": "SUPPORTED", "scifact-2": "PARTIAL", "scifact-3": "UNSUPPORTED"})
    rows, usage = predict(examples, judge, concurrency=3)
    assert [r["id"] for r in rows] == ["scifact-1", "scifact-2", "scifact-3"]
    assert [r["label"] for r in rows] == ["SUPPORTED", "PARTIAL", "UNSUPPORTED"]
    assert rows[0]["evidence_id"] == "doc-1" and rows[0]["gold"] == "SUPPORTED"
    assert usage.input_tokens == 300 and usage.cost_usd == pytest.approx(0.03)


def test_refusal_becomes_an_error_row(data):
    rows, usage = predict(load_examples(data), fake_judge({"scifact-1": "SUPPORTED"}), concurrency=2)
    assert [r["label"] for r in rows] == ["SUPPORTED", ERROR, ERROR]
    assert "declined" in rows[1]["reason"]
    assert usage.input_tokens == 100  # failed claims add no usage


def test_skipped_claim_becomes_an_error_row(data):
    def skips(ex):
        verdict = Verdict(claim_id=ex.claim.id, label="UNSUPPORTED", confidence=0.0, quote="",
                          evidence_id=None, reason=f"{NO_VERDICT} Verdicts returned for: []")
        return verdict, Usage(input_tokens=100)
    rows, usage = predict(load_examples(data, limit=1), skips, concurrency=1)
    assert rows[0]["label"] == ERROR and "returned for: []" in rows[0]["reason"]
    assert usage.input_tokens == 100  # the call was made and paid for


def test_other_exceptions_stop_the_run(data):
    def broken(ex):
        raise RuntimeError("no API key")
    with pytest.raises(RuntimeError, match="no API key"):
        predict(load_examples(data), broken, concurrency=1)


def test_partial_is_wrong_when_strict_and_supported_when_lenient():
    rows = [row("SUPPORTED", "PARTIAL"), row("UNSUPPORTED", "UNSUPPORTED"), row("CONTRADICTED", "CONTRADICTED")]
    s = score(rows)
    assert s["strict"]["accuracy"] == pytest.approx(2 / 3)
    assert s["lenient"]["accuracy"] == 1.0
    assert s["lenient"]["macro_f1"] == 1.0
    assert s["per_class"]["SUPPORTED"]["recall"] == 0.0
    assert s["confusion"]["SUPPORTED"] == {"PARTIAL": 1}


def test_errors_are_always_wrong():
    s = score([row("SUPPORTED", ERROR), row("UNSUPPORTED", "UNSUPPORTED")])
    assert s["strict"]["accuracy"] == s["lenient"]["accuracy"] == 0.5


def test_render_shows_headline_matrix_and_misses():
    rows = [row("SUPPORTED", "PARTIAL"), row("UNSUPPORTED", ERROR), row("CONTRADICTED", "CONTRADICTED")]
    report = render(rows, score(rows), Usage(cost_usd=1.234), "Critic `m`.", wall_seconds=12)
    assert "| strict: PARTIAL is wrong (headline, D4) |" in report
    assert "| gold \\ predicted | SUPPORTED | PARTIAL | UNSUPPORTED | CONTRADICTED | ERROR |" in report
    assert "| SUPPORTED | 0 | 1 | 0 | 0 | 0 |" in report
    assert "## Wrong predictions (1)" in report and "gold SUPPORTED -> PARTIAL" in report
    assert "## Errors (1)" in report
    assert "$1.23" in report


def test_render_hides_error_column_when_there_are_none():
    rows = [row("SUPPORTED", "SUPPORTED")]
    report = render(rows, score(rows), Usage(), "", wall_seconds=1)
    assert "| CONTRADICTED |\n" in report and "ERROR" not in report


def test_main_writes_report_and_predictions(data, tmp_path, monkeypatch):
    seen = {}

    def fake_critic_judge(model_id, max_tool_calls, rerank):
        seen.update(model=model_id, max_tool_calls=max_tool_calls, rerank=rerank)
        return fake_judge({"scifact-1": "SUPPORTED", "scifact-2": "CONTRADICTED"})

    monkeypatch.setattr(run_eval, "critic_judge", fake_critic_judge)
    out = tmp_path / "results" / "critic.md"
    assert run_eval.main(["--data", str(data), "--limit", "2", "--no-rerank", "--out", str(out)]) == 0

    assert seen["rerank"] is False
    assert "2 SciFact dev claims" in out.read_text()
    assert "rerank off" in out.read_text()
    preds = [json.loads(line) for line in out.with_suffix(".jsonl").read_text().splitlines()]
    assert [p["label"] for p in preds] == ["SUPPORTED", "CONTRADICTED"]
