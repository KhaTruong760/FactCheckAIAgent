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
    max_sub_questions: int = 5
    max_claims_per_question: int = 6
    max_research_tool_calls: int = 8  # searches + fetches per sub-question
    max_rounds: int = 2               # revision rounds after the first research pass
    max_cost_usd: float = 1.00        # no new revision round once a run has spent this much
