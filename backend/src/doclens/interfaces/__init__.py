"""Swappable model interfaces, so local and cloud models can be exchanged."""

from doclens.interfaces.models import Embedder, Embedding, Reranker, SparseVector

__all__ = ["Embedder", "Embedding", "Reranker", "SparseVector"]
