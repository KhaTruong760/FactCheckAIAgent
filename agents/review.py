"""review node: a person rules on the claims the critic left PARTIAL (DECISIONS.md D9).

The router sends a run here only once research is over, so after ground_check has
downgraded bad quotes and no revision round is left. interrupt() then stops the run; its
state waits in the checkpointer, across restarts, until someone resumes it with

    Command(resume={"decisions": {claim_id: "approve" | "reject"}})

Approved claims become SUPPORTED and reach the writer, rejected ones UNSUPPORTED. A claim
without a decision stays PARTIAL, which keeps it out of the report like any other
unverified claim, so resuming with no decisions skips the review.

This rescues good claims the critic was too strict about. It doesn't catch bad claims the
critic passed: those never come here.
"""
from collections.abc import Mapping
from typing import Literal

from langgraph.types import interrupt

from graph.progress import emit
from graph.state import FactCheckState
from schemas import Verdict

Decision = Literal["approve", "reject"]
OUTCOME = {"approve": ("SUPPORTED", "Approved"), "reject": ("UNSUPPORTED", "Rejected")}


def review(state: FactCheckState) -> dict:
    queue = review_queue(state)
    # resuming runs this node again from the top: nothing before this line may have side effects
    decisions = interrupt({"claim_ids": queue})["decisions"]
    decided = {cid: apply_decision(state["verdicts"][cid], decisions[cid]) for cid in queue if cid in decisions}
    approved = sum(v.label == "SUPPORTED" for v in decided.values())
    counts = {"approved": approved, "rejected": len(decided) - approved, "undecided": len(queue) - len(decided)}
    emit("review", "done", "reviewer: " + ", ".join(f"{n} {what}" for what, n in counts.items()), **counts)
    return {"verdicts": decided}


def review_queue(state: Mapping) -> list[str]:
    """Ids of the claims a person should rule on: every one still PARTIAL."""
    return [cid for cid, v in state["verdicts"].items()
            if v is not None and v.label == "PARTIAL" and state["claims"].get(cid) is not None]


def apply_decision(verdict: Verdict, decision: Decision) -> Verdict:
    """The verdict relabelled; its confidence and quote stay the critic's own."""
    label, word = OUTCOME[decision]
    return verdict.model_copy(update={
        "label": label,
        "reason": f"{word} by a human reviewer (critic: {verdict.label}). {verdict.reason}",
    })
