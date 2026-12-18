"""Embedder and Reranker interfaces.

Implementations are synchronous because local models block on the GPU. Async
callers should run them in a worker thread.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

TokenCounter = Callable[[str], int]
"""Counts tokens the way the embedder will, so chunk sizes match what it sees."""


@dataclass(frozen=True)
class SparseVector:
    """Lexical weights by token id: the keyword half of hybrid search."""

    indices: list[int]
    values: list[float]


@dataclass(frozen=True)
class Embedding:
    dense: list[float]
    sparse: SparseVector


class Embedder(Protocol):
    name: str
    """Identifies the model and revision. A new name forces a re-index."""
    dimension: int

    def embed_documents(self, texts: Sequence[str]) -> list[Embedding]: ...

    def embed_query(self, text: str) -> Embedding: ...


class Reranker(Protocol):
    name: str

    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        """Relevance of each document to the query. Higher is better."""
        ...
