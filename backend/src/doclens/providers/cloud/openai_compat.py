"""Chat models behind an OpenAI-compatible `/chat/completions` endpoint (Groq, OpenRouter).

The adapter maps HTTP outcomes onto the core errors and leaves every decision
about waiting or falling back to the router. The API key goes only into the
Authorization header and is scrubbed from any text that could reach a log.
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from doclens.core.interfaces import (
    Capabilities,
    ChatMessage,
    ChatResult,
    JsonSchema,
    ProviderError,
    RateLimited,
    Retryable,
    Unavailable,
    Usage,
)

_DAILY = re.compile(r"per[ -]day|\bRPD\b|\bTPD\b|daily", re.IGNORECASE)
TIMEOUT = httpx.Timeout(120.0, connect=10.0)


def schema_instruction(schema: JsonSchema) -> str:
    return (
        "Reply with one JSON object and nothing else. It must match this JSON schema:\n"
        + json.dumps(schema, separators=(",", ":"))
    )


class OpenAICompatChat:
    def __init__(
        self,
        name: str,
        *,
        base_url: str,
        model: str,
        api_key: str,
        key_env: str,
        capabilities: Capabilities,
        options: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        temperature: float = 0.2,
        client: httpx.Client | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.capabilities = capabilities
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key = api_key
        self._key_env = key_env
        self._options = dict(options or {})
        self._headers = {**(headers or {}), "Authorization": f"Bearer {api_key}"}
        self._temperature = temperature
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def generate(
        self,
        messages: Sequence[ChatMessage],
        schema: JsonSchema | None = None,
        max_tokens: int = 1024,
    ) -> ChatResult:
        body = self._body(messages, schema, max_tokens)
        try:
            response = self._client.post(self._url, json=body, headers=self._headers)
        except httpx.TimeoutException as error:
            raise Retryable(f"{self.name}: timed out ({type(error).__name__})") from None
        except httpx.TransportError as error:
            raise Retryable(f"{self.name}: network error ({type(error).__name__})") from None
        return self._result(response)

    def _body(
        self, messages: Sequence[ChatMessage], schema: JsonSchema | None, max_tokens: int
    ) -> dict[str, Any]:
        wire = [{"role": m.role, "content": m.content} for m in messages]
        body: dict[str, Any] = {
            "model": self.model,
            "messages": wire,
            "temperature": self._temperature,
            "max_tokens": max_tokens,
            **self._options,
        }
        if schema is not None and self.capabilities.strict_schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": schema},
            }
        elif schema is not None:
            # No constrained decoding here: ask in words, validate in code.
            wire.append({"role": "system", "content": schema_instruction(schema)})
        return body

    def _result(self, response: httpx.Response) -> ChatResult:
        try:
            data = response.json()
        except ValueError:
            data = {}
        error = data.get("error") if isinstance(data, dict) else None
        status = response.status_code
        if status == 200 and not error:
            return self._parse(data)
        message = self._redact(_error_message(error) or response.text[:300])
        where = f"{self.name}: HTTP {status}: {message}"
        if status == 429:
            exhausted = bool(_DAILY.search(message)) or _remaining_zero(response)
            raise RateLimited(where, _retry_after(response), exhausted)
        if status in (401, 403):
            raise Unavailable(f"{self.name}: not authorised; check {self._key_env} ({message})")
        if status == 402:
            raise Unavailable(f"{self.name}: payment required; not retried ({message})")
        if status in (404, 413):
            raise ProviderError(where)
        if status == 200 or status == 408 or status >= 500:
            raise Retryable(where)
        raise ProviderError(where)

    def _parse(self, data: dict[str, Any]) -> ChatResult:
        try:
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
        except (KeyError, IndexError, TypeError, AttributeError):
            raise Retryable(f"{self.name}: reply had no message") from None
        usage = data.get("usage") or {}
        return ChatResult(
            text=text,
            model=str(data.get("model") or self.model),
            usage=Usage(
                int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
            ),
            finish_reason=choice.get("finish_reason"),
        )

    def _redact(self, text: str) -> str:
        return text.replace(self._key, "[redacted]") if self._key else text


def _error_message(error: Any) -> str:
    if isinstance(error, dict):
        return str(error.get("message") or error.get("code") or "")
    return str(error or "")


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def _remaining_zero(response: httpx.Response) -> bool:
    """Groq names its daily request count `x-ratelimit-remaining-requests`."""
    return response.headers.get("x-ratelimit-remaining-requests") == "0"
