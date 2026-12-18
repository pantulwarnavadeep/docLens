"""Sends a request down an ordered chain of chat models.

Per model, in order: skip it if it is paid and paid use is off, or its daily
quota is spent; wait for a free slot under its per-minute request and token
limits; send. A rate limit with a short `retry-after` is waited out; a long one,
a spent daily quota, or an error that retrying will not fix moves on to the next
model. Every request sent is counted in the ledger, failed ones included.
"""

import logging
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from doclens.core.interfaces import (
    ChatMessage,
    ChatModel,
    ChatResult,
    JsonSchema,
    ProviderError,
    RateLimited,
    Unavailable,
)
from doclens.core.llm.ledger import UsageLedger

log = logging.getLogger(__name__)

WINDOW = 60.0
CHARS_PER_TOKEN = 3.0
"""Conservative: real text runs nearer 4 characters a token, so pacing errs early."""


@dataclass(frozen=True)
class Limits:
    rpm: int | None = None
    rpd: int | None = None
    tpm: int | None = None


@dataclass(frozen=True)
class Attempt:
    model: str
    outcome: str
    """`ok`, `skipped: <why>`, or the error that ended this try."""


@dataclass(frozen=True)
class RoutedResult:
    result: ChatResult
    model: str
    """The config name of the model that answered."""
    attempts: list[Attempt]


class AllModelsFailed(ProviderError):
    def __init__(self, attempts: list[Attempt]):
        summary = "; ".join(f"{a.model}: {a.outcome}" for a in attempts) or "no models"
        super().__init__(f"every model in the chain failed ({summary})")
        self.attempts = attempts


@dataclass
class _Window:
    calls: deque[tuple[float, int]] = field(default_factory=deque)
    exhausted: bool = False


class Router:
    def __init__(
        self,
        chain: Sequence[ChatModel],
        limits: dict[str, Limits],
        ledger: UsageLedger,
        *,
        allow_paid: bool = False,
        max_wait: float = 60.0,
        max_retries: int = 3,
        backoff: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.chain = list(chain)
        self.limits = limits
        self.ledger = ledger
        self.allow_paid = allow_paid
        self.max_wait = max_wait
        self.max_retries = max_retries
        self.backoff = backoff
        self._sleep = sleep
        self._clock = clock
        self._windows: dict[str, _Window] = {m.name: _Window() for m in self.chain}

    def generate(
        self,
        messages: Sequence[ChatMessage],
        schema: JsonSchema | None = None,
        max_tokens: int = 1024,
    ) -> RoutedResult:
        attempts: list[Attempt] = []
        estimate = sum(len(m.content) for m in messages) / CHARS_PER_TOKEN + max_tokens
        for model in self.chain:
            skip = self._skip_reason(model, estimate)
            if skip:
                attempts.append(Attempt(model.name, f"skipped: {skip}"))
                continue
            for retry in range(self.max_retries + 1):
                self._pace(model.name, estimate)
                try:
                    result = model.generate(messages, schema, max_tokens)
                except Unavailable as error:
                    attempts.append(Attempt(model.name, f"unavailable: {error}"))
                    break
                except RateLimited as error:
                    self._count(model.name, int(estimate), 0)
                    attempts.append(Attempt(model.name, f"rate limited: {error}"))
                    if error.exhausted:
                        self._windows[model.name].exhausted = True
                        break
                    wait = error.retry_after or self.backoff * 2**retry
                    if wait > self.max_wait or retry == self.max_retries:
                        break
                    log.info("%s rate limited; waiting %.1f s", model.name, wait)
                    self._sleep(wait)
                    continue
                except ProviderError as error:
                    self._count(model.name, int(estimate), 0)
                    attempts.append(Attempt(model.name, f"error: {error}"))
                    if not error.retryable or retry == self.max_retries:
                        break
                    self._sleep(self.backoff * 2**retry)
                    continue
                self._count(model.name, result.usage.prompt_tokens, result.usage.completion_tokens)
                attempts.append(Attempt(model.name, "ok"))
                return RoutedResult(result, model.name, attempts)
        raise AllModelsFailed(attempts)

    def _skip_reason(self, model: ChatModel, estimate: float) -> str | None:
        if model.capabilities.paid and not self.allow_paid:
            return "paid model and allow_paid is off"
        if self._windows[model.name].exhausted:
            return "daily quota used up"
        limits = self.limits.get(model.name, Limits())
        if limits.rpd is not None and self.ledger.requests_today(model.name) >= limits.rpd:
            return f"daily limit of {limits.rpd} requests reached"
        if limits.tpm is not None and estimate > limits.tpm:
            return f"request of about {int(estimate)} tokens is over its {limits.tpm} TPM"
        return None

    def _pace(self, name: str, estimate: float) -> None:
        """Sleep until one more request of this size fits in the last minute's budget."""
        limits = self.limits.get(name, Limits())
        calls = self._windows[name].calls
        while True:
            now = self._clock()
            while calls and now - calls[0][0] >= WINDOW:
                calls.popleft()
            over_rpm = limits.rpm is not None and len(calls) >= limits.rpm
            used = sum(tokens for _, tokens in calls)
            over_tpm = limits.tpm is not None and calls and used + estimate > limits.tpm
            if not (over_rpm or over_tpm):
                return
            wait = WINDOW - (now - calls[0][0]) + 0.05
            log.info("%s: pacing %.1f s to stay under its per-minute limits", name, wait)
            self._sleep(wait)

    def _count(self, name: str, prompt_tokens: int, completion_tokens: int) -> None:
        self._windows[name].calls.append((self._clock(), prompt_tokens + completion_tokens))
        self.ledger.record(name, prompt_tokens, completion_tokens)
