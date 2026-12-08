import pytest

from evals.metrics import (accuracy, confusion_matrix, macro_f1, partial_as_supported,
                           per_class)

LABELS = ["SUPPORTED", "UNSUPPORTED", "CONTRADICTED"]
GOLD = ["SUPPORTED", "SUPPORTED", "UNSUPPORTED", "CONTRADICTED", "CONTRADICTED"]
PRED = ["SUPPORTED", "PARTIAL", "SUPPORTED", "CONTRADICTED", "UNSUPPORTED"]


def test_confusion_matrix_keeps_labels_with_no_gold():
    cm = confusion_matrix(GOLD, PRED)
    assert cm["SUPPORTED"] == {"SUPPORTED": 1, "PARTIAL": 1}
    assert cm["UNSUPPORTED"] == {"SUPPORTED": 1}
    assert cm["CONTRADICTED"] == {"CONTRADICTED": 1, "UNSUPPORTED": 1}


def test_per_class_scores():
    s = per_class(GOLD, PRED, LABELS)
    # SUPPORTED: predicted twice, right once; gold twice, found once
    assert s["SUPPORTED"] == {"precision": 0.5, "recall": 0.5, "f1": 0.5, "support": 2}
    # UNSUPPORTED: one prediction, wrong; the one gold was missed
    assert s["UNSUPPORTED"]["f1"] == 0.0
    assert s["CONTRADICTED"] == {"precision": 1.0, "recall": 0.5, "f1": pytest.approx(2 / 3),
                                 "support": 2}
    assert macro_f1(s) == pytest.approx((0.5 + 0 + 2 / 3) / 3)


def test_label_never_predicted_scores_zero_not_error():
    s = per_class(["SUPPORTED"], ["CONTRADICTED"], LABELS)
    assert s["SUPPORTED"]["precision"] == 0.0 and s["UNSUPPORTED"]["support"] == 0


def test_partial_counts_as_supported_only_when_lenient():
    assert accuracy(GOLD, PRED) == 0.4
    assert accuracy(GOLD, partial_as_supported(PRED)) == 0.6


def test_length_mismatch_is_rejected():
    with pytest.raises(ValueError):
        per_class(["SUPPORTED"], [], LABELS)
    with pytest.raises(ValueError):
        confusion_matrix(["SUPPORTED"], [])
