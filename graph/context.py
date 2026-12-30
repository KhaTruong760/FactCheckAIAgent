from dataclasses import dataclass


@dataclass(frozen=True)
class RunContext:
    """Static per-run config, passed as `invoke(..., context=RunContext())`.

    Unlike graph state it is not checkpointed and no node can change it, so it's
    the place for knobs an ablation swaps (models, limits) without code changes.
    """
    planner_model: str = "claude-sonnet-5-5"
    researcher_model: str = "claude-sonnet-5-5"
    critic_model: str = "claude-haiku-4-5-20251001"
    writer_model: str = "claude-sonnet-5-5"
    audit_model: str = "claude-haiku-4-5-20251001"
    max_sub_questions: int = 5
    max_claims_per_question: int = 6
    max_research_tool_calls: int = 8  # searches, fetches and retrieves per sub-question
    max_critic_tool_calls: int = 4    # retrieves per critic batch (one batch per sub-question)
    critic: bool = True               # False skips critique and ground_check (so no revision rounds); the writer uses every claim
    max_rounds: int = 2               # revision rounds after the first research pass
    max_cost_usd: float = 1.00        # no new revision round once a run has spent this much
    review: bool = False              # pause for a person to rule on PARTIAL claims (D9); off by default since evals and the CLI have nobody to ask
    rerank: bool = True               # cross-encoder reranking in `retrieve` (audit never reranks, D7); off for the ablation
