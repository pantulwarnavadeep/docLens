"""Hybrid search for candidates, then a cross-encoder picks the best few."""

from dataclasses import dataclass

from doclens.core.interfaces import Reranker
from doclens.core.retrieval.index import ChunkIndex
from doclens.core.schemas import Chunk

CANDIDATES = 30
TOP_K = 6


@dataclass(frozen=True)
class RankedChunk:
    chunk: Chunk
    rerank_score: float
    hybrid_rank: int
    """1-based position before reranking, to show what reranking changed."""


class Retriever:
    def __init__(self, index: ChunkIndex, reranker: Reranker) -> None:
        self._index = index
        self._reranker = reranker

    def retrieve(
        self, app: str, query: str, candidates: int = CANDIDATES, top_k: int = TOP_K
    ) -> list[RankedChunk]:
        hits = self._index.search(app, query, limit=candidates)
        if not hits:
            return []
        scores = self._reranker.score(query, [hit.chunk.text for hit in hits])
        ranked = sorted(
            (
                RankedChunk(chunk=hit.chunk, rerank_score=score, hybrid_rank=rank)
                for rank, (hit, score) in enumerate(zip(hits, scores, strict=True), 1)
            ),
            key=lambda item: (-item.rerank_score, item.hybrid_rank),
        )
        return ranked[:top_k]
