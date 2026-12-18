"""Local BAAI models: bge-m3 (dense + sparse) and bge-reranker-v2-m3.

Needs the `ml` extra. Models are downloaded at pinned revisions into the cache
directory on first use.
"""

from collections.abc import Sequence
from pathlib import Path

from doclens.core.interfaces import Embedding, SparseVector

BGE_M3 = ("BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181")
BGE_RERANKER = ("BAAI/bge-reranker-v2-m3", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e")
QUERY_MAX_TOKENS = 512
# Chunks are at most 800 tokens; the reranker also needs room for the query.
DOCUMENT_MAX_TOKENS = 1024


def _download(repo: tuple[str, str], cache_dir: Path) -> str:
    from huggingface_hub import snapshot_download

    name, revision = repo
    # Skip the ONNX copy of the weights (2.3 GB) and the README's images.
    return snapshot_download(
        name,
        revision=revision,
        cache_dir=cache_dir,
        ignore_patterns=["onnx/*", "imgs/*", "assets/*", "*.jpg", "*.png", "*.webp"],
    )


def _device() -> tuple[str, bool]:
    """The device to run on, and whether half precision is safe there."""
    import torch

    return ("cuda:0", True) if torch.cuda.is_available() else ("cpu", False)


class BgeM3Embedder:
    dimension = 1024

    def __init__(self, cache_dir: Path, batch_size: int = 16) -> None:
        from FlagEmbedding import BGEM3FlagModel

        device, fp16 = _device()
        self.name = f"bge-m3@{BGE_M3[1][:7]}"
        self._batch_size = batch_size
        self._model = BGEM3FlagModel(
            _download(BGE_M3, cache_dir),
            use_fp16=fp16,
            devices=device,
            return_dense=True,
            return_sparse=True,
        )

    def embed_documents(self, texts: Sequence[str]) -> list[Embedding]:
        output = self._model.encode_corpus(
            list(texts),
            batch_size=self._batch_size,
            max_length=DOCUMENT_MAX_TOKENS,
            return_dense=True,
            return_sparse=True,
        )
        return [
            _embedding(dense, weights)
            for dense, weights in zip(output["dense_vecs"], output["lexical_weights"], strict=True)
        ]

    def embed_query(self, text: str) -> Embedding:
        output = self._model.encode_queries(
            [text], max_length=QUERY_MAX_TOKENS, return_dense=True, return_sparse=True
        )
        return _embedding(output["dense_vecs"][0], output["lexical_weights"][0])


def _embedding(dense, weights: dict[str, float]) -> Embedding:
    ids = sorted((int(token), float(weight)) for token, weight in weights.items())
    return Embedding(
        dense=[float(value) for value in dense],
        sparse=SparseVector(indices=[i for i, _ in ids], values=[w for _, w in ids]),
    )


class BgeReranker:
    def __init__(self, cache_dir: Path, batch_size: int = 8) -> None:
        from FlagEmbedding import FlagReranker

        device, fp16 = _device()
        self.name = f"bge-reranker-v2-m3@{BGE_RERANKER[1][:7]}"
        self._model = FlagReranker(
            _download(BGE_RERANKER, cache_dir),
            use_fp16=fp16,
            devices=device,
            batch_size=batch_size,
            max_length=DOCUMENT_MAX_TOKENS,
            normalize=True,  # scores from 0 to 1
        )

    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        if not documents:
            return []
        scores = self._model.compute_score([(query, document) for document in documents])
        if isinstance(scores, float):  # FlagEmbedding unwraps a single pair
            scores = [scores]
        return [float(score) for score in scores]
