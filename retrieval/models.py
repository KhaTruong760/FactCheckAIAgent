"""Local embedding and reranking models, loaded once per process on first use.

Both run through fastembed (ONNX Runtime), not sentence-transformers: same BAAI
models, without pulling in PyTorch, which keeps installs and the Week 6 Docker
image small. Weights download to the Hugging Face cache on first use.

The index only depends on the two small protocols below, so tests pass fakes
and never load a model.
"""
import threading
from typing import Protocol

import numpy as np

EMBED_MODEL = "BAAI/bge-small-en-v1.5"          # 384-dim, ~130 MB
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-12-v2"  # cross-encoder, ~120 MB; bge-reranker-base is 1 GB


class Embedder(Protocol):
    def embed_passages(self, texts: list[str]) -> np.ndarray: ...   # (n, dim), L2-normalized
    def embed_query(self, text: str) -> np.ndarray: ...             # (dim,), L2-normalized


class Reranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]: ...


class FastEmbedder:
    def __init__(self, model: str = EMBED_MODEL):
        from fastembed import TextEmbedding  # deferred: importing loads onnxruntime
        self._model = TextEmbedding(model)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return _normalize(np.array(list(self._model.passage_embed(texts))))

    def embed_query(self, text: str) -> np.ndarray:
        # bge models expect an instruction prefix on queries; query_embed adds it
        return _normalize(np.array(list(self._model.query_embed(text))))[0]


class FastReranker:
    def __init__(self, model: str = RERANK_MODEL):
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        self._model = TextCrossEncoder(model)

    def score(self, query: str, passages: list[str]) -> list[float]:
        return [float(s) for s in self._model.rerank(query, passages)]


_lock = threading.Lock()  # parallel research branches may ask for a model at the same time
_embedder: Embedder | None = None
_reranker: Reranker | None = None


def default_embedder() -> Embedder:
    global _embedder
    with _lock:
        if _embedder is None:
            _embedder = FastEmbedder()
        return _embedder


def default_reranker() -> Reranker:
    global _reranker
    with _lock:
        if _reranker is None:
            _reranker = FastReranker()
        return _reranker


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)
