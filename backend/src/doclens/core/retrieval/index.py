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
FILTER_FIELDS = ("chunk.source_url", "chunk.version", "chunk.audience", "chunk.ui_area")
"""Payload fields with a keyword index, so filters on them stay fast."""

ChunkPage = Callable[[Page], list[Chunk]]


def collection_name(app: str) -> str:
    return f"doclens_{app}"


@dataclass(frozen=True)
class SearchFilter:
    """Only chunks that match every field given. Several values in one field mean any of them."""

    versions: tuple[str, ...] = ()
    """Versions in which the chunk's content first appeared."""
    audiences: tuple[str, ...] = ()
    ui_areas: tuple[str, ...] = ()

    def to_qdrant(self) -> models.Filter | None:
        conditions = [
            models.FieldCondition(key=key, match=models.MatchAny(any=list(values)))
            for key, values in (
                ("chunk.version", self.versions),
                ("chunk.audience", self.audiences),
                ("chunk.ui_area", self.ui_areas),
            )
            if values
        ]
        return models.Filter(must=conditions) if conditions else None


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
        self._embedder = self.embedder = embedder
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

    def search(
        self, app: str, query: str, limit: int = 60, where: SearchFilter | None = None
    ) -> list[Hit]:
        """Hybrid search: dense and sparse candidates fused by reciprocal rank.

        Each side fetches twice `limit` and every fused point is returned, then
        sorted by score and chunk id before the cut. Qdrant returns points of equal
        fused score in no fixed order, so cutting its list directly made the last
        candidates differ from run to run.
        """
        embedding = self._embedder.embed_query(query)
        condition = where.to_qdrant() if where else None
        depth = 2 * limit
        response = self._client.query_points(
            collection_name(app),
            prefetch=[
                models.Prefetch(query=embedding.dense, using=DENSE, limit=depth, filter=condition),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=embedding.sparse.indices, values=embedding.sparse.values
                    ),
                    using=SPARSE,
                    limit=depth,
                    filter=condition,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            query_filter=condition,
            limit=2 * depth,  # the whole union of both sides
            with_payload=True,
        )
        hits = [
            Hit(chunk=Chunk.model_validate({**point.payload["chunk"]}), score=point.score)
            for point in response.points
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.id))
        return hits[:limit]

    def _ensure_collection(self, app: str) -> str:
        name = collection_name(app)
        if self._client.collection_exists(name):
            dense = self._client.get_collection(name).config.params.vectors[DENSE]
            if dense.size != self._embedder.dimension:
                raise ValueError(
                    f"{name} holds {dense.size}-dimension vectors but the embedder makes "
                    f"{self._embedder.dimension}; delete the collection to re-index"
                )
            self._index_fields(name)  # collections made before D3 lack the newer indexes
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
        self._index_fields(name)
        return name

    def _index_fields(self, name: str) -> None:
        schema = self._client.get_collection(name).payload_schema
        for field_name in FILTER_FIELDS:
            if field_name not in schema:
                self._client.create_payload_index(
                    name, field_name, field_schema=models.PayloadSchemaType.KEYWORD
                )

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
