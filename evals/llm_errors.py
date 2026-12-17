"""Hallucination gold set: LLM answers with every sentence fact-checked against the world.

    python -m evals.llm_errors ask                   # closed-book answers to every question in questions.txt not asked yet
    python -m evals.llm_errors ask --model claude-sonnet-5-5   # or with another model
    python -m evals.llm_errors import evals/datasets/chatbot_answers.jsonl   # add answers from another system
    python -m evals.llm_errors suggest               # a stronger model with web search proposes labels + sources
    python -m evals.llm_errors label                 # label every sentence of unlabelled answers; resumable
    python -m evals.llm_errors stats                 # label counts and error rate per source

Used in Week 8: verify-article mode runs over every answer, and its flags are scored against
these labels (recall over ERROR sentences, precision over CORRECT + ERROR sentences).

Closed-book answers (no search) are the main source because that's where models make factual
errors naturally; the model is never told to make mistakes. Imported answers from the
search-enabled chatbot are mostly correct, so they measure false flags on realistic text.
Labelling rules are in GUIDE.md beside the data.

`suggest` only writes a `suggested` record next to each sentence; the label fields are written by
`label` alone, so every gold label is a human decision. A model's labels as gold would share the
pipeline's blind spots and inflate its Week 8 recall: errors both miss would never be in the set.
`stats` reports how often the human overrode the suggestions.
"""
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from evals.chatbot import cited_sentences
from evals.citations import ask as prompt, read_rows, write_rows
from llm import WEB_SEARCH, chat_model, load_prompt, usage_from

DIR = Path(__file__).parent / "datasets" / "llm_errors"
OUT = DIR / "llm_errors_gold.jsonl"
QUESTIONS = DIR / "questions.txt"
GUIDE = DIR / "GUIDE.md"
MODEL = "claude-haiku-4-5-20251001"
# Not the model that wrote the answers, so the suggester doesn't share their mistakes.
SUGGEST_MODEL = "claude-opus-5-5"
SUGGEST_PROMPT = "llm_errors_suggest_v1"
MAX_SEARCHES = 10  # per answer of 5-8 sentences
JSON_BLOCK = re.compile(r"```json\s*(.*?)```", re.S)
# Short, fact-dense prose: every sentence has to be checked by hand, so length is labelling time.
INSTRUCTION = ("Answer in one paragraph of 5 to 8 sentences of plain prose, no headings or lists. "
               "Be specific: include names, dates and numbers.")
LABELS = {"c": "CORRECT", "e": "ERROR", "u": "UNVERIFIABLE", "x": "NO_CLAIM"}
ERROR_TYPES = {"n": "number", "d": "date", "e": "entity", "f": "fabricated", "o": "outdated",
               "v": "overclaim", "x": "other"}


def questions(path: Path = QUESTIONS) -> list[str]:
    return [q.strip() for q in path.read_text().splitlines() if q.strip() and not q.lstrip().startswith("#")]


def split(answer: str) -> list[dict]:
    """Unlabelled sentence records; headings skipped, list markers stripped (as for chatbot answers)."""
    _, sentences = cited_sentences([{"type": "text", "text": answer}])
    return [blank(s["text"]) for s in sentences]


def blank(text: str) -> dict:
    return {"text": text, "label": None, "error_type": None, "correction": "", "url": "", "certainty": None,
            "note": ""}


def next_id(rows: list[dict]) -> str:
    return f"err-{len(rows) + 1:03d}"


# --- ask ---

def ask(qs: list[str], out: Path, model_id: str = MODEL, model=None) -> None:
    """Ask each question once, closed-book, and append the answer; questions already asked of model_id are skipped."""
    rows = read_rows(out) if out.exists() else []
    done = {(r["question"], r["model"]) for r in rows}
    model = model or chat_model(model_id, max_tokens=2_000)
    for question in qs:
        if (question, model_id) in done:
            continue
        msg = model.invoke(f"{question}\n\n{INSTRUCTION}")
        stop = msg.response_metadata.get("stop_reason")
        if stop != "end_turn":  # a cut-off or refused answer isn't a fair sample
            print(f"skip ({stop}): {question}")
            continue
        answer = str(msg.text)
        rows.append({"id": next_id(rows), "source": "closed_book", "question": question, "model": model_id,
                     "asked_at": datetime.now(timezone.utc).isoformat(), "answer": answer,
                     "sentences": split(answer), "cost_usd": round(usage_from(msg).cost_usd, 5)})
        write_rows(out, rows)  # save after every answer
        print(f"{rows[-1]['id']}  {len(rows[-1]['sentences'])} sentences  {question}")


# --- import ---

def import_answers(answers: Path, out: Path, source: str) -> None:
    """Append answers saved by another system (chatbot / single agent); ones already imported are skipped."""
    rows = read_rows(out) if out.exists() else []
    seen = {r.get("origin_id") for r in rows}
    added = 0
    for a in read_rows(answers):
        if a["id"] in seen:
            continue
        rows.append({"id": next_id(rows), "source": source, "origin_id": a["id"],
                     "question": a.get("question") or a["topic"], "model": a.get("model", ""),
                     "asked_at": a["asked_at"], "answer": a["answer"],
                     "sentences": [blank(s["text"]) for s in a["sentences"]]})
        added += 1
    write_rows(out, rows)
    print(f"imported {added} answers from {answers} as source={source!r}; {len(rows)} answers in {out}")


# --- suggest ---

def suggest_prompt(row: dict) -> str:
    """The suggest prompt with GUIDE.md's labelling rules (not its process notes) and one numbered answer."""
    rules = "## Per sentence" + GUIDE.read_text().split("## Per sentence", 1)[1].split("## Process", 1)[0].rstrip()
    numbered = "\n".join(f"{i}. {s['text']}" for i, s in enumerate(row["sentences"], 1))
    return (load_prompt(SUGGEST_PROMPT).replace("{guide}", rules)
            + f"\n\nAnswer date: {row['asked_at'][:10]}\nQuestion: {row['question']}\n\n"
            f"Full answer, for context:\n{row['answer']}\n\nSentences to label:\n{numbered}")


def parse_suggestions(text: str, n: int) -> list[dict]:
    """One suggestion per sentence from the reply's last ```json block; raises ValueError if it doesn't fit."""
    blocks = JSON_BLOCK.findall(text)
    if not blocks:
        raise ValueError("no ```json block in the reply")
    items = json.loads(blocks[-1])
    if [it.get("n") for it in items] != list(range(1, n + 1)):
        raise ValueError(f"expected sentences 1..{n}, got {[it.get('n') for it in items]}")
    out = []
    for it in items:
        lab = it.get("label")
        if lab not in LABELS.values():
            raise ValueError(f"sentence {it['n']}: unknown label {lab!r}")
        etype = it.get("error_type") if lab == "ERROR" else None
        if lab == "ERROR" and etype not in ERROR_TYPES.values():
            etype = "other"
        out.append({"label": lab, "error_type": etype, "facts": list(it.get("facts") or []),
                    "correction": it.get("correction") or "", "url": it.get("url") or "",
                    "quote": it.get("quote") or "", "unsure": bool(it.get("unsure"))})
    return out


def suggest(out: Path, model_id: str = SUGGEST_MODEL, limit: int | None = None, model=None) -> None:
    """Propose a label and source for every sentence of answers with unlabelled sentences; resumable.

    Writes only `sentence["suggested"]` and `row["suggested_by"]`, never the label fields.
    """
    rows = read_rows(out)
    todo = [r for r in rows if "suggested_by" not in r and any(s["label"] is None for s in r["sentences"])]
    todo = todo[:limit] if limit else todo
    model = model or chat_model(model_id).bind_tools([{**WEB_SEARCH, "max_uses": MAX_SEARCHES}])
    total = 0.0
    for row in todo:
        if row["model"] == model_id:
            print(f"note: {row['id']} was written by {model_id} too; its suggestions may share the answer's errors")
        msg = model.invoke(suggest_prompt(row))
        stop = msg.response_metadata.get("stop_reason")
        if stop != "end_turn":  # pause_turn / max_tokens: the research didn't finish
            print(f"skip ({stop}): {row['id']}")
            continue
        try:
            suggestions = parse_suggestions(str(msg.text), len(row["sentences"]))
        except (ValueError, json.JSONDecodeError) as e:
            print(f"skip ({e}): {row['id']}")
            continue
        blocks = msg.content if isinstance(msg.content, list) else []
        searches = sum(b.get("type") == "server_tool_use" and b.get("name") == "web_search" for b in blocks)
        for s, g in zip(row["sentences"], suggestions):
            s["suggested"] = g
        cost = round(usage_from(msg).cost_usd + searches * 0.01, 4)
        row["suggested_by"] = {"model": msg.response_metadata.get("model_name", model_id), "prompt": SUGGEST_PROMPT,
                               "searches": searches, "cost_usd": cost}
        total += cost
        write_rows(out, rows)  # save after every answer
        errors = sum(g["label"] == "ERROR" for g in suggestions)
        print(f"{row['id']}  {len(suggestions)} sentences, {errors} suggested ERROR, {searches} searches, ${cost:.3f}")
    print(f"done: {len(todo)} answers, ${total:.2f}")


# --- label ---

def show(row: dict, current: int, done: int, total: int) -> None:
    print("\033[2J\033[H", end="")  # clear the screen
    print(f"[answer {done + 1}/{total}] {row['id']}  ({row['source']}, {row['model']}, asked {row['asked_at'][:10]})")
    print(f"\033[1mQ\033[0m  {row['question']}\n")
    for i, s in enumerate(row["sentences"]):
        tag = f"{s['label'][:4]:<4}" if s["label"] else "    "
        text = f"\033[1;33m{s['text']}\033[0m" if i == current else s["text"]
        print(f" {tag} {i + 1:>2}. {text}")
    print()
    g = row["sentences"][current].get("suggested")
    if g:  # dimmed, and only a hint: the label is still typed by hand
        kind = f" / {g['error_type']}" if g["error_type"] else ""
        print(f"\033[2msuggested, unverified: {g['label']}{kind}{' (unsure)' if g['unsure'] else ''}")
        for f in g["facts"]:
            print(f"   - {f}")
        if g["correction"]:
            print(f"   correction: {g['correction']}")
        if g["url"]:
            print(f"   {g['url']}")
        if g["quote"]:
            print(f'   "{g["quote"]}"')
        print("\033[0m")


def label(out: Path) -> None:
    rows = read_rows(out)
    todo = [r for r in rows if any(s["label"] is None for s in r["sentences"])]
    total, done = len(rows), len(rows) - len(todo)
    for row in todo:
        skipped = False
        for i, s in enumerate(row["sentences"]):
            if s["label"] is not None:
                continue
            show(row, i, done, total)
            key = prompt("[c]orrect [e]rror [u]nverifiable no clai[x]m · [n]ext answer · [q]uit > ",
                         set(LABELS) | {"n", "q"})
            if key == "q":
                print(f"{labelled_answers(rows)}/{total} answers fully labelled in {out}")
                return
            if key == "n":
                skipped = True
                break
            s["label"] = LABELS[key]
            g = s.get("suggested") or {}
            if s["label"] == "ERROR":
                s["error_type"] = ERROR_TYPES[prompt(
                    "type [n]umber [d]ate [e]ntity [f]abricated [o]utdated o[v]erclaim other[x] > ", set(ERROR_TYPES))]
                hint = " (Enter: suggested)" if g.get("correction") else ""
                s["correction"] = prompt(f"correct fact{hint} > ", default=g.get("correction", ""))
            if s["label"] in ("CORRECT", "ERROR"):
                hint = " (Enter: suggested, once you've opened it)" if g.get("url") else ""
                s["url"] = prompt(f"source URL that settles it{hint} > ", default=g.get("url", ""))
            s["certainty"] = {"s": "sure", "u": "unsure"}[prompt("certainty [s]ure [u]nsure (default sure) > ",
                                                                 {"s", "u"}, default="s")]
            s["note"] = prompt("note (optional) > ")
            write_rows(out, rows)  # save after every sentence, so quitting or a crash loses nothing
        if not skipped:
            done += 1
    print(f"{labelled_answers(rows)}/{total} answers fully labelled in {out}")


def labelled_answers(rows: list[dict]) -> int:
    return sum(all(s["label"] for s in r["sentences"]) for r in rows)


# --- stats ---

def stats(out: Path) -> None:
    rows = read_rows(out)
    full = [r for r in rows if all(s["label"] for s in r["sentences"])]
    print(f"{len(full)}/{len(rows)} answers fully labelled "
          f"({sum(s['label'] is not None for r in rows for s in r['sentences'])} sentences labelled)\n")
    for source in sorted({r["source"] for r in rows}):
        sents = [s for r in full if r["source"] == source for s in r["sentences"]]
        counts = Counter(s["label"] for s in sents)
        checkable = counts["CORRECT"] + counts["ERROR"]
        rate = f"{counts['ERROR'] / checkable:.2f}" if checkable else "–"
        with_error = sum(any(s["label"] == "ERROR" for s in r["sentences"]) for r in full if r["source"] == source)
        print(f"{source:<12} answers {sum(r['source'] == source for r in full):>3}  "
              + "  ".join(f"{lab} {counts[lab]}" for lab in LABELS.values())
              + f"  error rate {rate}  answers with an error {with_error}")
    types = Counter(s["error_type"] for r in full for s in r["sentences"] if s["label"] == "ERROR")
    if types:
        print("\nerror types: " + "  ".join(f"{t} {n}" for t, n in types.most_common()))
    print(f"unsure: {sum(s['certainty'] == 'unsure' for r in full for s in r['sentences'])}")
    pairs = [(s["label"], s["suggested"]["label"]) for r in rows for s in r["sentences"]
             if s["label"] and s.get("suggested")]
    if pairs:
        agreed = sum(h == m for h, m in pairs)
        errors = sum(h == "ERROR" for h, _ in pairs)
        missed = sum(h == "ERROR" and m != "ERROR" for h, m in pairs)
        print(f"suggestions: you kept {agreed}/{len(pairs)} ({agreed / len(pairs):.2f}); "
              f"they missed {missed}/{errors} of your ERRORs")


# --- cli ---

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", type=Path, default=OUT)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="closed-book answers to questions not asked yet")
    a.add_argument("questions", nargs="*", help=f"default: every question in {QUESTIONS.name}")
    a.add_argument("--model", default=MODEL)
    i = sub.add_parser("import", help="add answers saved by another system")
    i.add_argument("answers", type=Path)
    i.add_argument("--source", default="chatbot")
    g = sub.add_parser("suggest", help="a model with web search proposes labels and sources")
    g.add_argument("--model", default=SUGGEST_MODEL)
    g.add_argument("--limit", type=int, help="only this many answers (try a few before running them all)")
    sub.add_parser("label", help="label sentences interactively")
    sub.add_parser("stats", help="label counts and error rates")
    args = p.parse_args(argv)

    if args.cmd == "ask":
        ask(args.questions or questions(), args.data, args.model)
    elif args.cmd == "import":
        import_answers(args.answers, args.data, args.source)
    elif args.cmd == "suggest":
        suggest(args.data, args.model, args.limit)
    elif args.cmd == "label":
        label(args.data)
    else:
        stats(args.data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
