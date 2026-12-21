"""Answers a question from the retrieved doc excerpts, with numbered citations.

Order of work:
0. With a rewriter, put the question in the docs' words too (`rewrite.py`).
1. Retrieve the top excerpts. If the best raw reranker score is below the
   threshold, answer "not in the docs" without calling a model.
2. Ask the chat model for JSON: answerable, answer text (UI names and keys in
   bold, `[n]` after each claim) and the excerpt numbers it used.
3. Check the reply in code: valid JSON of the right shape, citations that point
   at real excerpts, and every bold UI term present in a cited excerpt.
4. On a problem, send the reply back once with the problems listed. A second
   failure is reported as it is, never silently passed off as grounded.

Only the question and public doc text go to the model.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from doclens.core.answer.terms import supported, ui_terms
from doclens.core.interfaces import ChatMessage, JsonSchema
from doclens.core.llm.jsontext import NotJson, parse_object
from doclens.core.llm.router import AllModelsFailed, Attempt, RoutedResult
from doclens.core.retrieval.index import SearchFilter
from doclens.core.retrieval.retriever import CANDIDATES, RankedChunk

if TYPE_CHECKING:
    from doclens.core.answer.rewrite import Rewrite

MIN_SCORE = 0.02
"""Below this best reranker score the docs are taken not to cover the question. D4 evals tune it."""
MAX_TOKENS = 2000
"""Room for the reasoning some models do before answering, plus the answer."""

ANSWER_SCHEMA: JsonSchema = {
    "type": "object",
    "properties": {
        "answerable": {"type": "boolean"},
        "answer": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["answerable", "answer", "citations"],
    "additionalProperties": False,
}

_MARKER = re.compile(r"\[(\d+)\]")

SYSTEM = "\n".join(
    [
        "You answer questions about using {app} from numbered excerpts of its documentation.",
        "",
        "Rules:",
        "- Use only what the excerpts say. Do not add steps, menu names, buttons or shortcuts"
        " from general knowledge.",
        '- If the excerpts do not answer the question, set "answerable" to false, leave'
        ' "citations" empty, and say in one sentence what the docs do not cover.',
        "- Put [n] after each sentence that uses excerpt n, and list every n you used in"
        ' "citations".',
        "- Write every UI name (button, menu, tab, panel, setting, tool) and every keyboard"
        " shortcut in **bold**, spelled exactly as the excerpt spells it, for example"
        " **Ripple delete** or **Shift+Del**.",
        '- The reader is using the app\'s interface. Excerpts marked "agent docs" describe'
        " tools for AI agents (MCP tools, patch ops, the REST API, project.json); use them to"
        " explain the interface, and mention agent tools only if the question is about agents.",
        "- For a how-to question, give short numbered steps, each on its own line. Keep the"
        " whole answer under 150 words.",
    ]
)


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answerable: bool
    answer: str
    citations: list[int]


class ChatBackend(Protocol):
    def generate(
        self,
        messages: Sequence[ChatMessage],
        schema: JsonSchema | None = None,
        max_tokens: int = 1024,
    ) -> RoutedResult: ...


class RetrieverLike(Protocol):
    def retrieve(
        self,
        app: str,
        query: str,
        candidates: int = ...,
        top_k: int = ...,
        where: SearchFilter | None = None,
        also: Sequence[str] = (),
    ) -> list[RankedChunk]: ...


class Understander(Protocol):
    def rewrite(self, question: str) -> "Rewrite | None": ...


Status = Literal["answered", "not_in_docs", "failed"]


@dataclass
class Answer:
    question: str
    status: Status
    text: str
    sources: list[RankedChunk]
    citations: list[int] = field(default_factory=list)
    """1-based positions in `sources`."""
    unsupported: list[str] = field(default_factory=list)
    """Bold terms found in no retrieved excerpt: likely made up."""
    miscited: list[str] = field(default_factory=list)
    """Bold terms found in a retrieved excerpt that the answer did not cite."""
    reason: str = ""
    model: str | None = None
    tries: int = 0
    attempts: list[Attempt] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    waited: float = 0.0
    """Seconds the model router spent pacing or waiting out rate limits."""
    inference: float = 0.0
    """Seconds inside model calls."""
    rewrite: "Rewrite | None" = None
    """The question in the docs' words, as searched with."""

    @property
    def requests(self) -> int:
        """Requests sent to a model, failed ones included; skipped models are not counted."""
        return sum(not a.outcome.startswith("skipped") for a in self.attempts)

    @property
    def grounded(self) -> bool:
        return self.status != "answered" or not (self.unsupported or self.miscited)

    @property
    def cited(self) -> list[RankedChunk]:
        return [self.sources[n - 1] for n in self.citations]


A = TypeVar("A", bound=Answer)


def excerpts(ranked: Sequence[RankedChunk]) -> str:
    blocks = []
    for n, item in enumerate(ranked, 1):
        chunk = item.chunk
        kind = "agent docs" if chunk.audience == "agent" else "user docs"
        blocks.append(f"[{n}] {' > '.join(chunk.breadcrumb)} ({kind})\n{chunk.text}")
    return "\n\n".join(blocks)


class AnswerEngine:
    def __init__(
        self,
        retriever: RetrieverLike,
        chat: ChatBackend,
        app_title: str,
        *,
        top_k: int = 6,
        candidates: int = CANDIDATES,
        min_score: float = MIN_SCORE,
        max_tokens: int = MAX_TOKENS,
        rewriter: Understander | None = None,
    ) -> None:
        self.rewriter = rewriter
        self.retriever = retriever
        self.chat = chat
        self.app_title = app_title
        self.top_k = top_k
        self.candidates = candidates
        self.min_score = min_score
        self.max_tokens = max_tokens

    def answer(self, app: str, question: str, where: SearchFilter | None = None) -> Answer:
        ranked, rewrite = self.search(app, question, where)
        return self.answer_from(question, ranked, rewrite)

    def search(
        self, app: str, question: str, where: SearchFilter | None = None
    ) -> tuple[list[RankedChunk], "Rewrite | None"]:
        """The best excerpts, found with the question and, if a model gave them, its other
        phrasings; and those phrasings."""
        rewrite = self.rewriter.rewrite(question) if self.rewriter else None
        if rewrite is None:
            return self.retriever.retrieve(app, question, self.candidates, self.top_k, where), None
        ranked = self.retriever.retrieve(
            app, question, self.candidates, self.top_k, where, also=rewrite.texts
        )
        return ranked, rewrite

    def answer_from(
        self, question: str, ranked: list[RankedChunk], rewrite: "Rewrite | None" = None
    ) -> Answer:
        best = ranked[0].rerank_score if ranked else 0.0
        if best < self.min_score:
            return Answer(
                question,
                "not_in_docs",
                "The documentation does not cover this.",
                ranked,
                reason=f"best excerpt score {best:.3f} is below {self.min_score}",
                rewrite=rewrite,
            )
        messages = [
            ChatMessage("system", SYSTEM.format(app=self.app_title)),
            ChatMessage("user", f"Excerpts:\n\n{excerpts(ranked)}\n\n{asked(question, rewrite)}"),
        ]
        answer = self._run(messages, ANSWER_SCHEMA, lambda raw: self._check(question, ranked, raw))
        answer.rewrite = rewrite
        return answer

    def _run(
        self,
        messages: list[ChatMessage],
        schema: JsonSchema,
        check: Callable[[str], tuple[A, list[str]]],
    ) -> A:
        """Ask, check in code, and on problems ask once more with the problems listed."""
        attempts: list[Attempt] = []
        answer: A | None = None
        prompt = completion = 0
        waited = inference = 0.0
        for tries in (1, 2):
            try:
                routed = self.chat.generate(messages, schema, self.max_tokens)
            except AllModelsFailed as error:  # count the first try too
                error.attempts = [*attempts, *error.attempts]
                error.waited += waited
                error.inference += inference
                raise
            attempts.extend(routed.attempts)
            prompt += routed.result.usage.prompt_tokens
            completion += routed.result.usage.completion_tokens
            waited += routed.waited
            inference += routed.inference
            answer, problems = check(routed.result.text)
            answer.model, answer.tries, answer.attempts = routed.model, tries, attempts
            answer.prompt_tokens, answer.completion_tokens = prompt, completion
            answer.waited, answer.inference = waited, inference
            if not problems:
                return answer
            messages = [
                *messages,
                ChatMessage("assistant", routed.result.text),
                ChatMessage(
                    "user",
                    "Your reply has problems:\n- "
                    + "\n- ".join(problems)
                    + "\nReply again with the whole JSON object, fixed.",
                ),
            ]
            answer.reason = "; ".join(problems)
        assert answer is not None
        return answer

    def _check(
        self, question: str, ranked: list[RankedChunk], raw: str
    ) -> tuple[Answer, list[str]]:
        try:
            payload = _Payload.model_validate(parse_object(raw))
        except (NotJson, ValidationError) as error:
            return parse_failure(question, ranked, error)
        return check_answer(question, ranked, payload.answerable, payload.answer, payload.citations)


def asked(question: str, rewrite: "Rewrite | None") -> str:
    """The question as the model gets it; a rewrite only helps it read the question."""
    if rewrite is None:
        return f"Question: {question}"
    return f"Question: {question}\n(Perhaps, in the docs' words: {rewrite.goal})"


def parse_failure(
    question: str, ranked: list[RankedChunk], error: Exception
) -> tuple[Answer, list[str]]:
    first = str(error).splitlines()[0]
    failed = Answer(question, "failed", "", ranked, reason=first)
    return failed, [f"the reply was not a JSON object with the required fields ({first})"]


def check_answer(
    question: str,
    ranked: list[RankedChunk],
    answerable: bool,
    text: str,
    given: list[int],
    extra_text: str = "",
    is_control: Callable[[str], bool] = lambda term: False,
) -> tuple[Answer, list[str]]:
    """Check citations and bold UI terms. `extra_text` is more model text to check, such
    as guide steps; their citations must be in `given`. A term `is_control` knows is a
    real on-screen name, so it needs no excerpt."""
    text = text.strip()
    if not answerable:
        return Answer(question, "not_in_docs", text, ranked, reason="model: not in docs"), []
    problems: list[str] = []
    checked = f"{text}\n{extra_text}"
    numbers = set(given) | {int(n) for n in _MARKER.findall(checked)}
    invalid = sorted(n for n in numbers if not 1 <= n <= len(ranked))
    citations = sorted(numbers - set(invalid))
    if invalid:
        problems.append(f"citations {invalid} do not match any excerpt (1-{len(ranked)})")
    if not citations:
        problems.append("an answer must cite at least one excerpt")
    cited_text = "\n".join(ranked[n - 1].chunk.text for n in citations)
    all_text = "\n".join(item.chunk.text for item in ranked)
    unsupported, miscited = [], []
    for term in ui_terms(checked):
        if supported(term, cited_text) or is_control(term):
            continue
        (miscited if supported(term, all_text) else unsupported).append(term)
    if unsupported:
        problems.append(
            "these bold terms appear in no excerpt; remove them or use the excerpts' "
            f"own wording: {', '.join(unsupported)}"
        )
    if miscited:
        problems.append(
            f"these bold terms are not in the excerpts you cited: {', '.join(miscited)}; "
            "cite the excerpt that contains each one"
        )
    answer = Answer(question, "answered", text, ranked, citations, unsupported, miscited)
    return answer, problems
