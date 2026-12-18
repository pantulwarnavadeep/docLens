"""One Qdrant collection per app, holding dense and sparse vectors per chunk."""

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from qdrant_client import QdrantClient, models

from doclens.core.interfaces import Embedder, Embedding
from doclens.core.schemas import Chunk
from doclens.core.storage.pages import Page

log = logging.getLogger(__name__)

DENSE = "dense"
SPARSE = "sparse"
UPSERT_BATCH = 64

ChunkPage = Callable[[Page], list[Chunk]]


def collection_name(app: str) -> str:
    return f"doclens_{app}"


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


@dataclass
class IndexReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    chunks_written: int = 0


class ChunkIndex:
    def __init__(self, client: QdrantClient, embedder: Embedder, index_version: str) -> None:
        """`index_version` names the embedder and chunker. Changing it re-indexes every page."""
        self._client = client
        self._embedder = embedder
        self._index_version = index_version

    def sync(self, app: str, pages: Iterable[Page], chunk_page: ChunkPage) -> IndexReport:
        """Make the collection match the pages, re-embedding only pages that changed."""
        collection = self._ensure_collection(app)
        indexed = self._indexed_pages(collection)
        report = IndexReport()
        current: set[str] = set()

        for page in pages:
            current.add(page.source_url)
            state = (page.content_hash, self._index_version)
            if indexed.get(page.source_url) == state:
                report.unchanged.append(page.source_url)
                continue
            chunks = chunk_page(page)
            # Delete first so a page that now has fewer chunks leaves none behind.
            self._delete_page(collection, page.source_url)
            self._upsert(collection, chunks)
            report.chunks_written += len(chunks)
            (report.updated if page.source_url in indexed else report.added).append(page.source_url)
            log.info("indexed %s (%d chunks)", page.source_url, len(chunks))

        for url in sorted(indexed.keys() - current):
            self._delete_page(collection, url)
            report.removed.append(url)
        return report

    def search(self, app: str, query: str, limit: int = 30) -> list[Hit]:
        """Hybrid search: dense and sparse candidates fused by reciprocal rank."""
        embedding = self._embedder.embed_query(query)
        response = self._client.query_points(
            collection_name(app),
            prefetch=[
                models.Prefetch(query=embedding.dense, using=DENSE, limit=limit),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=embedding.sparse.indices, values=embedding.sparse.values
                    ),
                    using=SPARSE,
                    limit=limit,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        return [
            Hit(chunk=Chunk.model_validate({**point.payload["chunk"]}), score=point.score)
            for point in response.points
        ]

    def _ensure_collection(self, app: str) -> str:
        name = collection_name(app)
        if self._client.collection_exists(name):
            dense = self._client.get_collection(name).config.params.vectors[DENSE]
            if dense.size != self._embedder.dimension:
                raise ValueError(
                    f"{name} holds {dense.size}-dimension vectors but the embedder makes "
                    f"{self._embedder.dimension}; delete the collection to re-index"
                )
            return name
        self._client.create_collection(
            name,
            vectors_config={
                DENSE: models.VectorParams(
                    size=self._embedder.dimension, distance=models.Distance.COSINE
                )
            },
            sparse_vectors_config={SPARSE: models.SparseVectorParams()},
        )
        self._client.create_payload_index(
            name, "chunk.source_url", field_schema=models.PayloadSchemaType.KEYWORD
        )
        return name

    def _indexed_pages(self, collection: str) -> dict[str, tuple[str, str]]:
        """(content hash, index version) for each page in the collection."""
        pages: dict[str, tuple[str, str]] = {}
        offset = None
        while True:
            points, offset = self._client.scroll(
                collection,
                limit=1000,
                offset=offset,
                with_payload=["chunk.source_url", "chunk.content_hash", "index_version"],
            )
            for point in points:
                chunk = point.payload["chunk"]
                state = (chunk["content_hash"], point.payload["index_version"])
                # A page half-written by an interrupted run has mixed states: re-index it.
                if pages.setdefault(chunk["source_url"], state) != state:
                    pages[chunk["source_url"]] = ("", "")
            if offset is None:
                return pages

    def _delete_page(self, collection: str, source_url: str) -> None:
        self._client.delete(
            collection,
            points_selector=models.Filter(
                must=[
                    models.FieldCondition(
                        key="chunk.source_url", match=models.MatchValue(value=source_url)
                    )
                ]
            ),
        )

    def _upsert(self, collection: str, chunks: list[Chunk]) -> None:
        for start in range(0, len(chunks), UPSERT_BATCH):
            batch = chunks[start : start + UPSERT_BATCH]
            embeddings = self._embedder.embed_documents([chunk.text for chunk in batch])
            self._client.upsert(
                collection,
                points=[
                    self._point(chunk, embedding)
                    for chunk, embedding in zip(batch, embeddings, strict=True)
                ],
            )

    def _point(self, chunk: Chunk, embedding: Embedding) -> models.PointStruct:
        return models.PointStruct(
            id=chunk.id,
            vector={
                DENSE: embedding.dense,
                SPARSE: models.SparseVector(
                    indices=embedding.sparse.indices, values=embedding.sparse.values
                ),
            },
            payload={"chunk": chunk.model_dump(mode="json"), "index_version": self._index_version},
        )
