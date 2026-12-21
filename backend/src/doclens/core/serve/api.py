"""The extension's endpoints: health, answer and guide.

Requests carry the app name, the question text and, for guide, which of the app's controls
are on the page now. That list stays on this computer unless the user shares it (see
`core/guide/plan.py`). Replies carry the answer,
its sources as titles and links (not the doc text), and for guide the steps with
the control each one points at.
"""

import logging
import math
from collections.abc import Callable, Collection
from dataclasses import asdict
from http import HTTPStatus

from pydantic import BaseModel, ConfigDict, Field

from doclens.core.answer.engine import Answer
from doclens.core.guide.match import Page
from doclens.core.guide.plan import Guide
from doclens.core.llm.router import AllModelsFailed
from doclens.core.serve.http import Api, ApiError, Json, Serialised

log = logging.getLogger(__name__)

API_VERSION = 1


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=1000)


class AskGuide(Ask):
    page: Page | None = None


def answer_json(answer: Answer) -> Json:
    cited = set(answer.citations)
    return {
        "question": answer.question,
        "status": answer.status,
        "text": answer.text,
        "grounded": answer.grounded,
        "unsupported": answer.unsupported,
        "miscited": answer.miscited,
        "reason": answer.reason,
        "model": answer.model,
        "tries": answer.tries,
        "citations": answer.citations,
        "sources": [
            {
                "n": n,
                "title": " > ".join(item.chunk.breadcrumb),
                "url": str(item.chunk.source_url),
                "audience": item.chunk.audience,
                "cited": n in cited,
            }
            for n, item in enumerate(answer.sources, 1)
        ],
    }


def guide_json(guide: Guide) -> Json:
    return {
        **answer_json(guide),
        "steps": [asdict(step) for step in guide.steps],
        "candidates": len(guide.candidates),
        "recipe": guide.recipe,
    }


def no_model_message(error: AllModelsFailed) -> str:
    """What the user can do about it. Provider messages stay in the server's log."""
    if error.quota_spent:
        when = "later"
        if error.retry_in is not None:
            minutes = max(1, math.ceil(error.retry_in / 60))
            when = f"in about {minutes} minute{'' if minutes == 1 else 's'}"
        return f"The free AI quota is used up for now. Try again {when}."
    if error.transient:
        return "The AI models are busy or cannot be reached. Try again in a minute."
    return "No AI model could answer. The reason is in the `doclens serve` window."


def build_api(
    apps: Collection[str],
    answer: Callable[[str, str], Answer],
    guide: Callable[[str, str, Page | None], Guide],
    info: Json,
) -> Api:
    """`answer` takes (app, question), and `guide` also the page. They run one at a time."""
    api = Api()

    def ask[A: Answer](engine: Callable[..., A], body: Ask, *more: Page | None) -> A:
        app, question = known(body).app, body.question.strip()
        try:
            return engine(app, question, *more)
        except AllModelsFailed as error:
            log.warning("no model answered: %s", error)
            raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, no_model_message(error)) from None

    one_at_a_time = Serialised()

    def known(body: Ask) -> Ask:
        if body.app not in apps:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"unknown app; known: {', '.join(sorted(apps))}")
        return body

    api.get("/v1/health", lambda _: {"ok": True, "api": API_VERSION, "apps": sorted(apps), **info})
    api.post(
        "/v1/answer",
        Ask,
        one_at_a_time(lambda body: answer_json(ask(answer, body))),
    )
    api.post(
        "/v1/guide",
        AskGuide,
        one_at_a_time(lambda body: guide_json(ask(guide, body, body.page))),
    )
    return api
