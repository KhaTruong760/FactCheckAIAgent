import json

from evals import calibration
from evals.calibration import with_current_gold


def test_relabelled_citations_replace_the_gold_stored_with_the_predictions(tmp_path):
    path = tmp_path / "citations.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in [
        {"id": "cit-1", "label": "SUPPORTED"}, {"id": "cit-2", "label": None}]))
    rows = [{"id": i, "gold": "UNSUPPORTED"} for i in ("cit-1", "cit-2", "scifact-1")]
    assert [r["gold"] for r in with_current_gold(rows, path)] == ["SUPPORTED", "UNSUPPORTED", "UNSUPPORTED"]


def test_logistic_fit_survives_a_set_where_almost_every_claim_is_supported():
    # one training fold of the 2026-12-31 citations as (label, gold, confidence, count): plain
    # Newton steps diverged on it until the matrix was singular
    counts = [
        ("CONTRADICTED", "SUPPORTED", 0.95, 1),
        ("CONTRADICTED", "UNSUPPORTED", 0.95, 1),
        ("PARTIAL", "PARTIAL", 0.92, 1),
        ("PARTIAL", "SUPPORTED", 0.75, 2),
        ("PARTIAL", "SUPPORTED", 0.85, 1),
        ("SUPPORTED", "PARTIAL", 0.95, 3),
        ("SUPPORTED", "PARTIAL", 0.99, 1),
        ("SUPPORTED", "SUPPORTED", 0.9, 1),
        ("SUPPORTED", "SUPPORTED", 0.95, 40),
        ("SUPPORTED", "SUPPORTED", 0.98, 58),
        ("SUPPORTED", "SUPPORTED", 0.99, 11),
    ]
    data = [{"label": lab, "gold": gold, "confidence": c} for lab, gold, c, n in counts for _ in range(n)]
    model = calibration.fit_logistic(data)
    probs = [model(r) for r in data]
    assert all(0 < p < 1 for p in probs)
    # the unpenalized intercept makes a converged fit match the overall share of supported claims
    assert abs(sum(probs) - sum(r["gold"] == "SUPPORTED" for r in data)) < 1e-4
