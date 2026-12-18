"""Indexing and hybrid retrieval against Qdrant's in-memory mode, with stand-in models."""

import re
import uuid
import zlib
from collections import Counter

import pytest
from qdrant_client import QdrantClient

from doclens.core.interfaces import Embedding, SparseVector
from doclens.core.retrieval.index import ChunkIndex, collection_name
from doclens.core.retrieval.retriever import Retriever
from doclens.core.schemas import Chunk
from doclens.core.storage.pages import Page

APP = "demo"
DIMENSION = 8


def token_id(word: str) -> int:
    return zlib.crc32(word.encode())


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class KeywordEmbedder:
    """Sparse vectors carry exact words. Dense vectors only know topics:
    "theme" and "colours" share one direction, and "unrelated" sits close to it."""

    name = "keyword-v1"
    dimension = DIMENSION

    def __init__(self):
        self.documents_embedded = 0

    def embed_documents(self, texts):
        self.documents_embedded += len(texts)
        return [self._embed(text) for text in texts]

    def embed_query(self, text):
        return self._embed(text)

    def _embed(self, text):
        counts = Counter(words(text))
        dense = [1.0, 0.0]
        if counts.keys() & {"theme", "colours"}:
            dense = [0.0, 1.0]
        elif "unrelated" in counts:
            dense = [0.2, 1.0]
        dense += [0.0] * (DIMENSION - 2)
        ids = sorted({token_id(word): count for word, count in counts.items()}.items())
        return Embedding(
            dense=dense,
            sparse=SparseVector(indices=[i for i, _ in ids], values=[float(c) for _, c in ids]),
        )


class OverlapReranker:
    name = "overlap"

    def score(self, query, documents):
        wanted = set(words(query))
        return [float(len(wanted & set(words(document)))) for document in documents]


def page(name: str, *paragraphs: str, digest: str = "a") -> Page:
    return Page(
        app=APP,
        source_url=f"https://docs.test/en/{name}",
        title=name,
        markdown="\n\n".join([f"# {name}", *paragraphs]),
        content_hash=digest * 64,
        version="1.0",
        fetched_at="2026-12-18T00:00:00+00:00",
    )


def one_chunk_per_paragraph(page: Page) -> list[Chunk]:
    return [
        Chunk(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{page.source_url}|{i}")),
            app=page.app,
            version=page.version,
            source_url=page.source_url,
            breadcrumb=[page.title],
            text=text,
            content_hash=page.content_hash,
        )
        for i, text in enumerate(page.markdown.split("\n\n")[1:])
    ]


@pytest.fixture
def client():
    client = QdrantClient(":memory:")
    yield client
    client.close()


@pytest.fixture
def embedder():
    return KeywordEmbedder()


def make_index(client, embedder, version="v1"):
    return ChunkIndex(client, embedder, index_version=version)


def urls(chunks) -> list[str]:
    return [str(item.chunk.source_url) for item in chunks]


def stored_texts(client) -> list[str]:
    points, _ = client.scroll(collection_name(APP), limit=100, with_payload=True)
    return sorted(point.payload["chunk"]["text"] for point in points)


def test_sync_indexes_pages_once(client, embedder):
    index = make_index(client, embedder)
    pages = [page("a", "alpha one", "alpha two"), page("b", "beta")]
    first = index.sync(APP, pages, one_chunk_per_paragraph)
    assert (len(first.added), first.chunks_written) == (2, 3)

    second = index.sync(APP, pages, one_chunk_per_paragraph)
    assert len(second.unchanged) == 2 and second.chunks_written == 0
    assert embedder.documents_embedded == 3


def test_changed_page_is_replaced_without_leftovers(client, embedder):
    index = make_index(client, embedder)
    index.sync(APP, [page("a", "old one", "old two", "old three")], one_chunk_per_paragraph)
    report = index.sync(APP, [page("a", "new one", digest="b")], one_chunk_per_paragraph)
    assert report.updated == ["https://docs.test/en/a"]
    assert stored_texts(client) == ["new one"]


def test_removed_page_is_deleted(client, embedder):
    index = make_index(client, embedder)
    index.sync(APP, [page("a", "alpha"), page("b", "beta")], one_chunk_per_paragraph)
    report = index.sync(APP, [page("a", "alpha")], one_chunk_per_paragraph)
    assert report.removed == ["https://docs.test/en/b"]
    assert stored_texts(client) == ["alpha"]


def test_new_index_version_reindexes_everything(client, embedder):
    pages = [page("a", "alpha")]
    make_index(client, embedder, "v1").sync(APP, pages, one_chunk_per_paragraph)
    report = make_index(client, embedder, "v2").sync(APP, pages, one_chunk_per_paragraph)
    assert report.updated == ["https://docs.test/en/a"]


def test_embedder_with_other_dimension_is_refused(client, embedder):
    make_index(client, embedder).sync(APP, [page("a", "alpha")], one_chunk_per_paragraph)
    embedder.dimension = DIMENSION * 2
    with pytest.raises(ValueError, match="dimension"):
        make_index(client, embedder).sync(APP, [], one_chunk_per_paragraph)


def test_search_returns_provenance(client, embedder):
    index = make_index(client, embedder)
    index.sync(APP, [page("a", "alpha settings")], one_chunk_per_paragraph)
    [hit] = index.search(APP, "settings")
    assert hit.chunk.app == APP and hit.chunk.version == "1.0"
    assert str(hit.chunk.source_url) == "https://docs.test/en/a"


def test_hybrid_search_uses_both_dense_and_sparse(client, embedder):
    """Each page below is reachable by only one half of the search.

    Dense alone ranks the keyword page last, behind ten near-topic fillers.
    Sparse alone misses the topic page, which shares no word with the query.
    """
    index = make_index(client, embedder)
    filler = [page(f"f{i}", f"unrelated text {i}") for i in range(10)]
    keyword = page("keyword", "set CLAUDE_CODE_SANDBOX to enable it")
    topic = page("topic", "a page about colours")
    index.sync(APP, [*filler, keyword, topic], one_chunk_per_paragraph)

    found = urls(Retriever(index, OverlapReranker()).retrieve(APP, "theme claude_code_sandbox", 3))
    assert "https://docs.test/en/keyword" in found  # sparse only
    assert "https://docs.test/en/topic" in found  # dense only


def test_reranker_decides_the_final_order_and_cutoff(client, embedder):
    index = make_index(client, embedder)
    pages = [page(f"p{i}", " ".join(["open", "settings", "panel"][: i % 3 + 1])) for i in range(9)]
    index.sync(APP, pages, one_chunk_per_paragraph)
    ranked = Retriever(index, OverlapReranker()).retrieve(
        APP, "open settings panel", candidates=9, top_k=3
    )
    assert len(ranked) == 3
    assert all(item.rerank_score == 3.0 for item in ranked)


def test_empty_collection_returns_nothing(client, embedder):
    index = make_index(client, embedder)
    index.sync(APP, [], one_chunk_per_paragraph)
    assert Retriever(index, OverlapReranker()).retrieve(APP, "anything") == []
