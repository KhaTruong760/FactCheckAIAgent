"""Chatbot citation check: does a search-enabled chatbot's citation state what its sentence says?

    python -m evals.chatbot ask                  # ask the chatbot every topic in the pipeline's gold set not asked yet
    python -m evals.chatbot ask "topic" ...      # or these topics
    python -m evals.chatbot sample               # cited sentences + fetched pages -> evals/datasets/citations/chatbot.jsonl
    python -m evals.citations --data evals/datasets/citations/chatbot.jsonl label   # same labelling, same GUIDE.md
    python -m evals.citations --data evals/datasets/citations/chatbot.jsonl stats   # comparable citation precision

The chatbot is Claude with Anthropic's server-side web search, asked the same topics as our
pipeline's runs. Its citations are attached to spans of its answer, so a sentence cites every
URL whose span overlaps it.

Rows are all in the `random` stratum, so `stats` computes precision exactly as for the pipeline.
A sentence is dropped if any page it cites can't be fetched now: the chatbot saw that page and we
can't, so labelling it UNSUPPORTED would count our fetch failure against it. The drop count is printed.
"""
import argparse
import hashlib
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path

from evals.citations import OUT as PIPELINE_ROWS, read_rows, write_rows
from llm import WEB_SEARCH, chat_model, usage_from
from retrieval.chunking import sentence_spans
from tools.fetch_page_tool import FetchError, fetch_page_content

ANSWERS = Path(__file__).parent / "datasets" / "chatbot_answers.jsonl"
OUT = PIPELINE_ROWS.parent / "chatbot.jsonl"
MODEL = "claude-sonnet-5-5"
MAX_SEARCHES = 5
# Fixed, so every topic gets the same question; it asks for what our pipeline produces.
QUESTION = "Write a short factual report on {topic}, citing your sources for each claim."
LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


# --- ask ---

def cited_sentences(blocks: list[dict]) -> tuple[str, list[dict]]:
    """(answer text, its sentences with the citations whose spans overlap them). Headings skipped."""
    answer, spans = "", []
    for b in blocks:
        if b.get("type") != "text":
            continue
        start = len(answer)
        answer += b["text"]
        spans.extend((start, len(answer), c) for c in b.get("citations") or [])

    sentences, offset = [], 0
    for line in answer.splitlines(keepends=True):
        body = line.rstrip("\n")
        if body.strip() and not body.lstrip().startswith("#"):
            for s, e in sentence_spans(body):
                lo, hi = offset + s, offset + e
                cites = [c for cs, ce, c in spans if cs < hi and ce > lo]
                urls = list(dict.fromkeys(c["url"] for c in cites if c.get("url")))
                text = " ".join(LIST_MARKER.sub("", body[s:e]).split())
                if text:
                    sentences.append({"text": text, "urls": urls,
                                      "citations": [{k: c.get(k) for k in ("url", "title", "cited_text")}
                                                    for c in cites]})
        offset += len(line)
    return answer, sentences


def ask(topics: list[str], out: Path) -> None:
    """Ask each topic once and append the answer; topics already in out are skipped."""
    existing = read_rows(out) if out.exists() else []
    done = {r["topic"] for r in existing}
    model = chat_model(MODEL).bind_tools([{**WEB_SEARCH, "max_uses": MAX_SEARCHES}])
    rows = list(existing)
    for topic in topics:
        if topic in done:
            print(f"skip (already asked): {topic}")
            continue
        question = QUESTION.format(topic=topic)
        msg = model.invoke(question)
        stop = msg.response_metadata.get("stop_reason")
        if stop != "end_turn":  # pause_turn / max_tokens / refusal: an incomplete answer isn't a fair sample
            print(f"skip ({stop}): {topic}")
            continue
        blocks = msg.content if isinstance(msg.content, list) else [{"type": "text", "text": msg.content}]
        answer, sentences = cited_sentences(blocks)
        searches = sum(b.get("type") == "server_tool_use" and b.get("name") == "web_search" for b in blocks)
        usage = usage_from(msg)
        rows.append({"id": f"bot-{len(rows) + 1:03d}", "topic": topic, "question": question,
                     "model": msg.response_metadata.get("model_name", MODEL),
                     "asked_at": datetime.now(timezone.utc).isoformat(), "answer": answer,
                     "sentences": sentences, "searches": searches,
                     "cost_usd": round(usage.cost_usd + searches * 0.01, 4)})
        write_rows(out, rows)  # save after every answer
        cited = sum(bool(s["urls"]) for s in sentences)
        print(f"{rows[-1]['id']}  {topic}: {cited}/{len(sentences)} sentences cited, "
              f"{searches} searches, ${rows[-1]['cost_usd']:.3f}")


# --- sample ---

def page_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:8]


def sample(answers_path: Path, out: Path, n: int, seed: int, add: bool = False, fetch=fetch_page_content,
           id_prefix: str = "bot-cit") -> None:
    """Sample n cited sentences across answers, fetch their pages, write label-ready rows to out.

    An answer's own saved `pages` (url -> page, as its author read them) are used before fetching.
    """
    existing = read_rows(out) if out.exists() else []
    if existing and not add and any(r.get("label") for r in existing):
        raise SystemExit(f"{out} already has labels; use --add to sample new answers into it.")
    if not add:
        existing = []
    seen = {r["run_id"] for r in existing}
    answers = [a for a in read_rows(answers_path) if a["id"] not in seen]

    pages: dict[str, dict | None] = {}  # url -> page, None if it couldn't be fetched

    def page(url: str, saved: dict) -> dict | None:
        if url in saved:
            return saved[url]
        if url not in pages:
            try:
                p = fetch(url)
                pages[url] = {"id": page_id(url), "title": p["title"], "url": url, "text": p["text"]}
            except FetchError as e:
                print(f"  unfetchable: {e}")
                pages[url] = None
        return pages[url]

    rng = random.Random(seed)
    by_answer = [[{"stratum": "random", "run_id": a["id"], "topic": a["topic"], "text": s["text"], "urls": s["urls"],
                   "saved": a.get("pages") or {}}
                  for s in a["sentences"] if s["urls"]] for a in answers]
    pools = [rng.sample(cands, len(cands)) for cands in by_answer if cands]
    rows, dropped = [], 0
    while len(rows) < n and any(pools):  # round-robin across answers, as spread_sample does, refilling drops
        for pool in pools:
            if not pool or len(rows) >= n:
                continue
            cand = pool.pop()
            saved = cand.pop("saved")
            got = [page(u, saved) for u in cand.pop("urls")]
            if all(got):
                rows.append(cand | {"evidence_ids": [p["id"] for p in got], "pages": got, "pipeline_label": None})
            else:
                dropped += 1
    rng.shuffle(rows)
    for i, r in enumerate(rows, len(existing) + 1):
        r.update(id=f"{id_prefix}-{i:03d}", label=None, evidence_id=None, quote="", certainty=None, note="")
    write_rows(out, existing + rows)
    print(f"{len(answers)} new answers -> {len(rows)} rows of {n} asked ({dropped} dropped: a cited page "
          f"couldn't be fetched) in {out}; {len(existing)} existing rows kept")


# --- cli ---

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--answers", type=Path, default=ANSWERS)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="ask the chatbot and save its answers")
    a.add_argument("topics", nargs="*", help="default: every topic in the pipeline's citation gold set")
    s = sub.add_parser("sample", help="sample cited sentences and fetch their pages for labelling")
    s.add_argument("--data", type=Path, default=OUT)
    s.add_argument("--n", type=int, default=35, help="sentences to sample (the pipeline's random stratum is 35)")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--add", action="store_true", help="append rows from answers not in the file yet; keep labels")
    args = p.parse_args(argv)

    if args.cmd == "ask":
        topics = args.topics or list(dict.fromkeys(r["topic"] for r in read_rows(PIPELINE_ROWS)))
        ask(topics, args.answers)
    else:
        sample(args.answers, args.data, args.n, args.seed, args.add)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
