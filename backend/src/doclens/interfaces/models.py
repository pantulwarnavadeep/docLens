"""Embedder, Reranker and JsonGenerator interfaces.

Embedder and Reranker are synchronous because local models block on the GPU:
async callers should run them in a worker thread. JsonGenerator is async because
it calls a remote API.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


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


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_tokens + other.cache_read_tokens,
            self.cache_write_tokens + other.cache_write_tokens,
        )


@dataclass(frozen=True)
class JsonReply:
    text: str
    """The model's raw output. It is untrusted until validated."""
    stop_reason: str
    usage: Usage


class JsonGenerator(Protocol):
    """A model asked for JSON matching a schema. Callers must still validate the reply."""

    name: str

    async def generate(
        self, *, system: str, document: str, instruction: str, schema: dict
    ) -> JsonReply:
        """`document` is the large stable part (cached); `instruction` follows it."""
        ...
