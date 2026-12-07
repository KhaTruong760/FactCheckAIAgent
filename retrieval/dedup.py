"""Near-duplicate detection with word shingles and Jaccard similarity.

The web repeats itself: wire stories are syndicated word for word, and content
farms copy encyclopedia paragraphs. Five copies of one passage would fill all of
the top-5 results with a single source, so the index keeps one copy and records
the other URLs in `also_in`.

Exact pairwise Jaccard is O(n^2), which is fine for a run's few hundred chunks.
MinHash/LSH is the scalable version if the index ever spans many runs.
"""
import re

SHINGLE_WORDS = 5
DUPLICATE_JACCARD = 0.8      # chunks: share of shingles two chunks must have in common to count as copies
DUPLICATE_CONTAINMENT = 0.8  # pages: share of the shorter page found in the longer one

_WORD = re.compile(r"\w+")


def shingles(text: str, n: int = SHINGLE_WORDS) -> frozenset[tuple[str, ...]]:
    """Every run of n consecutive words, lowercased. Short texts are one shingle."""
    words = _WORD.findall(text.lower())
    if len(words) <= n:
        return frozenset([tuple(words)]) if words else frozenset()
    return frozenset(tuple(words[i:i + n]) for i in range(len(words) - n + 1))


def jaccard(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def containment(a: frozenset, b: frozenset) -> float:
    """Share of the smaller set found in the larger one. Unlike Jaccard, a page that
    copies an article and adds its own header and comments still scores near 1."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def is_near_duplicate(a: frozenset, b: frozenset, threshold: float = DUPLICATE_JACCARD) -> bool:
    return jaccard(a, b) >= threshold
