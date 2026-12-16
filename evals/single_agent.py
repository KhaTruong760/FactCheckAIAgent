"""Single-agent baseline: one create_agent with every research tool, no planner, Critic or audit.

    python -m evals.single_agent ask             # run every topic in the pipeline's gold set not run yet
    python -m evals.single_agent ask "topic" ... # or these topics
    python -m evals.single_agent sample          # cited sentences + their pages -> evals/datasets/citations/single_agent.jsonl
    python -m evals.citations --data evals/datasets/citations/single_agent.jsonl label   # same labelling, same GUIDE.md
    python -m evals.citations report             # pipeline vs single agent vs chatbot

The agent gets the same tools (web_search, fetch_page, retrieve), model and total tool budget as
the pipeline's research stage (max_sub_questions x max_research_tool_calls), and writes the report
itself, citing pages inline as [source:URL]. So the comparison isolates what the graph adds:
planning, per-claim checking, the Critic's revision loop and the sentence audit.

Pages the agent fetched are saved with its answer and labelled as it saw them, as for the pipeline.
A cited URL it never fetched (copied from a search result) is kept: a reader sees that citation too.
Its page is fetched at sampling time, and the sentence is dropped if that fails, as for the chatbot.
"""
import argparse
import re
from datetime import datetime, timezone
from pathlib import Path

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain.agents.structured_output import ProviderStrategy
from langchain_anthropic.middleware import AnthropicPromptCachingMiddleware
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field

from agents.researcher import recording_fetch_page
from evals.chatbot import LIST_MARKER, page_id, sample
from evals.citations import OUT as PIPELINE_ROWS, read_rows, write_rows
from graph.context import RunContext
from llm import AnswerWhenBudgetSpent, chat_model, load_prompt, usage_from
from retrieval.chunking import sentence_spans
from retrieval.index import EvidenceIndex
from tools.retrieve_tool import make_retrieve_tool
from tools.tavily_tool import web_search

ANSWERS = Path(__file__).parent / "datasets" / "single_agent_answers.jsonl"
OUT = PIPELINE_ROWS.parent / "single_agent.jsonl"
SOURCE = re.compile(r"\s*\[source:([^\]\s]+)\]")
_LEADING_SOURCES = re.compile(r"^(?:\[source:[^\]\s]+\]\s*)+")


class BaselineReport(BaseModel):
    title: str = Field(description="Short, specific report title")
    markdown: str = Field(description="Report body in Markdown, citing pages inline as [source:URL]")


class BaselineFailed(RuntimeError):
    pass


# --- ask ---

def run_agent(topic: str, ctx: RunContext) -> dict:
    """One agent run on a topic: its report, cited sentences, the pages it fetched and its usage."""
    budget = ctx.max_sub_questions * ctx.max_research_tool_calls
    pages: dict[str, dict] = {}
    index = EvidenceIndex()
    agent = create_agent(
        model=chat_model(ctx.researcher_model, effort="medium"),
        tools=[web_search, recording_fetch_page(pages, index), make_retrieve_tool(index, rerank=ctx.rerank)],
        system_prompt=load_prompt("single_agent_v1").format(max_tool_calls=budget),
        response_format=ProviderStrategy(BaselineReport),
        # same budget guards as the researcher
        middleware=[
            AnswerWhenBudgetSpent(budget),
            ToolCallLimitMiddleware(run_limit=budget),
            ModelCallLimitMiddleware(run_limit=budget + 2),
            AnthropicPromptCachingMiddleware(unsupported_model_behavior="ignore"),
        ],
    )
    out = agent.invoke({"messages": [("user", f"<topic>{topic}</topic>")]}, {"recursion_limit": 4 * budget + 10})
    report: BaselineReport | None = out.get("structured_response")
    if report is None:
        raise BaselineFailed(f"Agent returned no report for {topic!r}")
    sentences = cited_sentences(report.markdown)
    cited = {u for s in sentences for u in s["urls"]}
    tool_calls = sum(len(m.tool_calls) for m in out["messages"] if isinstance(m, AIMessage))
    return {"title": report.title, "answer": report.markdown, "sentences": sentences,
            "pages": {u: {"id": page_id(u), "title": pages[u]["title"], "url": u, "text": pages[u]["text"]}
                      for u in cited if u in pages},
            "unfetched_citations": sorted(u for u in cited if u not in pages),
            "tool_calls": tool_calls, "usage": usage_from(out["messages"])}


def cited_sentences(markdown: str) -> list[dict]:
    """Report sentences with the URLs they cite, citations stripped. Headings skipped."""
    sentences: list[dict] = []
    for line in markdown.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        line = LIST_MARKER.sub("", line)
        for start, end in sentence_spans(line):
            text = line[start:end]
            lead = _LEADING_SOURCES.match(text)
            if lead and sentences:
                # "... in 1889. [source:x] Next one": the citation belongs to the sentence before
                sentences[-1]["urls"] += [u for u in SOURCE.findall(lead.group(0)) if u not in sentences[-1]["urls"]]
                text = text[lead.end():]
            body = " ".join(SOURCE.sub("", text).split())
            if body:
                sentences.append({"text": body, "urls": list(dict.fromkeys(SOURCE.findall(text)))})
    return sentences


def ask(topics: list[str], out: Path, ctx: RunContext) -> None:
    """Run each topic once and append the answer; topics already in out are skipped."""
    rows = read_rows(out) if out.exists() else []
    done = {r["topic"] for r in rows}
    for topic in topics:
        if topic in done:
            print(f"skip (already run): {topic}")
            continue
        try:
            got = run_agent(topic, ctx)
        except BaselineFailed as e:
            print(f"skip: {e}")
            continue
        usage = got.pop("usage")
        # Tavily is billed per search, not here; this is model cost only, like the pipeline's usage
        rows.append({"id": f"sa-{len(rows) + 1:03d}", "topic": topic, "model": ctx.researcher_model,
                     "asked_at": datetime.now(timezone.utc).isoformat(), **got,
                     "input_tokens": usage.input_tokens, "cache_read_tokens": usage.cache_read_tokens,
                     "output_tokens": usage.output_tokens, "cost_usd": round(usage.cost_usd, 4)})
        write_rows(out, rows)  # save after every answer
        r = rows[-1]
        cited = sum(bool(s["urls"]) for s in r["sentences"])
        print(f"{r['id']}  {topic}: {cited}/{len(r['sentences'])} sentences cited, {r['tool_calls']} tool calls, "
              f"{len(r['unfetched_citations'])} unfetched URLs cited, ${r['cost_usd']:.3f}")


# --- cli ---

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--answers", type=Path, default=ANSWERS)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="run the single agent and save its answers")
    a.add_argument("topics", nargs="*", help="default: every topic in the pipeline's citation gold set")
    s = sub.add_parser("sample", help="sample cited sentences with their pages for labelling")
    s.add_argument("--data", type=Path, default=OUT)
    s.add_argument("--n", type=int, default=35, help="sentences to sample")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--add", action="store_true", help="append rows from answers not in the file yet; keep labels")
    args = p.parse_args(argv)

    if args.cmd == "ask":
        topics = args.topics or list(dict.fromkeys(r["topic"] for r in read_rows(PIPELINE_ROWS)))
        ask(topics, args.answers, RunContext())
    else:
        sample(args.answers, args.data, args.n, args.seed, args.add, id_prefix="sa-cit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
