from langchain_core.messages import AIMessage

from evals import llm_errors
from evals.citations import read_rows, write_rows


class FakeModel:
    def __init__(self, stop="end_turn"):
        self.stop, self.prompts = stop, []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return AIMessage(content="Paris is the capital of France. It has 2.1 million people.",
                         response_metadata={"stop_reason": self.stop, "model_name": "claude-haiku-4-5-20251001"})


def test_questions_skip_comments_and_blank_lines(tmp_path):
    path = tmp_path / "q.txt"
    path.write_text("# header\n\nWhat is A?\n  # indented comment\nWhat is B?\n")
    assert llm_errors.questions(path) == ["What is A?", "What is B?"]


def test_split_skips_headings_and_list_markers():
    sents = llm_errors.split("# Title\n\nOne fact. Two facts.\n- A bullet.")
    assert [s["text"] for s in sents] == ["One fact.", "Two facts.", "A bullet."]
    assert sents[0]["label"] is None and sents[0]["error_type"] is None


def test_ask_saves_split_answers_and_skips_questions_already_asked(tmp_path):
    out, model = tmp_path / "gold.jsonl", FakeModel()
    llm_errors.ask(["Q1?", "Q2?"], out, model=model)
    llm_errors.ask(["Q1?", "Q3?"], out, model=model)
    rows = read_rows(out)
    assert [(r["id"], r["question"]) for r in rows] == [("err-001", "Q1?"), ("err-002", "Q2?"), ("err-003", "Q3?")]
    assert rows[0]["source"] == "closed_book" and len(rows[0]["sentences"]) == 2
    assert all(llm_errors.INSTRUCTION in p for p in model.prompts) and len(model.prompts) == 3


def test_ask_drops_cut_off_answers(tmp_path):
    out = tmp_path / "gold.jsonl"
    llm_errors.ask(["Q1?"], out, model=FakeModel(stop="max_tokens"))
    assert not out.exists() or read_rows(out) == []


def test_import_keeps_origin_and_skips_repeats(tmp_path):
    answers, out = tmp_path / "bot.jsonl", tmp_path / "gold.jsonl"
    write_rows(answers, [{"id": "bot-001", "topic": "reef", "question": "Write about reef.", "model": "m",
                          "asked_at": "2026-12-11T00:00:00", "answer": "A. B.",
                          "sentences": [{"text": "A.", "urls": ["u"]}, {"text": "B.", "urls": []}]}])
    llm_errors.import_answers(answers, out, "chatbot")
    llm_errors.import_answers(answers, out, "chatbot")
    rows = read_rows(out)
    assert len(rows) == 1 and rows[0]["origin_id"] == "bot-001" and rows[0]["source"] == "chatbot"
    assert [s["text"] for s in rows[0]["sentences"]] == ["A.", "B."]


def test_label_saves_each_sentence_and_resumes(tmp_path, monkeypatch):
    out = tmp_path / "gold.jsonl"
    llm_errors.ask(["Q1?"], out, model=FakeModel())
    # sentence 1: error/number with correction, URL, sure, no note; then quit on sentence 2
    answers = iter(["e", "n", "2.2 million, not 2.1", "https://x.org", "", "", "q"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    llm_errors.label(out)
    first, second = read_rows(out)[0]["sentences"]
    assert first == {"text": "Paris is the capital of France.", "label": "ERROR", "error_type": "number",
                      "correction": "2.2 million, not 2.1", "url": "https://x.org", "certainty": "sure",
                      "note": ""}
    assert second["label"] is None

    answers = iter(["x", "u", ""])  # resumes on sentence 2: no claim, unsure
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    llm_errors.label(out)
    second = read_rows(out)[0]["sentences"][1]
    assert second["label"] == "NO_CLAIM" and second["url"] == "" and second["certainty"] == "unsure"


REPLY = """I searched both facts.

```json
[{"n": 1, "facts": ["Paris is France's capital"], "label": "CORRECT", "error_type": null,
  "url": "https://a.org", "quote": "Paris is the capital.", "unsure": false},
 {"n": 2, "facts": ["population 2.1 million"], "label": "ERROR", "error_type": "number",
  "correction": "2.0 million", "url": "https://b.org", "quote": "2.0 million", "unsure": true}]
```"""


class FakeSuggester:
    def __init__(self, reply=REPLY, stop="end_turn"):
        self.reply, self.stop, self.prompts = reply, stop, []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return AIMessage(content=[{"type": "server_tool_use", "name": "web_search", "id": "s1", "input": {}},
                                  {"type": "text", "text": self.reply}],
                         response_metadata={"stop_reason": self.stop, "model_name": "claude-opus-5-5"})


def test_suggest_writes_suggestions_only_and_skips_done_answers(tmp_path):
    out = tmp_path / "gold.jsonl"
    llm_errors.ask(["Q1?"], out, model=FakeModel())
    model = FakeSuggester()
    llm_errors.suggest(out, model=model)
    llm_errors.suggest(out, model=model)  # already suggested: no second call
    row = read_rows(out)[0]
    first, second = row["sentences"]
    assert len(model.prompts) == 1 and "2. It has 2.1 million people." in model.prompts[0]
    assert "## Per sentence" in model.prompts[0] and "## Process" not in model.prompts[0]
    assert first["label"] is None and second["label"] is None  # gold untouched
    assert first["suggested"]["label"] == "CORRECT" and first["suggested"]["error_type"] is None
    assert second["suggested"] == {"label": "ERROR", "error_type": "number", "facts": ["population 2.1 million"],
                                   "correction": "2.0 million", "url": "https://b.org", "quote": "2.0 million",
                                   "unsure": True}
    assert row["suggested_by"]["searches"] == 1 and row["suggested_by"]["prompt"] == llm_errors.SUGGEST_PROMPT


def test_suggest_skips_replies_that_dont_fit(tmp_path):
    out = tmp_path / "gold.jsonl"
    llm_errors.ask(["Q1?"], out, model=FakeModel())
    one_item = REPLY.split(",\n {")[0] + "]\n```"
    for model in (FakeSuggester(reply="no json"), FakeSuggester(reply=one_item), FakeSuggester(stop="pause_turn")):
        llm_errors.suggest(out, model=model)
    row = read_rows(out)[0]
    assert "suggested_by" not in row and all("suggested" not in s for s in row["sentences"])


def test_label_offers_suggested_url_but_label_is_typed(tmp_path, monkeypatch):
    out = tmp_path / "gold.jsonl"
    llm_errors.ask(["Q1?"], out, model=FakeModel())
    llm_errors.suggest(out, model=FakeSuggester())
    # sentence 1: correct, Enter keeps the suggested URL, sure, no note; sentence 2: overrides to no claim
    answers = iter(["c", "", "", "", "x", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    llm_errors.label(out)
    first, second = read_rows(out)[0]["sentences"]
    assert first["label"] == "CORRECT" and first["url"] == "https://a.org"
    assert second["label"] == "NO_CLAIM" and second["suggested"]["label"] == "ERROR"
