"""ChatModel interface: one shape for every LLM provider, cloud or local.

Implementations are synchronous, like the embedder: callers that need async run
them in a worker thread. A provider never decides what to do after an error;
it raises one of the errors below and the router decides.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

Role = Literal["system", "user", "assistant"]
JsonSchema = dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass(frozen=True)
class Capabilities:
    strict_schema: bool
    """The provider constrains output to a JSON schema. Output is validated either way."""
    context_tokens: int
    paid: bool
    """A request can cost money. Paid models run only when the config allows it."""
    local: bool
    """Runs on this machine, so nothing leaves it."""


@dataclass(frozen=True)
class ChatResult:
    text: str
    model: str
    """The model that answered, as the provider reported it."""
    usage: Usage
    finish_reason: str | None = None


class ChatModel(Protocol):
    name: str
    """Unique name from the config, such as `groq-gpt-oss-120b`."""
    capabilities: Capabilities

    def generate(
        self,
        messages: Sequence[ChatMessage],
        schema: JsonSchema | None = None,
        max_tokens: int = 1024,
    ) -> ChatResult:
        """One completion. With a schema the reply should be JSON that matches it."""
        ...


class ProviderError(Exception):
    """A request failed. Messages never contain API keys."""

    retryable = False


class Retryable(ProviderError):
    """Timeouts, 5xx and overloads: worth another try after a pause."""

    retryable = True


class RateLimited(Retryable):
    def __init__(self, message: str, retry_after: float | None = None, exhausted: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.exhausted = exhausted
        """The daily quota is used up, so waiting a few seconds will not help."""


class Unavailable(ProviderError):
    """Not reachable or not configured (no key, no local server): try the next model."""
