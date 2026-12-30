import random
from datetime import datetime, timezone

import pytest

from evals import citations
from evals.citations import excerpts, label, pairs_from_run, quote_on_page, read_rows, spread_sample, write_rows
from schemas import Claim, Evidence, Report, SentenceVerdict, Verdict


def _evidence(eid, text=None):
    return Evidence(id=eid, url=f"https://example.com/{eid}", title=eid, published_at=None,
                    retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    text=text or f"Page {eid} text.", domain_score=0.5)


def _claim(cid, evidence_ids=("e1",), text=None):
    return Claim(id=cid, text=text or f"Claim {cid}.", evidence_ids=list(evidence_ids), sub_question_id="q1")


def _verdict(cid, label="SUPPORTED"):
    return Verdict(claim_id=cid, label=label, confidence=0.9, quote="q", evidence_id="e1", reason="r")


def _history():
    """Newest first: claim 'old' was flagged and dropped by a revision round before the final state."""
    earlier = {"topic": "t", "evidence": {"e1": _evidence("e1"), "e2": _evidence("e2")},
               "claims": {"a": _claim("a"), "old": _claim("old", ["e2"])},
               "verdicts": {"a": _verdict("a"), "old": _verdict("old", "PARTIAL")}, "report": None}
    final = {"topic": "t", "evidence": earlier["evidence"],
             "claims": {"a": _claim("a"), "b": _claim("b", ["e1", "e2"])},
             "verdicts": {"a": _verdict("a"), "b": _verdict("b", "CONTRADICTED")},
             "report": Report(title="T", markdown="# T\n\nFirst fact. [claim:a] Second fact [claim:b] [claim:a].\n"
                                                  "No citation here.", claim_ids=["a", "b"]),
             "sentence_verdicts": [SentenceVerdict(sentence_index=0, text="", label="SUPPORTED",
                                                   evidence_id="e1", quote="")]}
    return [final, earlier]


def test_cited_sentences_become_random_rows():
    sentences, _ = pairs_from_run("r1", _history())
    assert [r["text"] for r in sentences] == ["First fact.", "Second fact."]
    assert sentences[1]["evidence_ids"] == ["e1", "e2"]  # both claims' pages, once each
    assert sentences[0]["pages"][0]["text"] == "Page e1 text."  # page text stored, not just the url
    assert sentences[0]["pipeline_label"] == "SUPPORTED" and sentences[1]["pipeline_label"] is None


def test_flagged_claims_include_ones_dropped_earlier_in_the_run():
    _, flagged = pairs_from_run("r1", _history())
    assert {(r["text"], r["pipeline_label"]) for r in flagged} == {("Claim b.", "CONTRADICTED"),
                                                                   ("Claim old.", "PARTIAL")}


def test_spread_sample_takes_from_every_run_first():
    runs = [[{"run": 1, "i": i} for i in range(10)], [{"run": 2, "i": 0}], [{"run": 3, "i": 0}]]
    picked = spread_sample(runs, 3, random.Random(0))
    assert sorted(r["run"] for r in picked) == [1, 2, 3]
    assert len(spread_sample(runs, 50, random.Random(0))) == 12  # asks for more than exist: takes all


def test_excerpts_pick_matching_sentences_in_page_order():
    page = "Paris is in France. The tower opened in 1889. Cheese is popular. The tower is 330 metres tall."
    out = excerpts(page, "The Eiffel tower opened in 1889", k=2)
    assert len(out) == 2 and "1889" in out[0] and "330" in out[1]


def test_quote_match_ignores_whitespace():
    assert quote_on_page("opened  in\n1889", "The tower opened in 1889.")
    assert not quote_on_page("opened in 1890", "The tower opened in 1889.")


def _row(i, pages=("e1",)):
    return {"id": f"cit-{i:03d}", "stratum": "random", "run_id": "r", "topic": "t", "text": "Claim.",
            "evidence_ids": list(pages), "pages": [{"id": p, "title": p, "url": "u", "text": "Page text."}
                                                   for p in pages],
            "pipeline_label": "SUPPORTED", "label": None, "evidence_id": None, "quote": "", "certainty": None,
            "note": ""}


def test_label_saves_each_row_and_resumes(tmp_path, monkeypatch, capsys):
    path = tmp_path / "c.jsonl"
    write_rows(path, [_row(1), _row(2)])
    answers = iter(["p", "Page text.", "u", "close call", "q"])  # label row 1, then quit on row 2
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    label(path)
    rows = read_rows(path)
    assert rows[0] | {"pages": None} == _row(1) | {"pages": None, "label": "PARTIAL", "evidence_id": "e1",
                                                   "quote": "Page text.", "certainty": "unsure",
                                                   "note": "close call"}
    assert rows[1]["label"] is None
    assert "SUPPORTED" not in capsys.readouterr().out  # the pipeline's label is never shown


def test_unsupported_needs_no_quote(tmp_path, monkeypatch):
    path = tmp_path / "c.jsonl"
    write_rows(path, [_row(1, pages=("e1", "e2"))])
    answers = iter(["u", "", ""])  # label, certainty default, no note
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    label(path)
    assert read_rows(path)[0] | {"pages": None} == _row(1, ("e1", "e2")) | {
        "pages": None, "label": "UNSUPPORTED", "certainty": "sure"}


def test_sampling_again_refuses_to_overwrite_labels(tmp_path):
    path = tmp_path / "c.jsonl"
    write_rows(path, [_row(1) | {"label": "SUPPORTED"}])
    with pytest.raises(SystemExit, match="already has labels"):
        citations.sample(tmp_path, path, 1, 1, 0)


def test_add_appends_rows_from_new_runs_and_keeps_labels(tmp_path, monkeypatch):
    path = tmp_path / "c.jsonl"
    write_rows(path, [_row(1) | {"run_id": "old", "label": "SUPPORTED"}])
    histories = {"old": _history(), "new": _history()}
    monkeypatch.setattr(citations, "load_histories", lambda _: histories)
    citations.sample(tmp_path, path, 2, 1, 0, add=True)
    rows = read_rows(path)
    assert rows[0]["label"] == "SUPPORTED" and rows[0]["id"] == "cit-001"
    assert [r["id"] for r in rows[1:]] == ["cit-002", "cit-003", "cit-004"]
    assert {r["run_id"] for r in rows[1:]} == {"new"}  # the already-sampled run is not sampled again


def test_ids_relabel_only_those_rows_and_keep_the_old_label_until_done(tmp_path, monkeypatch):
    path = tmp_path / "c.jsonl"
    page = {"id": "e1", "title": "t", "url": "u", "text": "Page text.", "published_at": "2026-07-04"}
    write_rows(path, [{"id": i, "topic": "t", "text": "Claim.", "pages": [page], "label": lab, "evidence_id": None,
                       "quote": "", "certainty": None, "note": ""}
                      for i, lab in (("cit-1", "SUPPORTED"), ("cit-2", "UNSUPPORTED"), ("cit-3", None))])

    def answer(*keys):
        it = iter(keys)
        monkeypatch.setattr("builtins.input", lambda _: next(it))

    answer("q")
    label(path, ["cit-2"])
    assert [r["label"] for r in read_rows(path)] == ["SUPPORTED", "UNSUPPORTED", None]
    answer("s", "Page text.", "s", "date seen")
    label(path, ["cit-2"])
    assert [r["label"] for r in read_rows(path)] == ["SUPPORTED", "SUPPORTED", None]
    with pytest.raises(SystemExit, match="cit-9"):
        label(path, ["cit-9"])
