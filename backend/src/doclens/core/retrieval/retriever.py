"""Hybrid search for candidates, then a cross-encoder picks the best few.

The final order is the reranker's score times a weight for the chunk's audience,
so user documentation outranks text written for agents when both fit the
question about as well. The unweighted score is kept: it is the reranker's own
judgement of relevance, which later steps compare with a "not in the docs" threshold.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from doclens.core.interfaces import Embedder, Reranker
from doclens.core.retrieval.index import ChunkIndex, SearchFilter
from doclens.core.schemas import Chunk

CANDIDATES = 60
TOP_K = 6
AUDIENCE_WEIGHTS: Mapping[str, float] = MappingProxyType({"user": 1.0, "agent": 0.85})
"""A starting point; the D4 evals tune the agent weight. Chunks with no audience weigh 1."""


@dataclass(frozen=True)
class RankedChunk:
    chunk: Chunk
    rerank_score: float
    """The reranker's relevance score, 0 to 1."""
    hybrid_rank: int
    """1-based position before reranking, to show what reranking changed."""
    score: float
    """`rerank_score` times the audience weight: what the final order uses."""


class Retriever:
    def __init__(
        self,
        index: ChunkIndex,
        reranker: Reranker,
        audience_weights: Mapping[str, float] = AUDIENCE_WEIGHTS,
    ) -> None:
        self._index = index
        self._reranker = reranker
        self._weights = audience_weights

    @property
    def embedder(self) -> Embedder:
        """The model the index was made with, for comparing other short texts."""
        return self._index.embedder

    def retrieve(
        self,
        app: str,
        query: str,
        candidates: int = CANDIDATES,
        top_k: int = TOP_K,
        where: SearchFilter | None = None,
    ) -> list[RankedChunk]:
        hits = self._index.search(app, query, limit=candidates, where=where)
        if not hits:
            return []
        scores = self._reranker.score(query, [hit.chunk.text for hit in hits])
        ranked = sorted(
            (
                RankedChunk(
                    chunk=hit.chunk,
                    rerank_score=score,
                    hybrid_rank=rank,
                    score=score * self._weight(hit.chunk),
                )
                for rank, (hit, score) in enumerate(zip(hits, scores, strict=True), 1)
            ),
            key=lambda item: (-item.score, item.hybrid_rank),
        )
        return ranked[:top_k]

    def _weight(self, chunk: Chunk) -> float:
        return self._weights.get(chunk.audience.value, 1.0) if chunk.audience else 1.0
