"""Swappable model interfaces, so local and cloud models can be exchanged."""

from doclens.core.interfaces.chat import (
    Capabilities,
    ChatMessage,
    ChatModel,
    ChatResult,
    JsonSchema,
    ProviderError,
    RateLimited,
    Retryable,
    Unavailable,
    Usage,
)
from doclens.core.interfaces.models import (
    Embedder,
    Embedding,
    Reranker,
    SparseVector,
    TokenCounter,
)

__all__ = [
    "Capabilities",
    "ChatMessage",
    "ChatModel",
    "ChatResult",
    "Embedder",
    "Embedding",
    "JsonSchema",
    "ProviderError",
    "RateLimited",
    "Reranker",
    "Retryable",
    "SparseVector",
    "TokenCounter",
    "Unavailable",
    "Usage",
]
