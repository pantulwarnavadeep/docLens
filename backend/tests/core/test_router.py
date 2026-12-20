"""Router: fallback order, rate-limit waits, daily caps, pacing and the paid guard."""

import pytest

from doclens.core.interfaces import (
    Capabilities,
    ChatMessage,
    ChatResult,
    ProviderError,
    RateLimited,
    Retryable,
    Unavailable,
    Usage,
)
from doclens.core.llm.ledger import UsageLedger
from doclens.core.llm.router import AllModelsFailed, Limits, Router

FREE = Capabilities(strict_schema=True, context_tokens=8192, paid=False, local=False)
PAID = Capabilities(strict_schema=True, context_tokens=8192, paid=True, local=False)
MESSAGES = [ChatMessage("user", "hello")]


class FakeModel:
    def __init__(self, name, outcomes, capabilities=FREE):
        self.name = name
        self.capabilities = capabilities
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate(self, messages, schema=None, max_tokens=1024):
        self.calls += 1
        outcome = self.outcomes.pop(0) if self.outcomes else "ok"
        if isinstance(outcome, Exception):
            raise outcome
        return ChatResult(f"{self.name} says {outcome}", self.name, Usage(10, 5))


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def router(chain, limits=None, **kwargs):
    time = FakeTime()
    r = Router(
        chain,
        limits or {},
        UsageLedger(":memory:"),
        sleep=time.sleep,
        clock=time.clock,
        **kwargs,
    )
    return r, time


def test_first_model_answers():
    a, b = FakeModel("a", ["ok"]), FakeModel("b", [])
    r, _ = router([a, b])
    routed = r.generate(MESSAGES)
    assert routed.model == "a"
    assert routed.result.text == "a says ok"
    assert b.calls == 0
    assert r.ledger.requests_today("a") == 1


def test_short_retry_after_is_waited_out_on_the_same_model():
    a = FakeModel("a", [RateLimited("429", retry_after=2.0), "ok"])
    r, time = router([a])
    routed = r.generate(MESSAGES)
    assert routed.model == "a"
    assert time.sleeps == [2.0]
    assert [x.outcome.split(":")[0] for x in routed.attempts] == ["rate limited", "ok"]


def test_long_retry_after_moves_to_the_next_model():
    a = FakeModel("a", [RateLimited("429", retry_after=600.0)])
    b = FakeModel("b", ["ok"])
    r, time = router([a, b], max_wait=60)
    assert r.generate(MESSAGES).model == "b"
    assert time.sleeps == []


def test_exhausted_daily_quota_is_remembered_for_the_run():
    a = FakeModel("a", [RateLimited("per day", exhausted=True)])
    b = FakeModel("b", ["ok", "ok"])
    r, _ = router([a, b])
    r.generate(MESSAGES)
    second = r.generate(MESSAGES)
    assert a.calls == 1
    assert second.attempts[0].outcome == "skipped: daily quota used up"


def test_no_retry_after_backs_off_exponentially_then_gives_up():
    a = FakeModel("a", [RateLimited("429")] * 4)
    b = FakeModel("b", ["ok"])
    r, time = router([a, b], max_retries=3, backoff=1.0)
    assert r.generate(MESSAGES).model == "b"
    assert time.sleeps == [1.0, 2.0, 4.0]
    assert a.calls == 4


def test_server_error_is_retried_but_a_bad_request_is_not():
    flaky = FakeModel("flaky", [Retryable("503"), "ok"])
    r, _ = router([flaky])
    assert r.generate(MESSAGES).model == "flaky"

    broken = FakeModel("broken", [ProviderError("400")])
    other = FakeModel("other", ["ok"])
    r, _ = router([broken, other])
    assert r.generate(MESSAGES).model == "other"
    assert broken.calls == 1


def test_unavailable_model_is_skipped_without_retries():
    a = FakeModel("a", [Unavailable("no key")])
    b = FakeModel("b", ["ok"])
    r, time = router([a, b])
    assert r.generate(MESSAGES).model == "b"
    assert a.calls == 1
    assert time.sleeps == []


def test_paid_model_never_runs_unless_allowed():
    paid = FakeModel("paid", ["ok"], PAID)
    free = FakeModel("free", ["ok"])
    r, _ = router([paid, free])
    routed = r.generate(MESSAGES)
    assert routed.model == "free"
    assert paid.calls == 0
    assert routed.attempts[0].outcome == "skipped: paid model and allow_paid is off"

    r, _ = router([paid, free], allow_paid=True)
    assert r.generate(MESSAGES).model == "paid"


def test_daily_limit_from_config_counts_the_ledger():
    a = FakeModel("a", ["ok"] * 5)
    b = FakeModel("b", ["ok"])
    r, _ = router([a, b], {"a": Limits(rpd=2)})
    assert [r.generate(MESSAGES).model for _ in range(3)] == ["a", "a", "b"]
    assert a.calls == 2


def test_requests_per_minute_are_paced():
    a = FakeModel("a", ["ok"] * 3)
    r, time = router([a], {"a": Limits(rpm=2)})
    for _ in range(3):
        r.generate(MESSAGES)
    assert len(time.sleeps) == 1
    assert time.sleeps[0] == pytest.approx(60.05)


def test_tokens_per_minute_are_paced():
    a = FakeModel("a", ["ok"] * 2)
    r, time = router([a], {"a": Limits(tpm=1100)})
    r.generate(MESSAGES, max_tokens=1000)  # counts 15 real tokens
    r.generate(MESSAGES, max_tokens=1000)  # 15 + ~1002 fits in 1100
    assert time.sleeps == []
    r._windows["a"].calls[-1] = (time.now, 500)
    r.generate(MESSAGES, max_tokens=1000)  # 15 + 500 + ~1002 does not
    assert len(time.sleeps) == 1


def test_request_larger_than_tpm_is_skipped():
    a = FakeModel("a", ["ok"])
    b = FakeModel("b", ["ok"])
    r, _ = router([a, b], {"a": Limits(tpm=500)})
    routed = r.generate(MESSAGES, max_tokens=1000)
    assert routed.model == "b"
    assert "over its 500 TPM" in routed.attempts[0].outcome


def test_largest_real_guide_prompt_fits_the_free_tpm():
    # 20,405 characters were 5,723 tokens on Groq; with the 1,500 reply cap that fits 8,000.
    r, _ = router([FakeModel("a", ["ok"])], {"a": Limits(tpm=8000)})
    assert r.generate([ChatMessage("user", "x" * 20_405)], max_tokens=1500).model == "a"


def test_all_failed_lists_every_attempt():
    a = FakeModel("a", [Unavailable("a: no key")])
    b = FakeModel("b", [ProviderError("b: 400")])
    r, _ = router([a, b])
    with pytest.raises(AllModelsFailed) as info:
        r.generate(MESSAGES)
    assert [x.model for x in info.value.attempts] == ["a", "b"]
    assert "a: no key" in str(info.value)


def test_inference_time_excludes_pacing_and_back_off():
    a = FakeModel("a", [Retryable("503"), "ok"])
    r, time = router([a], backoff=2.0)
    real = a.generate

    def slow(*args, **kwargs):
        time.now += 3.0
        return real(*args, **kwargs)

    a.generate = slow
    routed = r.generate(MESSAGES)
    assert routed.inference == 6.0 and routed.waited == 2.0


def test_spent_daily_quota_is_told_apart_from_a_failure():
    spent = FakeModel("a", [RateLimited("429 tokens per day", None, True)])
    r, _ = router([spent])
    for _ in range(2):  # the 429 itself, then the skip
        with pytest.raises(AllModelsFailed) as info:
            r.generate(MESSAGES)
        assert info.value.quota_spent
    r, _ = router([FakeModel("a", [ProviderError("400")])])
    with pytest.raises(AllModelsFailed) as info:
        r.generate(MESSAGES)
    assert not info.value.quota_spent


def test_daily_quota_is_waited_out_when_the_wait_is_allowed():
    def spent():
        return FakeModel("a", [RateLimited("429 tokens per day", 439.0, True), "ok"])

    r, time = router([spent()], max_wait=3600.0)
    routed = r.generate(MESSAGES)
    assert routed.waited == 439.0 and time.sleeps == [439.0]
    r, time = router([spent()], max_wait=60.0)  # the default never waits that long
    with pytest.raises(AllModelsFailed):
        r.generate(MESSAGES)
    assert time.sleeps == []


def test_failure_says_when_the_first_model_is_back():
    a = FakeModel("a", [RateLimited("per day", retry_after=334.0, exhausted=True)])
    b = FakeModel("b", [RateLimited("per day", retry_after=1213.0, exhausted=True)])
    c = FakeModel("c", [ProviderError("404"), ProviderError("404")])
    r, time = router([a, b, c])
    with pytest.raises(AllModelsFailed) as first:
        r.generate(MESSAGES)
    assert first.value.quota_spent and first.value.retry_in == 334.0
    time.now += 100
    with pytest.raises(AllModelsFailed) as second:  # both skipped now, still counted down
        r.generate(MESSAGES)
    assert second.value.retry_in == 234.0
    assert a.calls == b.calls == 1


def test_a_spent_quota_is_tried_again_after_its_wait():
    a = FakeModel("a", [RateLimited("429 tokens per day", 439.0, True), "ok"])
    r, time = router([a, FakeModel("b", [])], max_wait=60.0)
    assert r.generate(MESSAGES).model == "b"
    time.now += 400
    assert r.generate(MESSAGES).model == "b" and a.calls == 1
    time.now += 40
    assert r.generate(MESSAGES).model == "a"


def test_outages_are_transient_but_bad_requests_are_not():
    for error, transient in (
        (Retryable("503"), True),
        (Unavailable("401"), True),
        (ProviderError("400 bad schema"), False),
    ):
        r, _ = router([FakeModel("a", [error] * 4)])
        with pytest.raises(AllModelsFailed) as info:
            r.generate(MESSAGES)
        assert info.value.transient is transient


def test_what_ended_the_attempt_decides_if_it_was_transient():
    limited, bad = RateLimited("429", retry_after=2.0), ProviderError("400 invalid JSON")
    for outcomes, transient in (
        ([limited, bad], False),  # the wait was over; the model's reply was the failure
        ([Retryable("503"), bad], False),
        ([limited] * 4, True),
        ([RateLimited("429", retry_after=999.0)], True),
        ([RateLimited("429 tokens per day", 999.0, True)], True),
    ):
        r, _ = router([FakeModel("a", outcomes)], max_wait=60.0)
        with pytest.raises(AllModelsFailed) as info:
            r.generate(MESSAGES)
        assert info.value.transient is transient


def test_failed_requests_count_towards_the_daily_total():
    a = FakeModel("a", [Retryable("503"), "ok"])
    r, _ = router([a])
    r.generate(MESSAGES)
    assert r.ledger.requests_today("a") == 2


def test_ledger_persists(tmp_path):
    path = tmp_path / "usage.sqlite"
    ledger = UsageLedger(path)
    ledger.record("m", 10, 2)
    ledger.close()
    assert UsageLedger(path).requests_today("m") == 1
