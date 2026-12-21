"""audit node: check every sentence of the written report against the source pages.

The critic verified claims, but the writer only sees claim texts and can still
overstate, merge or embellish them. The audit closes that gap: each sentence is
judged against the pages its cited claims rest on, not against the claims.

Sentences are split in code, and for each one `retrieve` (the EvidenceIndex
search behind the agents' tool) pulls the passages from its cited pages that
best match it. Then one structured-output call labels every sentence. No tool
loop: the passages are already chosen per sentence, so a loop would only add calls.

As in the critic, code decides what counts: a verdict is only as good as the
passage it points at, so a label citing a passage the sentence wasn't given, or
a quote that isn't on the page, becomes UNSUPPORTED, and so does any sentence the
model skipped. Sentences with no citation that state no fact (transitions) get
no verdict; an uncited sentence that does state a fact has nothing to check
against and fails.
"""
import re
from typing import Literal
from xml.sax.saxutils import escape, quoteattr, unescape

from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from agents.ground_check import quote_matches
from agents.writer import CITATION, NO_CLAIMS_MARKDOWN
from graph.context import RunContext
from graph.state import FactCheckState
from llm import cached_system, chat_model, load_prompt, usage_from
from retrieval.chunking import sentence_spans
from retrieval.index import EvidenceIndex
from schemas import Claim, Evidence, SentenceVerdict, Usage

PASSAGES_PER_SENTENCE = 3
# Plain BM25, no reranker (DECISIONS.md D7): an audited sentence repeats its source's wording,
# which BM25 matches best of every config measured, and it skips a model call per sentence
SEARCH_MODE = "bm25"
NEEDS_EVIDENCE = {"SUPPORTED", "PARTIAL", "CONTRADICTED"}

_LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_LEADING_CITATIONS = re.compile(r"^(?:\[claim:[^\]\s]+\]\s*)+")


class SentenceJudgement(BaseModel):
    """Evidence fields come before the label so the model finds the quote first, then decides."""
    index: int = Field(description="index attribute of the sentence being judged")
    passage_id: str | None = Field(description="id of the passage the quote is from; null if none is relevant")
    quote: str = Field(description="Exact text copied from that passage, or empty if there is none")
    reason: str = Field(description="One sentence: how the quote relates to the sentence")
    label: Literal["SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED", "NO_FACT"]


class SentenceJudgements(BaseModel):
    verdicts: list[SentenceJudgement] = Field(description="Exactly one verdict per sentence")


class AuditRefused(RuntimeError):
    pass


class Sentence(BaseModel):
    index: int
    text: str                # as written in the report, citations included
    claim_ids: list[str]     # cited claims that still exist
    passage_ids: list[str]   # passages retrieved for it, from its claims' pages


class Passage(BaseModel):
    id: str
    evidence_id: str
    url: str
    text: str


def audit_agent(state: FactCheckState, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context or RunContext()
    report = state["report"]
    if report is None or report.markdown == NO_CLAIMS_MARKDOWN:
        return {"sentence_verdicts": [], "usage": Usage()}  # the writer's fixed text states no facts
    verdicts, usage = audit_report(report.markdown, state["claims"], state["evidence"], ctx.audit_model)
    return {"sentence_verdicts": verdicts, "usage": usage}


def audit_report(markdown: str, claims: dict[str, Claim | None], evidence: dict[str, Evidence],
                 model_id: str) -> tuple[list[SentenceVerdict], Usage]:
    """Label each sentence of a report against its cited pages. Usable without the graph."""
    texts = split_sentences(markdown)
    if not texts:
        return [], Usage()
    sentences, passages = gather_passages(texts, claims, evidence)
    return judge_sentences(sentences, passages, evidence, model_id)


def judge_sentences(sentences: list[Sentence], passages: dict[str, Passage], evidence: dict[str, Evidence],
                    model_id: str) -> tuple[list[SentenceVerdict], Usage]:
    """One model call labelling every sentence against the passages gathered for it."""
    model = chat_model(model_id, effort="medium").with_structured_output(
        SentenceJudgements,
        method="json_schema",  # native structured output, as in the planner
        include_raw=True,      # keep the raw AIMessage so we can read usage and stop_reason
    )
    out = model.invoke([cached_system(load_prompt("audit_v1")), ("user", render_input(sentences, passages))])

    raw = out["raw"]
    if raw.response_metadata.get("stop_reason") == "refusal":
        raise AuditRefused("Model declined to audit the report")
    if out["parsing_error"] or out["parsed"] is None:
        raise ValueError(f"Audit returned unparseable output: {out['parsing_error']}")
    return to_sentence_verdicts(out["parsed"], sentences, passages, evidence), usage_from(raw)


def split_sentences(markdown: str) -> list[str]:
    """Report sentences in order, citations kept. Headings and blank lines are skipped.

    The order is stable, so sentence_index can be used later to find a sentence again.
    """
    sentences: list[str] = []
    for line in markdown.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        line = _LIST_MARKER.sub("", line)
        for start, end in sentence_spans(line):
            text = line[start:end]
            lead = _LEADING_CITATIONS.match(text)
            if lead and sentences:
                # "... in 1889. [claim:x] Next one": the citation belongs to the sentence before
                sentences[-1] += " " + lead.group(0).strip()
                text = text[lead.end():]
            if text:
                sentences.append(text)
    return sentences


def gather_passages(texts: list[str], claims: dict[str, Claim | None], evidence: dict[str, Evidence],
                    k: int = PASSAGES_PER_SENTENCE, *, mode: str = SEARCH_MODE,
                    rerank: bool = False) -> tuple[list[Sentence], dict[str, Passage]]:
    """For each sentence, the top passages from the pages its cited claims rest on.

    Passages are shared: one that matches several sentences is listed once.
    """
    index = EvidenceIndex()
    sentences: list[Sentence] = []
    passages: dict[str, Passage] = {}
    by_chunk: dict[str, str] = {}  # chunk id -> passage id
    for i, text in enumerate(texts):
        claim_ids, page_ids = _cited(text, claims, evidence)
        index.add_all(evidence[eid] for eid in page_ids)
        hits = (index.search(CITATION.sub("", text), k=k, mode=mode, rerank=rerank, evidence_ids=page_ids)
                if page_ids else [])
        passage_ids = []
        for hit in hits:
            pid = by_chunk.setdefault(hit.chunk.id, f"p{len(by_chunk) + 1}")
            passages.setdefault(pid, Passage(id=pid, evidence_id=hit.chunk.evidence_id, url=hit.chunk.url,
                                             text=hit.chunk.text))
            passage_ids.append(pid)
        sentences.append(Sentence(index=i, text=text, claim_ids=claim_ids, passage_ids=passage_ids))
    return sentences, passages


def page_passages(texts: list[str], claims: dict[str, Claim | None],
                  evidence: dict[str, Evidence]) -> tuple[list[Sentence], dict[str, Passage]]:
    """For each sentence, every page its cited claims rest on, whole: one passage per page.

    A drop-in for gather_passages used by the judge outside the graph (DECISIONS.md D8):
    it sees what the human labeller saw, where top-k passages often miss one of the facts
    a sentence packs. Too many tokens for the in-graph audit, which runs on every report.
    """
    sentences: list[Sentence] = []
    passages: dict[str, Passage] = {}
    by_page: dict[str, str] = {}  # evidence id -> passage id
    for i, text in enumerate(texts):
        claim_ids, page_ids = _cited(text, claims, evidence)
        passage_ids = []
        for eid in page_ids:
            pid = by_page.setdefault(eid, f"p{len(by_page) + 1}")
            passages.setdefault(pid, Passage(id=pid, evidence_id=eid, url=evidence[eid].url,
                                             text=evidence[eid].text))
            passage_ids.append(pid)
        sentences.append(Sentence(index=i, text=text, claim_ids=claim_ids, passage_ids=passage_ids))
    return sentences, passages


def _cited(text: str, claims: dict[str, Claim | None], evidence: dict[str, Evidence]) -> tuple[list[str], list[str]]:
    """(claim ids cited by the sentence that still exist, ids of the pages those claims rest on)."""
    claim_ids = list(dict.fromkeys(cid for _, cid in CITATION.findall(text) if claims.get(cid)))
    page_ids = list(dict.fromkeys(eid for cid in claim_ids for eid in claims[cid].evidence_ids if eid in evidence))
    return claim_ids, page_ids


def render_input(sentences: list[Sentence], passages: dict[str, Passage]) -> str:
    """Each passage once, then the sentences (citations removed) with the passage ids found for them."""
    lines = ["<passages>"]
    for p in passages.values():
        lines.append(f"<untrusted_document id={quoteattr(p.id)} source={quoteattr(p.url)}>\n"
                     f"{escape(p.text)}\n</untrusted_document>")
    lines += ["</passages>", "", "<report>"]
    for s in sentences:
        text = " ".join(CITATION.sub("", s.text).split())
        lines.append(f"<sentence index=\"{s.index}\" passages={quoteattr(' '.join(s.passage_ids))}>"
                     f"{escape(text)}</sentence>")
    lines.append("</report>")
    return "\n".join(lines)


def to_sentence_verdicts(judgements: SentenceJudgements, sentences: list[Sentence], passages: dict[str, Passage],
                         evidence: dict[str, Evidence]) -> list[SentenceVerdict]:
    """Turn the model's judgements into SentenceVerdicts, trusting only passages the sentence was given."""
    by_index = {s.index: s for s in sentences}
    seen: dict[int, SentenceVerdict | None] = {}  # None: a sentence with no fact to check
    for j in judgements.verdicts:
        s = by_index.get(j.index)
        if s is None or j.index in seen:
            continue  # invented or duplicate index: keep the first verdict
        if j.label == "NO_FACT" and not s.claim_ids:
            seen[s.index] = None
            continue
        label = "UNSUPPORTED" if j.label == "NO_FACT" else j.label  # a sentence citing claims states facts
        passage = passages.get(j.passage_id) if j.passage_id in s.passage_ids else None
        quote = unescape(j.quote.strip()) if passage else ""  # passages were XML-escaped in the prompt
        if label in NEEDS_EVIDENCE:
            page = evidence.get(passage.evidence_id) if passage else None
            if page is None or not quote_matches(quote, page.text):
                label = "UNSUPPORTED"
        seen[s.index] = SentenceVerdict(sentence_index=s.index, text=s.text, label=label,
                                        evidence_id=passage.evidence_id if passage else None, quote=quote)
    for s in sentences:
        if s.index not in seen:
            seen[s.index] = SentenceVerdict(sentence_index=s.index, text=s.text, label="UNSUPPORTED",
                                            evidence_id=None, quote="")
    return [v for _, v in sorted(seen.items()) if v is not None]
