from evals import chatbot
from evals.chatbot import cited_sentences, page_id
from evals.citations import read_rows, write_rows
from tools.fetch_page_tool import FetchError


def _cite(url, text="quoted"):
    return {"type": "web_search_result_location", "url": url, "title": url, "cited_text": text,
            "encrypted_index": "x"}


BLOCKS = [
    {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "reef"}},
    {"type": "web_search_tool_result", "tool_use_id": "s1", "content": []},
    {"type": "text", "text": "# Reef\n\n"},
    {"type": "text", "text": "Bleaching hit 91% of reefs in 2022.", "citations": [_cite("https://a.org")]},
    {"type": "text", "text": " It recovered later. "},
    {"type": "text", "text": "Heat drives it", "citations": [_cite("https://b.org"), _cite("https://a.org")]},
    {"type": "text", "text": ".\n- Uncited bullet point."},
]


def test_sentences_get_the_urls_of_overlapping_citations():
    answer, sentences = cited_sentences(BLOCKS)
    assert answer.startswith("# Reef\n\nBleaching")
    assert [(s["text"], s["urls"]) for s in sentences] == [
        ("Bleaching hit 91% of reefs in 2022.", ["https://a.org"]),
        ("It recovered later.", []),
        ("Heat drives it.", ["https://b.org", "https://a.org"]),  # citation ends before the full stop
        ("Uncited bullet point.", []),  # list marker stripped, heading skipped
    ]
    assert sentences[0]["citations"] == [{"url": "https://a.org", "title": "https://a.org", "cited_text": "quoted"}]


def _answers(tmp_path):
    path = tmp_path / "answers.jsonl"
    _, sentences = cited_sentences(BLOCKS)
    write_rows(path, [{"id": "bot-001", "topic": "reef", "sentences": sentences},
                      {"id": "bot-002", "topic": "other", "sentences": sentences}])
    return path


def _fetch(url):
    if url == "https://b.org":
        raise FetchError("blocked")
    return {"url": url, "title": "A", "text": f"text of {url}"}


def test_sample_drops_sentences_with_an_unfetchable_page(tmp_path, capsys):
    out = tmp_path / "chatbot.jsonl"
    chatbot.sample(_answers(tmp_path), out, n=10, seed=0, fetch=_fetch)
    rows = read_rows(out)
    assert {r["text"] for r in rows} == {"Bleaching hit 91% of reefs in 2022."}  # "Heat..." cites b.org
    assert {r["run_id"] for r in rows} == {"bot-001", "bot-002"}
    assert rows[0]["pages"] == [{"id": page_id("https://a.org"), "title": "A", "url": "https://a.org",
                                 "text": "text of https://a.org"}]
    assert rows[0]["stratum"] == "random" and rows[0]["label"] is None and rows[0]["pipeline_label"] is None
    assert "2 dropped" in capsys.readouterr().out


def test_sample_add_keeps_labels_and_skips_sampled_answers(tmp_path):
    answers, out = _answers(tmp_path), tmp_path / "chatbot.jsonl"
    write_rows(out, [{"id": "bot-cit-001", "run_id": "bot-001", "label": "SUPPORTED"}])
    chatbot.sample(answers, out, n=10, seed=0, add=True, fetch=_fetch)
    rows = read_rows(out)
    assert rows[0]["label"] == "SUPPORTED"
    assert [r["id"] for r in rows[1:]] == ["bot-cit-002"] and rows[1]["run_id"] == "bot-002"
