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


# Classification metrics. Each takes parallel lists of gold and predicted labels,
# one entry per example.

def confusion_matrix(gold: list[str], pred: list[str]) -> dict[str, dict[str, int]]:
    """counts[g][p] = examples with gold label g that were predicted p. Rows are gold
    labels; columns include any predicted label, even one with no gold (e.g. PARTIAL)."""
    if len(gold) != len(pred):
        raise ValueError(f"{len(gold)} gold labels but {len(pred)} predictions")
    counts: dict[str, dict[str, int]] = {}
    for g, p in zip(gold, pred):
        row = counts.setdefault(g, {})
        row[p] = row.get(p, 0) + 1
    return counts


def per_class(gold: list[str], pred: list[str], labels: list[str]) -> dict[str, dict[str, float]]:
    """Precision, recall, F1 and support (gold count) for each label in labels.
    A prediction outside labels is never correct, so it only lowers recall."""
    if len(gold) != len(pred):
        raise ValueError(f"{len(gold)} gold labels but {len(pred)} predictions")
    scores = {}
    for label in labels:
        tp = sum(g == label and p == label for g, p in zip(gold, pred))
        predicted = sum(p == label for p in pred)
        support = sum(g == label for g in gold)
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        scores[label] = {"precision": precision, "recall": recall, "f1": f1, "support": support}
    return scores


def macro_f1(scores: dict[str, dict[str, float]]) -> float:
    """Unweighted mean F1 over classes, so each class counts the same however rare."""
    return mean([s["f1"] for s in scores.values()])


def accuracy(gold: list[str], pred: list[str]) -> float:
    return mean([float(g == p) for g, p in zip(gold, pred)])


def partial_as_supported(pred: list[str]) -> list[str]:
    """Lenient scoring: datasets with no PARTIAL gold read a PARTIAL verdict as SUPPORTED."""
    return ["SUPPORTED" if p == "PARTIAL" else p for p in pred]
