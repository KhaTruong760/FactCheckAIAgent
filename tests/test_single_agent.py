import json

from langchain_core.messages import AIMessage

from evals import chatbot, citations, single_agent
from evals.chatbot import page_id
from evals.citations import read_rows, write_rows
from evals.single_agent import cited_sentences, run_agent
from graph.context import RunContext
from tests.test_researcher import FakeToolModel, _ai, _fetch_call

A, B = "https://a.org/reef", "https://b.org"


def test_sentences_get_their_source_urls_and_lose_the_citations():
    md = ("Summary [source:https://a.org/reef]. Uncited line.\n\n## Heat\n"
          f"- Heat drives it [source:{B}][source:{A}].\nCited after the stop. [source:{B}] Next one.")
    assert cited_sentences(md) == [
        {"text": "Summary.", "urls": [A]},
        {"text": "Uncited line.", "urls": []},
        {"text": "Heat drives it.", "urls": [B, A]},  # list marker stripped, heading skipped
        {"text": "Cited after the stop.", "urls": [B]},  # leading citation moved back
        {"text": "Next one.", "urls": []},
    ]


def test_run_keeps_fetched_pages_and_lists_cited_urls_it_never_fetched(monkeypatch):
    page = {"url": A, "title": "Reef", "text": "Bleaching hit 91% of reefs.", "published_at": None}
    monkeypatch.setattr("agents.researcher.fetch_page_content", lambda url: page)
    report = {"title": "Reef", "markdown": f"Bleaching hit 91% of reefs [source:{A}][source:{B}]."}
    model = FakeToolModel([_ai(tool_calls=[_fetch_call(A)]), _ai(json.dumps(report))])
    monkeypatch.setattr(single_agent, "chat_model", lambda *a, **k: model)

    got = run_agent("reef", RunContext())
    assert got["sentences"] == [{"text": "Bleaching hit 91% of reefs.", "urls": [A, B]}]
    assert got["pages"] == {A: {"id": page_id(A), "title": "Reef", "url": A, "text": page["text"]}}
    assert got["unfetched_citations"] == [B]
    assert got["tool_calls"] == 1 and got["usage"].input_tokens == 200


def test_sample_uses_saved_pages_and_fetches_the_rest(tmp_path):
    answers, out = tmp_path / "answers.jsonl", tmp_path / "rows.jsonl"
    saved = {"id": page_id(A), "title": "Reef", "url": A, "text": "as the agent saw it"}
    write_rows(answers, [{"id": "sa-001", "topic": "reef", "pages": {A: saved},
                          "sentences": [{"text": "One.", "urls": [A]}, {"text": "Two.", "urls": [B]}]}])
    fetched = []

    def fetch(url):
        fetched.append(url)
        return {"url": url, "title": "B", "text": "fetched now"}

    chatbot.sample(answers, out, n=10, seed=0, fetch=fetch, id_prefix="sa-cit")
    rows = {r["text"]: r for r in read_rows(out)}
    assert rows["One."]["pages"] == [saved] and fetched == [B]
    assert sorted(r["id"] for r in rows.values()) == ["sa-cit-001", "sa-cit-002"]


def _rows(prefix, topic, labels):
    return [{"id": f"{prefix}-{i}", "stratum": "random", "topic": topic, "text": "x", "label": lab, "note": ""}
            for i, lab in enumerate(labels)]


def test_report_shows_an_unlabelled_system_without_narrowing_the_shared_topics(tmp_path):
    paths = {name: tmp_path / f"{name}.jsonl" for name in ("pipeline", "single agent", "chatbot")}
    write_rows(paths["pipeline"], _rows("p", "reef", ["SUPPORTED", "PARTIAL"]) + _rows("q", "nile", ["SUPPORTED"]))
    write_rows(paths["single agent"], _rows("s", "reef", [None, None]))
    write_rows(paths["chatbot"], _rows("c", "reef", ["SUPPORTED", "UNSUPPORTED"]))
    out = tmp_path / "report.md"
    citations.report(paths, out)
    text = out.read_text()
    assert "## Same topics only (1 topics every labelled system covers)" in text
    assert "| single agent | 0 | – | – |" in text
    assert "| pipeline | 3 | 0.67" in text  # all rows: 2 of 3 strictly SUPPORTED
