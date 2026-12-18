"""Groq/OpenRouter and Ollama adapters against mocked HTTP: request shape and error mapping."""

import json

import httpx
import pytest

from doclens.core.interfaces import (
    Capabilities,
    ChatMessage,
    ProviderError,
    RateLimited,
    Retryable,
    Unavailable,
)
from doclens.providers.cloud.openai_compat import OpenAICompatChat
from doclens.providers.local.ollama import OllamaChat

KEY = "gsk_test_secret_value_123"
SCHEMA = {
    "type": "object",
    "properties": {"a": {"type": "string"}},
    "required": ["a"],
    "additionalProperties": False,
}
MESSAGES = [ChatMessage("system", "be brief"), ChatMessage("user", "hi")]
OK = {
    "model": "openai/gpt-oss-120b",
    "choices": [{"message": {"content": '{"a":"x"}'}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 12, "completion_tokens": 3},
}


def cloud(handler, strict=True, options=None):
    seen: list[httpx.Request] = []

    def record(request):
        seen.append(request)
        return handler(request)

    model = OpenAICompatChat(
        "groq-test",
        base_url="https://api.example.test/v1",
        model="openai/gpt-oss-120b",
        api_key=KEY,
        key_env="GROQ_API_KEY",
        capabilities=Capabilities(strict, 131072, paid=False, local=False),
        options=options,
        client=httpx.Client(transport=httpx.MockTransport(record)),
    )
    return model, seen


def test_strict_schema_goes_in_response_format():
    model, seen = cloud(lambda r: httpx.Response(200, json=OK), options={"reasoning_effort": "low"})
    result = model.generate(MESSAGES, SCHEMA, max_tokens=50)
    body = json.loads(seen[0].content)
    assert seen[0].url == "https://api.example.test/v1/chat/completions"
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"
    assert body["response_format"]["json_schema"] == {
        "name": "reply",
        "strict": True,
        "schema": SCHEMA,
    }
    assert body["reasoning_effort"] == "low"
    assert body["max_tokens"] == 50
    assert result.text == '{"a":"x"}'
    assert result.usage.total == 15


def test_without_strict_support_the_schema_is_asked_for_in_words():
    model, seen = cloud(lambda r: httpx.Response(200, json=OK), strict=False)
    model.generate(MESSAGES, SCHEMA)
    body = json.loads(seen[0].content)
    assert "response_format" not in body
    assert body["messages"][-1]["role"] == "system"
    assert '"additionalProperties":false' in body["messages"][-1]["content"]


def test_429_carries_retry_after():
    model, _ = cloud(
        lambda r: httpx.Response(
            429,
            headers={"retry-after": "7", "x-ratelimit-remaining-requests": "40"},
            json={"error": {"message": "Rate limit reached on tokens per minute (TPM)"}},
        )
    )
    with pytest.raises(RateLimited) as info:
        model.generate(MESSAGES)
    assert info.value.retry_after == 7.0
    assert not info.value.exhausted


@pytest.mark.parametrize(
    ("message", "headers"),
    [
        ("Rate limit reached on requests per day (RPD)", {}),
        ("Rate limit exceeded: free-models-per-day", {}),
        ("Rate limit reached", {"x-ratelimit-remaining-requests": "0"}),
    ],
)
def test_429_for_a_daily_cap_is_exhausted(message, headers):
    model, _ = cloud(
        lambda r: httpx.Response(429, headers=headers, json={"error": {"message": message}})
    )
    with pytest.raises(RateLimited) as info:
        model.generate(MESSAGES)
    assert info.value.exhausted


def test_auth_failure_names_the_variable_never_the_key():
    model, _ = cloud(
        lambda r: httpx.Response(401, json={"error": {"message": f"Invalid API Key {KEY}"}})
    )
    with pytest.raises(Unavailable) as info:
        model.generate(MESSAGES)
    assert "GROQ_API_KEY" in str(info.value)
    assert KEY not in str(info.value)
    assert "[redacted]" in str(info.value)


def test_payment_required_is_not_retried():
    model, _ = cloud(lambda r: httpx.Response(402, json={"error": {"message": "no credits"}}))
    with pytest.raises(Unavailable):
        model.generate(MESSAGES)


def test_error_inside_a_200_body_is_retryable():
    model, _ = cloud(lambda r: httpx.Response(200, json={"error": {"message": "provider died"}}))
    with pytest.raises(Retryable):
        model.generate(MESSAGES)


def test_server_error_is_retryable_and_bad_request_is_not():
    model, _ = cloud(lambda r: httpx.Response(503, text="overloaded"))
    with pytest.raises(Retryable):
        model.generate(MESSAGES)
    model, _ = cloud(lambda r: httpx.Response(400, json={"error": {"message": "bad"}}))
    with pytest.raises(ProviderError) as info:
        model.generate(MESSAGES)
    assert not info.value.retryable


def test_timeout_is_retryable_and_hides_the_request():
    def boom(request):
        raise httpx.ReadTimeout("slow", request=request)

    model, _ = cloud(boom)
    with pytest.raises(Retryable) as info:
        model.generate(MESSAGES)
    assert KEY not in str(info.value)


def ollama(handler):
    seen: list[httpx.Request] = []

    def record(request):
        seen.append(request)
        return handler(request)

    model = OllamaChat(
        "ollama-test",
        model="qwen3:8b",
        client=httpx.Client(transport=httpx.MockTransport(record)),
    )
    return model, seen


def test_ollama_sends_the_schema_as_format():
    reply = {
        "model": "qwen3:8b",
        "message": {"role": "assistant", "content": '{"a":"x"}'},
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 20,
        "eval_count": 4,
    }
    model, seen = ollama(lambda r: httpx.Response(200, json=reply))
    result = model.generate(MESSAGES, SCHEMA, max_tokens=64)
    body = json.loads(seen[0].content)
    assert seen[0].url == "http://127.0.0.1:11434/api/chat"
    assert body["format"] == SCHEMA
    assert body["stream"] is False
    assert body["options"]["num_predict"] == 64
    assert result.usage.total == 24
    assert model.capabilities.local and not model.capabilities.paid


def test_ollama_not_running_is_unavailable():
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    model, _ = ollama(refuse)
    with pytest.raises(Unavailable):
        model.generate(MESSAGES)


def test_ollama_missing_model_is_unavailable():
    model, _ = ollama(lambda r: httpx.Response(404, json={"error": "model 'qwen3:8b' not found"}))
    with pytest.raises(Unavailable):
        model.generate(MESSAGES)
