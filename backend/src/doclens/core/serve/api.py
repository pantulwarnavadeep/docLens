"""The extension's endpoints: health, answer and guide.

Requests carry only the app name and the question text. Replies carry the answer,
its sources as titles and links (not the doc text), and for guide the steps with
the control each one points at.
"""

from collections.abc import Callable, Collection
from dataclasses import asdict
from http import HTTPStatus

from pydantic import BaseModel, ConfigDict, Field

from doclens.core.answer.engine import Answer
from doclens.core.guide.plan import Guide
from doclens.core.serve.http import Api, ApiError, Json, Serialised

API_VERSION = 1


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=1000)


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
    }


def build_api(
    apps: Collection[str],
    answer: Callable[[str, str], Answer],
    guide: Callable[[str, str], Guide],
    info: Json,
) -> Api:
    """`answer` and `guide` take (app, question). They run one at a time."""
    api = Api()
    one_at_a_time = Serialised()

    def known(body: Ask) -> Ask:
        if body.app not in apps:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"unknown app; known: {', '.join(sorted(apps))}")
        return body

    api.get("/v1/health", lambda _: {"ok": True, "api": API_VERSION, "apps": sorted(apps), **info})
    api.post(
        "/v1/answer",
        Ask,
        one_at_a_time(lambda body: answer_json(answer(known(body).app, body.question.strip()))),
    )
    api.post(
        "/v1/guide",
        Ask,
        one_at_a_time(lambda body: guide_json(guide(known(body).app, body.question.strip()))),
    )
    return api
