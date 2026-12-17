"""Hallucination gold set: LLM answers with every sentence fact-checked against the world.

    python -m evals.llm_errors ask                   # closed-book answers to every question in questions.txt not asked yet
    python -m evals.llm_errors ask --model claude-sonnet-5-5   # or with another model
    python -m evals.llm_errors import evals/datasets/chatbot_answers.jsonl   # add answers from another system
    python -m evals.llm_errors label                 # label every sentence of unlabelled answers; resumable
    python -m evals.llm_errors stats                 # label counts and error rate per source

Used in Week 8: verify-article mode runs over every answer, and its flags are scored against
these labels (recall over ERROR sentences, precision over CORRECT + ERROR sentences).

Closed-book answers (no search) are the main source because that's where models make factual
errors naturally; the model is never told to make mistakes. Imported answers from the
search-enabled chatbot are mostly correct, so they measure false flags on realistic text.
Labelling rules are in GUIDE.md beside the data.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from evals.chatbot import cited_sentences
from evals.citations import ask as prompt, read_rows, write_rows
from llm import chat_model, usage_from

DIR = Path(__file__).parent / "datasets" / "llm_errors"
OUT = DIR / "llm_errors_gold.jsonl"
QUESTIONS = DIR / "questions.txt"
MODEL = "claude-haiku-4-5-20251001"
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
            if s["label"] == "ERROR":
                s["error_type"] = ERROR_TYPES[prompt(
                    "type [n]umber [d]ate [e]ntity [f]abricated [o]utdated o[v]erclaim other[x] > ", set(ERROR_TYPES))]
                s["correction"] = prompt("correct fact > ")
            if s["label"] in ("CORRECT", "ERROR"):
                s["url"] = prompt("source URL that settles it > ")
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
    sub.add_parser("label", help="label sentences interactively")
    sub.add_parser("stats", help="label counts and error rates")
    args = p.parse_args(argv)

    if args.cmd == "ask":
        ask(args.questions or questions(), args.data, args.model)
    elif args.cmd == "import":
        import_answers(args.answers, args.data, args.source)
    elif args.cmd == "label":
        label(args.data)
    else:
        stats(args.data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
