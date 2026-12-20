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
QUOTA_RECHECK = 3600.0
"""Seconds to skip a model whose daily quota is spent, if the provider does not say."""
CHARS_PER_TOKEN = 3.3
"""A little under the 3.57 measured on the largest FableCut guide prompt, so pacing errs
early. At 3.0, 11 of 49 guide questions looked too big for 8,000 TPM and were never sent."""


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
    waited: float = 0.0
    """Seconds spent pacing, waiting out rate limits and backing off."""
    inference: float = 0.0
    """Seconds inside model calls, failed ones included; no waiting."""


class AllModelsFailed(ProviderError):
    def __init__(
        self,
        attempts: list[Attempt],
        waited: float = 0.0,
        inference: float = 0.0,
        quota_spent: bool = False,
        transient: bool = False,
        retry_in: float | None = None,
    ):
        summary = "; ".join(f"{a.model}: {a.outcome}" for a in attempts) or "no models"
        super().__init__(f"every model in the chain failed ({summary})")
        self.attempts = attempts
        self.waited = waited
        self.inference = inference
        self.quota_spent = quota_spent
        """A model was out of its daily quota, so trying again later may work."""
        self.transient = transient or quota_spent
        """Quota, rate limit, network, server or key trouble: not about this request."""
        self.retry_in = retry_in
        """Seconds until the first rate-limited model said to try again, if one did."""


@dataclass
class _Window:
    calls: deque[tuple[float, int]] = field(default_factory=deque)
    exhausted_until: float | None = None
    """Daily quota spent: skip the model until this clock time."""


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
        waited = inference = 0.0
        quota_spent = transient = False
        retry_ins: list[float] = []

        def wait(seconds: float) -> None:
            nonlocal waited
            waited += seconds
            self._sleep(seconds)

        for model in self.chain:
            skip = self._skip_reason(model, estimate)
            if skip:
                attempts.append(Attempt(model.name, f"skipped: {skip}"))
                quota_spent = quota_spent or skip.startswith("daily")
                until = self._windows[model.name].exhausted_until
                if until is not None and until > self._clock():
                    retry_ins.append(until - self._clock())
                continue
            for retry in range(self.max_retries + 1):
                waited += self._pace(model.name, estimate)
                started = self._clock()
                try:
                    try:
                        result = model.generate(messages, schema, max_tokens)
                    finally:
                        inference += self._clock() - started
                except Unavailable as error:
                    attempts.append(Attempt(model.name, f"unavailable: {error}"))
                    transient = True
                    break
                except RateLimited as error:
                    self._count(model.name, int(estimate), 0)
                    attempts.append(Attempt(model.name, f"rate limited: {error}"))
                    can_wait = error.retry_after is not None and error.retry_after <= self.max_wait
                    if error.exhausted and not (can_wait and retry < self.max_retries):
                        until = self._clock() + (error.retry_after or QUOTA_RECHECK)
                        self._windows[model.name].exhausted_until = until
                        quota_spent = True
                        if error.retry_after is not None:
                            retry_ins.append(error.retry_after)
                        break  # makes the failure transient too
                    wait_for = error.retry_after or self.backoff * 2**retry
                    if wait_for > self.max_wait or retry == self.max_retries:
                        transient = True
                        if error.retry_after is not None:
                            retry_ins.append(error.retry_after)
                        break
                    log.info("%s rate limited; waiting %.1f s", model.name, wait_for)
                    wait(wait_for)
                    continue
                except ProviderError as error:
                    self._count(model.name, int(estimate), 0)
                    attempts.append(Attempt(model.name, f"error: {error}"))
                    if not error.retryable or retry == self.max_retries:
                        # What ended the attempt decides, not a limit waited out before it.
                        transient = transient or error.retryable
                        break
                    wait(self.backoff * 2**retry)
                    continue
                self._count(model.name, result.usage.prompt_tokens, result.usage.completion_tokens)
                attempts.append(Attempt(model.name, "ok"))
                return RoutedResult(result, model.name, attempts, waited, inference)
        raise AllModelsFailed(
            attempts, waited, inference, quota_spent, transient, min(retry_ins, default=None)
        )

    def _skip_reason(self, model: ChatModel, estimate: float) -> str | None:
        if model.capabilities.paid and not self.allow_paid:
            return "paid model and allow_paid is off"
        until = self._windows[model.name].exhausted_until
        if until is not None and self._clock() < until:
            return "daily quota used up"
        limits = self.limits.get(model.name, Limits())
        if limits.rpd is not None and self.ledger.requests_today(model.name) >= limits.rpd:
            return f"daily limit of {limits.rpd} requests reached"
        if limits.tpm is not None and estimate > limits.tpm:
            return f"request of about {int(estimate)} tokens is over its {limits.tpm} TPM"
        return None

    def _pace(self, name: str, estimate: float) -> float:
        """Sleep until one more request of this size fits in the last minute's budget;
        return the seconds slept."""
        limits = self.limits.get(name, Limits())
        calls = self._windows[name].calls
        slept = 0.0
        while True:
            now = self._clock()
            while calls and now - calls[0][0] >= WINDOW:
                calls.popleft()
            over_rpm = limits.rpm is not None and len(calls) >= limits.rpm
            used = sum(tokens for _, tokens in calls)
            over_tpm = limits.tpm is not None and calls and used + estimate > limits.tpm
            if not (over_rpm or over_tpm):
                return slept
            wait = WINDOW - (now - calls[0][0]) + 0.05
            log.info("%s: pacing %.1f s to stay under its per-minute limits", name, wait)
            self._sleep(wait)
            slept += wait

    def _count(self, name: str, prompt_tokens: int, completion_tokens: int) -> None:
        self._windows[name].calls.append((self._clock(), prompt_tokens + completion_tokens))
        self.ledger.record(name, prompt_tokens, completion_tokens)
