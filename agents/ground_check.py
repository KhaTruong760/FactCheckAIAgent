"""ground_check node: deterministic checks between critique and the revision router.

1. Grounded quotes: a verdict that cites a page must quote it. The quote is
   fuzzy-matched against the page text; below QUOTE_MATCH_THRESHOLD the verdict
   is downgraded to UNSUPPORTED, since the critic may have paraphrased or invented it.
2. Revision: if too many claims still fail, and rounds and budget are left, the
   failing claims' sub-questions are sent back to research.

No LLM, so it's cheap to test in isolation and shows up as its own step in traces.
"""
import re

from langgraph.runtime import Runtime
from rapidfuzz import fuzz

from graph.context import RunContext
from graph.progress import emit
from graph.state import PASSING, FactCheckState
from schemas import Evidence, RevisionRequest, Usage, Verdict

QUOTE_MATCH_THRESHOLD = 90  # rapidfuzz partial_ratio, 0-100
MAX_UNSUPPORTED_RATIO = 0.2  # revise only when more than this share of claims fails

# curly quotes and dashes that pages and models swap freely
_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def ground_check(state: FactCheckState, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context or RunContext()
    downgraded = {
        cid: check_quote(v, state["evidence"].get(v.evidence_id))
        for cid, v in state["verdicts"].items()
        if v is not None and v.evidence_id is not None
    }
    downgraded = {cid: v for cid, v in downgraded.items() if v is not state["verdicts"][cid]}
    verdicts = {**state["verdicts"], **downgraded}

    requests = revision_requests(state, verdicts, ctx)
    if downgraded:
        emit("ground_check", "downgraded", f"{len(downgraded)} quotes not found on their pages",
             claim_ids=sorted(downgraded))
    if not requests:
        emit("ground_check", "pass", "no revision needed, writing the report", round=state["round"])
        return {"verdicts": downgraded, "revision_requests": []}
    sq_ids = [r.sub_question_id for r in requests]
    failing = sum(len(r.claim_ids) for r in requests)
    emit("ground_check", "revise", f"round {state['round'] + 1}: {failing} claims failed, re-researching "
         + ", ".join(sq_ids), round=state["round"] + 1, sub_question_ids=sq_ids, claims=failing)
    # drop the failing verdicts so critique re-judges whatever research brings back
    tombstones = {cid: None for r in requests for cid in r.claim_ids}
    return {
        "round": state["round"] + 1,
        "revision_requests": requests,
        "verdicts": {**downgraded, **tombstones},
    }


def check_quote(verdict: Verdict, page: Evidence | None) -> Verdict:
    """Return the verdict unchanged if its quote is on the page, else an UNSUPPORTED copy."""
    if verdict.label not in {"SUPPORTED", "PARTIAL", "CONTRADICTED"}:
        return verdict
    if page is None:
        problem = f"cited page {verdict.evidence_id} is not in the evidence"
    elif not quote_matches(verdict.quote, page.text):
        problem = f"quote not found on page {verdict.evidence_id}"
    else:
        return verdict
    return verdict.model_copy(update={
        "label": "UNSUPPORTED",
        "reason": f"Downgraded from {verdict.label}: {problem}. {verdict.reason}",
    })


def quote_matches(quote: str, text: str) -> bool:
    quote, text = normalize(quote), normalize(text)
    if not quote:
        return False
    return fuzz.partial_ratio(quote, text, score_cutoff=QUOTE_MATCH_THRESHOLD) > 0


def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s.translate(_TRANSLATE)).strip().lower()


def revision_requests(state: FactCheckState, verdicts: dict[str, Verdict | None],
                      ctx: RunContext) -> list[RevisionRequest]:
    """One request per sub-question with failing claims, or [] if no revision should run."""
    live = [v for v in verdicts.values() if v is not None]
    failing = [v for v in live if v.label not in PASSING]
    if not live or len(failing) / len(live) <= MAX_UNSUPPORTED_RATIO:
        return []
    if state["round"] >= ctx.max_rounds:
        return []
    if state.get("usage", Usage()).cost_usd >= ctx.max_cost_usd:
        return []

    next_round = state["round"] + 1
    grouped: dict[str, list[Verdict]] = {}
    for v in failing:
        grouped.setdefault(state["claims"][v.claim_id].sub_question_id, []).append(v)
    return [
        RevisionRequest(
            round=next_round,
            sub_question_id=sq_id,
            claim_ids=[v.claim_id for v in vs],
            missing="; ".join(v.reason for v in vs),
        )
        for sq_id, vs in grouped.items()
    ]
