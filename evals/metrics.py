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


# Calibration metrics. Each takes parallel lists, one entry per prediction: the stated
# probability that it is right, and whether it was.

def reliability_bins(confidence: list[float], correct: list[bool], n_bins: int = 10) -> list[dict[str, float]]:
    """Group predictions into equal-width confidence bins, for a reliability diagram.
    Bins are [lo, hi), except the last, which includes 1.0. Empty bins are left out."""
    if len(confidence) != len(correct):
        raise ValueError(f"{len(confidence)} confidences but {len(correct)} outcomes")
    if n_bins < 1:
        raise ValueError(f"n_bins must be at least 1, got {n_bins}")
    groups: dict[int, list[tuple[float, bool]]] = {}
    for c, ok in zip(confidence, correct):
        if not 0.0 <= c <= 1.0:
            raise ValueError(f"confidence {c} is not between 0 and 1")
        groups.setdefault(min(int(c * n_bins), n_bins - 1), []).append((c, ok))
    return [
        {
            "lo": i / n_bins,
            "hi": (i + 1) / n_bins,
            "count": len(group),
            "confidence": mean([c for c, _ in group]),
            "accuracy": mean([float(ok) for _, ok in group]),
        }
        for i, group in sorted(groups.items())
    ]


def ece(confidence: list[float], correct: list[bool], n_bins: int = 10) -> float:
    """Expected calibration error: the mean gap between confidence and accuracy per bin,
    weighted by bin size. 0 is perfect. The value depends on n_bins, so compare like with like."""
    bins = reliability_bins(confidence, correct, n_bins)
    return sum(b["count"] * abs(b["confidence"] - b["accuracy"]) for b in bins) / len(confidence) if bins else 0.0


def brier(prob: list[float], outcome: list[bool]) -> float:
    """Mean squared error of the probabilities. Lower is better; unlike ECE it needs no bins,
    and it also penalizes giving every example the same number."""
    return mean([(p - float(y)) ** 2 for p, y in zip(prob, outcome, strict=True)])


def auc(prob: list[float], outcome: list[bool]) -> float | None:
    """Chance that a random true example gets a higher probability than a random false one
    (ties count half). 0.5 is useless, 1.0 separates them fully; None if one kind is missing."""
    pos = [p for p, y in zip(prob, outcome, strict=True) if y]
    neg = [p for p, y in zip(prob, outcome, strict=True) if not y]
    if not pos or not neg:
        return None
    return mean([1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg])
