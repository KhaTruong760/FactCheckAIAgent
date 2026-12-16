import json

from evals.retrieval_eval import is_relevant, reachable
from evals.retrieval_set import build, find_span
from retrieval.index import Chunk, EvidenceIndex

PAGE = "Intro sentence.  Brazil posted\n11,337.5 million US$, 3.1x runner-up Vietnam. Outro."


def _row(rid, label="SUPPORTED", quote="brazil posted 11,337.5 million", evidence_id="p1", url="https://a.com/x"):
    return {"id": rid, "topic": "coffee", "text": f"Sentence {rid}.", "label": label, "quote": quote,
            "evidence_id": evidence_id, "pages": [{"id": evidence_id, "url": url, "title": "t", "text": PAGE}]}


def _chunk(evidence_id, start, end, text=None):
    return Chunk(id=f"{evidence_id}#0", evidence_id=evidence_id, url="u", start=start, end=end,
                 text=text if text is not None else PAGE[start:end], credibility=0.5, shingles=frozenset())


def test_find_span_ignores_case_and_whitespace():
    start, end = find_span("brazil posted 11,337.5 million", PAGE)
    assert PAGE[start:end] == "Brazil posted\n11,337.5 million"
    assert find_span("not on the page", PAGE) is None
    assert find_span("   ", PAGE) is None


def test_build_keeps_usable_rows_and_dedupes_pages_by_url(tmp_path):
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    a.write_text("".join(json.dumps(r) + "\n" for r in [
        _row("ok"), _row("unsupported", label="UNSUPPORTED"), _row("noquote", quote=""),
        _row("offpage", quote="something else"),
    ]))
    # same URL under a different evidence id: one corpus page, query remapped to it
    b.write_text(json.dumps(_row("other", label="PARTIAL", evidence_id="p9")) + "\n")
    corpus, queries, skipped = build({"pipeline": a, "chatbot": b})
    assert [d["id"] for d in corpus] == ["p1"]
    assert [(q["id"], q["source"], q["evidence_id"]) for q in queries] == [("ok", "pipeline", "p1"),
                                                                           ("other", "chatbot", "p1")]
    assert skipped == {"not SUPPORTED/PARTIAL": 1, "no quote": 1, "quote not on page": 1}


def test_is_relevant_by_span_overlap_and_by_quote_on_a_copy():
    start, end = find_span("brazil posted 11,337.5 million", PAGE)
    q = {"answers": ["Brazil posted 11,337.5 million US$, 3.1x runner-up Vietnam"], "evidence_id": "p1",
         "span": [start, end]}
    mid = (start + end) // 2
    assert is_relevant(_chunk("p1", 0, mid + 2), q)          # covers just over half the span
    assert not is_relevant(_chunk("p1", mid + 3, len(PAGE)), q)  # under half
    assert not is_relevant(_chunk("p2", start, end), q)       # right offsets, wrong page, text too short
    assert is_relevant(_chunk("p2", 0, 10, text="Copy: Brazil posted 11,337.5 million US$, 3.1x runner-up "
                                                "Vietnam, it said."), q)


def test_is_relevant_hand_made_set_uses_answer_strings():
    q = {"answers": ["3.1x runner-up"]}
    assert is_relevant(_chunk("p1", 0, len(PAGE)), q)
    assert not is_relevant(_chunk("p1", 0, 10), q)


def test_reachable_drops_queries_with_no_relevant_chunk_in_scope():
    index = EvidenceIndex()
    index._chunks = {"p1#0": _chunk("p1", 0, len(PAGE))}
    hit = {"id": "hit", "topic": "coffee", "answers": ["runner-up Vietnam"]}
    other_topic = {"id": "other", "topic": "tea", "answers": ["runner-up Vietnam"]}
    ok, dropped = reachable(index, [hit, other_topic], {"coffee": ["p1"], "tea": ["p7"]}, "topic")
    assert [q["id"] for q in ok] == ["hit"] and [q["id"] for q in dropped] == ["other"]
    ok, _ = reachable(index, [other_topic], {"tea": ["p7"]}, "all")
    assert [q["id"] for q in ok] == ["other"]
