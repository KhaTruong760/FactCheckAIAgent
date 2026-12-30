import json

from evals.calibration import with_current_gold


def test_relabelled_citations_replace_the_gold_stored_with_the_predictions(tmp_path):
    path = tmp_path / "citations.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in [
        {"id": "cit-1", "label": "SUPPORTED"}, {"id": "cit-2", "label": None}]))
    rows = [{"id": i, "gold": "UNSUPPORTED"} for i in ("cit-1", "cit-2", "scifact-1")]
    assert [r["gold"] for r in with_current_gold(rows, path)] == ["SUPPORTED", "UNSUPPORTED", "UNSUPPORTED"]
