"""Ranking metrics. Each takes one query's results as a list of booleans
(is the result at this rank relevant?), best rank first."""


def recall_at_k(relevant: list[bool], k: int) -> float:
    """1 if any of the top k is relevant, else 0. With one gold passage per query
    (our case) this is the usual recall@k; averaged over queries it's the hit rate."""
    return float(any(relevant[:k]))


def reciprocal_rank(relevant: list[bool], k: int = 10) -> float:
    """1 / rank of the first relevant result within the top k, or 0. Averaged: MRR@k."""
    for rank, rel in enumerate(relevant[:k], 1):
        if rel:
            return 1.0 / rank
    return 0.0


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0
