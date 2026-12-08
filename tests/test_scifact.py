import json

import pytest

from evals.scifact import balanced_sample, load_examples, scifact_label, to_record

CORPUS = {
    1: {"doc_id": 1, "title": "Doc one", "abstract": ["First sentence.", "Second sentence."]},
    2: {"doc_id": 2, "title": "Doc two", "abstract": ["Only sentence."]},
}


def raw(cid, evidence, cited=(1,)):
    return {"id": cid, "claim": f"claim {cid}", "evidence": evidence, "cited_doc_ids": list(cited)}


def test_label_mapping():
    assert scifact_label(raw(1, {"1": [{"sentences": [0], "label": "SUPPORT"}]})) == "SUPPORT"
    assert scifact_label(raw(2, {"1": [{"sentences": [0], "label": "CONTRADICT"}]})) == "CONTRADICT"
    assert scifact_label(raw(3, {})) == "NOINFO"


def test_mixed_labels_are_rejected():
    mixed = raw(4, {"1": [{"sentences": [0], "label": "SUPPORT"}],
                    "2": [{"sentences": [0], "label": "CONTRADICT"}]}, cited=(1, 2))
    with pytest.raises(ValueError, match="mixed labels"):
        scifact_label(mixed)


def test_record_keeps_every_cited_abstract():
    r = to_record(raw(5, {}, cited=(1, 2)), CORPUS)
    assert r["label"] == "UNSUPPORTED"
    assert [d["id"] for d in r["docs"]] == ["doc-1", "doc-2"]
    assert r["docs"][0]["text"] == "First sentence. Second sentence."


def test_balanced_sample_is_even_and_seeded():
    records = [{"id": f"scifact-{i}", "label": label}
               for i, label in enumerate(["SUPPORTED"] * 5 + ["CONTRADICTED"] * 4 + ["UNSUPPORTED"] * 6)]
    a, b = balanced_sample(records, 9, seed=0), balanced_sample(records, 9, seed=0)
    assert a == b
    assert sorted(r["label"] for r in a) == ["CONTRADICTED"] * 3 + ["SUPPORTED"] * 3 + ["UNSUPPORTED"] * 3


def test_balanced_sample_fails_when_a_label_is_short():
    records = [{"id": "scifact-1", "label": "SUPPORTED"}, {"id": "scifact-2", "label": "CONTRADICTED"}]
    with pytest.raises(ValueError, match="Not enough"):
        balanced_sample(records, 4, seed=0)


def test_load_examples_builds_critic_inputs(tmp_path):
    path = tmp_path / "claims.jsonl"
    path.write_text(json.dumps(to_record(raw(7, {"1": [{"sentences": [1], "label": "SUPPORT"}]}), CORPUS)) + "\n")
    [ex] = load_examples(path)
    assert ex.gold == "SUPPORTED"
    assert ex.claim.evidence_ids == ["doc-1"]
    assert ex.claim.sub_question_id == ex.claim.id  # judged on its own
    assert ex.evidence["doc-1"].text.startswith("Doc one\n\n")
