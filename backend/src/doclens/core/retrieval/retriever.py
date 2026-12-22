"""Hybrid search for candidates, then a cross-encoder picks the best few.

The final order is the reranker's score times a weight for the chunk's audience,
so user documentation outranks text written for agents when both fit the
question about as well. The unweighted score is kept: it is the reranker's own
judgement of relevance, which later steps compare with a "not in the docs" threshold.

The question may come with other phrasings of it, in the docs' words (`core/answer/
rewrite.py`). Each is searched, the lists are fused by reciprocal rank, and a chunk's
relevance is the better of the reranker's scores against the question and against the
first phrasing. The question's own search is always kept, so its wording loses nothing.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from doclens.core.interfaces import Embedder, Reranker
from doclens.core.retrieval.index import ChunkIndex, Hit, SearchFilter
from doclens.core.schemas import Chunk

CANDIDATES = 60
RRF_K = 60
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
    def reranker(self) -> Reranker:
        """For reading a question against other short texts, such as recipes."""
        return self._reranker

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
        also: Sequence[str] = (),
    ) -> list[RankedChunk]:
        """`also`: other phrasings of `query`; the first is reranked against too."""
        also = [text for text in also if text.strip() and text != query]
        hits = self._index.search(app, query, limit=candidates, where=where)
        if also:
            lists = [
                hits,
                *(self._index.search(app, t, limit=candidates, where=where) for t in also),
            ]
            hits = _fused(lists, 2 * candidates)
        if not hits:
            return []
        texts = [hit.chunk.text for hit in hits]
        scores = self._reranker.score(query, texts)
        if also:
            scores = [
                max(a, b) for a, b in zip(scores, self._reranker.score(also[0], texts), strict=True)
            ]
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


def _fused(lists: Sequence[Sequence[Hit]], limit: int) -> list[Hit]:
    """One list from several, by reciprocal rank; ties by chunk id, so runs agree."""
    total: dict[str, float] = {}
    by_id: dict[str, Hit] = {}
    for hits in lists:
        for rank, hit in enumerate(hits, 1):
            total[hit.chunk.id] = total.get(hit.chunk.id, 0.0) + 1 / (RRF_K + rank)
            by_id.setdefault(hit.chunk.id, hit)
    order = sorted(total, key=lambda i: (-total[i], i))
    return [by_id[i] for i in order[:limit]]
