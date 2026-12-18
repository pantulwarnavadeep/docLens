"""Local chat model through Ollama's native `/api/chat` (checked against Ollama v0.40.24 docs).

`format` takes a JSON schema, so output is constrained when a schema is given.
Nothing sent here leaves the machine.
"""

from collections.abc import Sequence
from typing import Any

import httpx

from doclens.core.interfaces import (
    Capabilities,
    ChatMessage,
    ChatResult,
    JsonSchema,
    ProviderError,
    Retryable,
    Unavailable,
    Usage,
)

TIMEOUT = httpx.Timeout(300.0, connect=5.0)


class OllamaChat:
    def __init__(
        self,
        name: str,
        *,
        model: str,
        base_url: str = "http://127.0.0.1:11434",
        context_tokens: int = 8192,
        temperature: float = 0.2,
        keep_alive: str = "5m",
        client: httpx.Client | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.capabilities = Capabilities(
            strict_schema=True, context_tokens=context_tokens, paid=False, local=True
        )
        self._url = base_url.rstrip("/") + "/api/chat"
        self._temperature = temperature
        self._keep_alive = keep_alive
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def generate(
        self,
        messages: Sequence[ChatMessage],
        schema: JsonSchema | None = None,
        max_tokens: int = 1024,
    ) -> ChatResult:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "think": False,
            "keep_alive": self._keep_alive,
            "options": {
                "temperature": self._temperature,
                "num_ctx": self.capabilities.context_tokens,
                "num_predict": max_tokens,
            },
        }
        if schema is not None:
            body["format"] = schema
        try:
            response = self._client.post(self._url, json=body)
        except httpx.ConnectError:
            raise Unavailable(f"{self.name}: Ollama is not running at {self._url}") from None
        except httpx.TimeoutException:
            raise Retryable(f"{self.name}: timed out") from None
        except httpx.TransportError as error:
            raise Retryable(f"{self.name}: {type(error).__name__}") from None
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code != 200 or "error" in data:
            message = str(data.get("error") or response.text[:300])
            if response.status_code == 404 or "not found" in message.lower():
                raise Unavailable(f"{self.name}: model {self.model} is not pulled ({message})")
            if response.status_code >= 500:
                raise Retryable(f"{self.name}: HTTP {response.status_code}: {message}")
            raise ProviderError(f"{self.name}: HTTP {response.status_code}: {message}")
        message = data.get("message") or {}
        return ChatResult(
            text=str(message.get("content") or ""),
            model=str(data.get("model") or self.model),
            usage=Usage(int(data.get("prompt_eval_count") or 0), int(data.get("eval_count") or 0)),
            finish_reason=data.get("done_reason"),
        )
