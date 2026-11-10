"""critique node: judge each new claim against the pages it cites.

No tools yet (`retrieve` arrives in Week 3), so this is one structured-output
call per sub-question, run concurrently. A claim is judged only against its own
evidence_ids, since those are the sources the report will cite for it.

The model never sees the topic or the claim being checked, only claims and
pages. That keeps it a plain claim-vs-evidence classifier, which is what the
Week 4 evals call directly through judge_claims().

Code, not the model, decides which IDs are valid: verdicts for unknown claims
are dropped, a claim the model skipped is marked UNSUPPORTED, and a verdict that
points at a page the claim doesn't cite is downgraded. Whether the quote really
appears on the page is checked afterwards by ground_check.
"""
from typing import Literal
from xml.sax.saxutils import escape, quoteattr, unescape

from langgraph.runtime import Runtime
from pydantic import BaseModel, Field

from graph.context import RunContext
from graph.state import FactCheckState
from llm import chat_model, load_prompt, usage_from
from schemas import Claim, Evidence, Usage, Verdict

NEEDS_EVIDENCE = {"SUPPORTED", "PARTIAL", "CONTRADICTED"}  # labels that must point at a page


class Judgement(BaseModel):
    """Evidence fields come before the label so the model finds the quote first, then decides."""
    claim_id: str = Field(description="id attribute of the claim being judged")
    evidence_id: str | None = Field(description="id of the page the quote is from; null if no page is relevant")
    quote: str = Field(description="Exact passage copied from that page, or empty if there is none")
    reason: str = Field(description="One sentence: how the quote relates to the claim")
    label: Literal["SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED"]
    confidence: float = Field(description="Probability from 0 to 1 that the label is correct")


class Judgements(BaseModel):
    verdicts: list[Judgement] = Field(description="Exactly one verdict per claim")


class CriticRefused(RuntimeError):
    pass


def critic_agent(state: FactCheckState, runtime: Runtime[RunContext]) -> dict:
    ctx = runtime.context or RunContext()
    # only judge claims that don't have a verdict yet: each revision round costs
    # only as much as the claims it brought back
    pending = [c for cid, c in state["claims"].items() if c is not None and cid not in state["verdicts"]]
    verdicts, usage = judge_claims(pending, state["evidence"], ctx.critic_model)
    return {"verdicts": verdicts, "usage": usage}


def judge_claims(claims: list[Claim], evidence: dict[str, Evidence], model_id: str) -> tuple[dict[str, Verdict], Usage]:
    """Label each claim against its cited evidence. Usable without the graph."""
    if not claims:
        return {}, Usage()

    groups: dict[str, list[Claim]] = {}
    for c in claims:
        groups.setdefault(c.sub_question_id, []).append(c)
    batches = list(groups.values())

    model = chat_model(model_id, effort="medium").with_structured_output(
        Judgements,
        method="json_schema",  # native structured output, as in the planner
        include_raw=True,      # keep the raw AIMessage so we can read usage and stop_reason
    )
    system = load_prompt("critic_v1")
    outs = model.batch([[("system", system), ("user", render_input(batch, evidence))] for batch in batches])

    verdicts: dict[str, Verdict] = {}
    usage = Usage()
    for batch, out in zip(batches, outs):
        raw = out["raw"]
        usage += usage_from(raw)
        if raw.response_metadata.get("stop_reason") == "refusal":
            raise CriticRefused(f"Model declined to judge claims {[c.id for c in batch]}")
        if out["parsing_error"] or out["parsed"] is None:
            raise ValueError(f"Critic returned unparseable output: {out['parsing_error']}")
        verdicts.update(to_verdicts(out["parsed"], batch))
    return verdicts, usage


def render_input(claims: list[Claim], evidence: dict[str, Evidence]) -> str:
    """Each cited page once, then the claims with the page ids they cite."""
    page_ids = list(dict.fromkeys(eid for c in claims for eid in c.evidence_ids if eid in evidence))
    lines = ["<sources>"]
    for eid in page_ids:
        ev = evidence[eid]
        lines.append(f"<untrusted_document id={quoteattr(eid)} source={quoteattr(ev.url)}>\n"
                     f"{escape(ev.text)}\n</untrusted_document>")
    lines += ["</sources>", "", "<claims>"]
    for c in claims:
        cited = quoteattr(" ".join(eid for eid in c.evidence_ids if eid in evidence))
        lines.append(f"<claim id={quoteattr(c.id)} sources={cited}>{escape(c.text)}</claim>")
    lines.append("</claims>")
    return "\n".join(lines)


def to_verdicts(judgements: Judgements, claims: list[Claim]) -> dict[str, Verdict]:
    """Turn the model's judgements into Verdicts, trusting only IDs that exist."""
    by_id = {c.id: c for c in claims}
    verdicts: dict[str, Verdict] = {}
    for j in judgements.verdicts:
        claim = by_id.get(j.claim_id)
        if claim is None or j.claim_id in verdicts:
            continue  # invented or duplicate claim id: keep the first verdict
        label, reason = j.label, " ".join(j.reason.split())
        evidence_id = j.evidence_id if j.evidence_id in claim.evidence_ids else None
        if label in NEEDS_EVIDENCE and evidence_id is None:
            label, reason = "UNSUPPORTED", f"Downgraded from {j.label}: no page this claim cites was given. {reason}"
        verdicts[claim.id] = Verdict(
            claim_id=claim.id,
            label=label,
            confidence=min(max(j.confidence, 0.0), 1.0),
            quote=unescape(j.quote.strip()) if evidence_id else "",  # pages were XML-escaped in the prompt
            evidence_id=evidence_id,
            reason=reason,
        )
    for claim in claims:
        if claim.id not in verdicts:
            verdicts[claim.id] = Verdict(claim_id=claim.id, label="UNSUPPORTED", confidence=0.0, quote="",
                                         evidence_id=None, reason="Critic returned no verdict for this claim.")
    return verdicts
