"""EvidenceIndex: hybrid search over the pages a run has fetched.

    add(evidence) -> chunk -> drop near-duplicates
    search(query) -> BM25 top-N  ┐
                     dense top-N ┴─ reciprocal rank fusion -> cross-encoder rerank -> top-k

BM25 catches exact terms (names, numbers, rare words) that embeddings blur;
embeddings catch paraphrases ("height" vs "how tall") that BM25 misses. Fusing
by rank, not score, means the two never need calibrating against each other.
The reranker reads query and passage together, which is more accurate than
either but too slow to run over everything, so it only reorders the fused top-N.

The index is in-memory and built per use, never stored in graph state: it can
always be rebuilt from state["evidence"], so checkpoints stay small and a
resumed run just re-indexes.
"""
import math
import re
import threading
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np
from py_rust_stemmers import SnowballStemmer
from rank_bm25 import BM25Okapi

from retrieval.chunking import CHUNK_CHARS, chunk_spans
from retrieval.dedup import DUPLICATE_CONTAINMENT, containment, is_near_duplicate, shingles
from retrieval.models import Embedder, Reranker, default_embedder, default_reranker
from schemas import Evidence

CANDIDATES = 20  # how many fused results the reranker reorders
RRF_K = 60       # standard constant from the RRF paper; damps the gap between rank 1 and rank 2

_WORD = re.compile(r"\w+")
_STEMMER = SnowballStemmer("english")  # "finished" and "finish" are the same word to BM25
_STOPWORDS = frozenset(
    "a an and are as at be by did do does for from has have how in is it its of on or that the this "
    "to was were what when where which who whom why will with".split()
)


class LuceneBM25(BM25Okapi):
    """BM25 with Lucene's IDF, log(1 + (N - n + 0.5) / (n + 0.5)), which is always positive.

    The classic Okapi IDF is 0 for a word in exactly half the chunks and negative
    above that. A run's index is small (sometimes two pages), so that would happen
    to ordinary query words and silently drop matching chunks.
    """
    def _calc_idf(self, nd):
        for word, freq in nd.items():
            self.idf[word] = math.log(1 + (self.corpus_size - freq + 0.5) / (freq + 0.5))


@dataclass
class Chunk:
    id: str             # f"{evidence_id}#{n}"
    evidence_id: str
    url: str
    start: int          # chunk text is evidence.text[start:end], verbatim
    end: int
    text: str
    credibility: float
    shingles: frozenset = field(repr=False)
    also_in: list[str] = field(default_factory=list)  # URLs of near-duplicates dropped in favour of this one


@dataclass
class Hit:
    chunk: Chunk
    score: float  # reranker logit, or fused RRF score when not reranking; only comparable within one search


class EvidenceIndex:
    def __init__(self, embedder: Embedder | None = None, reranker: Reranker | None = None,
                 chunk_chars: int = CHUNK_CHARS):
        # None means the shared local models, loaded on the first search rather than here,
        # so building an index (e.g. in a test that never searches) costs nothing
        self._embedder, self._reranker = embedder, reranker
        self._chunk_chars = chunk_chars
        self._chunks: dict[str, Chunk] = {}
        self._pages: dict[str, frozenset] = {}  # kept evidence id -> page shingles
        self._alias: dict[str, str] = {}        # duplicate evidence id -> id of the copy that was kept
        self._vectors: dict[str, np.ndarray] = {}
        self._bm25: tuple[list[str], LuceneBM25] | None = None  # (chunk ids, model), rebuilt after changes
        self._lock = threading.Lock()  # an agent can run fetch and retrieve tool calls concurrently

    def __len__(self) -> int:
        return len(self._chunks)

    def chunks(self) -> list[Chunk]:
        """Every chunk kept after de-duplication."""
        with self._lock:
            return list(self._chunks.values())

    def add(self, ev: Evidence) -> None:
        """Index a page. Adding the same evidence id again is a no-op."""
        with self._lock:
            if ev.id in self._pages or ev.id in self._alias:
                return
            page_shingles = shingles(ev.text)
            dup_of = next((eid for eid, sh in self._pages.items()
                           if containment(page_shingles, sh) >= DUPLICATE_CONTAINMENT), None)
            if dup_of is not None:
                kept = self._chunks_of(dup_of)
                if not kept or ev.domain_score <= kept[0].credibility:
                    self._alias[ev.id] = dup_of
                    _mark_copies(kept, page_shingles, [ev.url])
                    return
                # the new copy is from a more credible site: it replaces the old one
                old_shingles = self._pages[dup_of]
                old_urls = list(dict.fromkeys([kept[0].url, *(u for c in kept for u in c.also_in)]))
                self._remove_page(dup_of)
                self._alias[dup_of] = ev.id
                self._alias = {d: ev.id if k == dup_of else k for d, k in self._alias.items()}
                self._add_page(ev, page_shingles)
                _mark_copies(self._chunks_of(ev.id), old_shingles, old_urls)
            else:
                self._add_page(ev, page_shingles)

    def add_all(self, evidence: Iterable[Evidence]) -> "EvidenceIndex":
        for ev in evidence:
            self.add(ev)
        return self

    def search(self, query: str, k: int = 5, *, rerank: bool = True, mode: str = "hybrid",
               evidence_ids: Iterable[str] | None = None, bm25_weight: float = 1.0) -> list[Hit]:
        """Top-k chunks for `query`. mode is "hybrid", "bm25" or "dense" (the last two for ablations).
        evidence_ids limits the search to those pages (or the copies kept in their place).
        bm25_weight scales BM25's vote against dense's (1.0) in hybrid fusion."""
        if mode not in ("hybrid", "bm25", "dense"):
            raise ValueError(f"Unknown search mode {mode!r}")
        with self._lock:
            allowed = None if evidence_ids is None else {self._alias.get(e, e) for e in evidence_ids}
            ids = [cid for cid, c in self._chunks.items() if allowed is None or c.evidence_id in allowed]
            if not ids or not query.strip():
                return []
            rankings, weights = [], []
            if mode in ("hybrid", "bm25"):
                rankings.append(self._bm25_ranking(query, ids))
                weights.append(bm25_weight)
            if mode in ("hybrid", "dense"):
                rankings.append(self._dense_ranking(query, ids))
                weights.append(1.0)
            fused = reciprocal_rank_fusion(rankings, weights=weights)[:CANDIDATES]
            hits = [Hit(self._chunks[cid], score) for cid, score in fused]
        if rerank and hits:
            scores = (self._reranker or default_reranker()).score(query, [h.chunk.text for h in hits])
            hits = [Hit(h.chunk, s) for h, s in sorted(zip(hits, scores), key=lambda p: -p[1])]
        return hits[:k]

    # --- internals (callers hold the lock) ---

    def _add_page(self, ev: Evidence, page_shingles: frozenset) -> None:
        self._pages[ev.id] = page_shingles
        for n, (start, end) in enumerate(chunk_spans(ev.text, self._chunk_chars)):
            text = ev.text[start:end]
            chunk = Chunk(id=f"{ev.id}#{n}", evidence_id=ev.id, url=ev.url, start=start, end=end, text=text,
                          credibility=ev.domain_score, shingles=shingles(text))
            # a paragraph copied into an otherwise different page
            twin = next((c for c in self._chunks.values() if is_near_duplicate(chunk.shingles, c.shingles)), None)
            if twin is None:
                self._chunks[chunk.id] = chunk
            elif chunk.credibility > twin.credibility:
                chunk.also_in += [twin.url, *twin.also_in]
                del self._chunks[twin.id]
                self._chunks[chunk.id] = chunk
            elif ev.url not in twin.also_in and ev.url != twin.url:
                twin.also_in.append(ev.url)
        self._bm25 = None

    def _remove_page(self, evidence_id: str) -> None:
        for c in self._chunks_of(evidence_id):
            del self._chunks[c.id]
            self._vectors.pop(c.id, None)
        del self._pages[evidence_id]
        self._bm25 = None

    def _chunks_of(self, evidence_id: str) -> list[Chunk]:
        return [c for c in self._chunks.values() if c.evidence_id == evidence_id]

    def _bm25_ranking(self, query: str, ids: list[str]) -> list[str]:
        if self._bm25 is None:
            all_ids = list(self._chunks)
            self._bm25 = (all_ids, LuceneBM25([tokenize(self._chunks[c].text) or [""] for c in all_ids]))
        all_ids, bm25 = self._bm25
        scores = dict(zip(all_ids, bm25.get_scores(tokenize(query))))
        # a chunk with no query term in common is not a match, however few chunks there are
        matched = [cid for cid in ids if scores[cid] > 0]
        return sorted(matched, key=lambda cid: -scores[cid])[:CANDIDATES]

    def _dense_ranking(self, query: str, ids: list[str]) -> list[str]:
        embedder = self._embedder or default_embedder()
        missing = [cid for cid in ids if cid not in self._vectors]
        if missing:  # embed lazily, so pages that are never searched are never embedded
            for cid, vec in zip(missing, embedder.embed_passages([self._chunks[c].text for c in missing])):
                self._vectors[cid] = vec
        sims = np.stack([self._vectors[cid] for cid in ids]) @ embedder.embed_query(query)
        order = np.argsort(-sims)[:CANDIDATES]
        return [ids[i] for i in order]


def _mark_copies(chunks: list[Chunk], copy_shingles: frozenset, urls: list[str]) -> None:
    """Add `urls` to also_in of the chunks whose text is on the copy. A page that copies
    only part of an article shouldn't count as a second source for the rest of it."""
    for c in chunks:
        if containment(c.shingles, copy_shingles) >= DUPLICATE_CONTAINMENT:
            c.also_in += [u for u in urls if u not in c.also_in and u != c.url]


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = RRF_K,
                           weights: list[float] | None = None) -> list[tuple[str, float]]:
    """Combine ranked lists: each item scores sum(weight / (k + rank)), weights default 1. Best first."""
    scores: dict[str, float] = {}
    for ranking, weight in zip(rankings, weights or [1.0] * len(rankings)):
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0.0) + weight / (k + rank)
    return sorted(scores.items(), key=lambda p: -p[1])


def tokenize(text: str) -> list[str]:
    return _STEMMER.stem_words([w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS])
