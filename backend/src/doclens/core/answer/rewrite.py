"""The question in the docs' words, before searching.

People ask in their own words ("make my video portrait for TikTok"); the docs use their
own ("vertical 9:16 canvas"). Searching with the user's words alone missed the right
control for a third of the reworded tasks. One small model call turns the question into
the goal in the docs' words and a few search queries; the search then uses them beside
the question itself.

A model does not know a product's own words ("sequence", "Project bin"), so the prompt
lists them: the docs' section titles and the names of the controls, cut to a budget.

Only the question goes to the model, with public doc words, as in every other call. Any
failure leaves the question as it is: the search is then the same as without this step.
"""

import logging
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from doclens.core.answer.engine import ChatBackend
from doclens.core.interfaces import ChatMessage, JsonSchema
from doclens.core.llm.jsontext import NotJson, parse_object
from doclens.core.llm.router import AllModelsFailed

log = logging.getLogger(__name__)

MAX_QUERIES = 3
MAX_TEXT = 200
MAX_TOKENS = 800
VOCABULARY_CHARS = 3000
"""About 800 tokens of the app's words."""
MAX_TERM = 40
"""Room for the reasoning some models do first. Counts towards a tokens-a-minute limit."""

SYSTEM = "\n".join(
    [
        "You help search the documentation of {app}. A person asked a question in their own"
        " words. Do not answer it. Reply with JSON:",
        '- "goal": what they want to do in the app, in one short sentence in the words a'
        " user manual would use: the feature, setting, panel or kind of edit, if you can"
        " tell. Keep any value they give (9:16, 60 fps, -14 LUFS).",
        f'- "queries": up to {MAX_QUERIES} short search queries in manual wording, each'
        " another way the manual might name it.",
        "Do not add product names, menus or buttons you are not sure the app has. If the"
        ' question is not about using the app, give it back as "goal" and no queries.',
    ]
)

SCHEMA: JsonSchema = {
    "type": "object",
    "properties": {
        "goal": {"type": "string"},
        "queries": {"type": "array", "items": {"type": "string"}, "maxItems": MAX_QUERIES},
    },
    "required": ["goal", "queries"],
    "additionalProperties": False,
}


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: str
    queries: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class Rewrite:
    goal: str
    queries: tuple[str, ...]
    model: str | None = None

    @property
    def texts(self) -> tuple[str, ...]:
        """What to search with beside the question, the goal first."""
        return (self.goal, *self.queries)


def vocabulary(terms: Iterable[str], budget: int = VOCABULARY_CHARS) -> list[str]:
    """The app's words for the prompt, in the order given, until `budget` characters.
    Code, file names and long phrases are left out; so are repeats and icons."""
    kept: list[str] = []
    seen: set[str] = set()
    used = 0
    for term in terms:
        term = re.sub(r"\s+", " ", re.sub(r"^[^\w(]+", "", term)).strip()
        if len(term) < 3 or len(term) > MAX_TERM or not re.search(r"[A-Za-z]{2}", term):
            continue
        if re.search(r"[`_{}<>/\\]|\.\w{2,4}\b", term) or term.lower() in seen:
            continue
        if used + len(term) + 2 > budget:
            break
        seen.add(term.lower())
        kept.append(term)
        used += len(term) + 2
    return kept


class Rewriter:
    def __init__(
        self,
        chat: ChatBackend,
        app_title: str,
        max_tokens: int = MAX_TOKENS,
        words: Sequence[str] = (),
    ) -> None:
        """`words`: the app's own, from `vocabulary`."""
        self.chat = chat
        self.app_title = app_title
        self.max_tokens = max_tokens
        self.system = SYSTEM.format(app=app_title)
        self.failed: str | None = None
        """Why the last question was not rewritten, if a model failed; None otherwise."""
        if words:
            self.system += (
                f"\nWords the {app_title} docs use for its features and controls. Use them in"
                " the goal and the queries where they mean what the person asks for:\n"
                + "; ".join(words)
            )

    def rewrite(self, question: str) -> Rewrite | None:
        """None when no model answers, or the reply is unusable."""
        messages = [
            ChatMessage("system", self.system),
            ChatMessage("user", question),
        ]
        self.failed = None
        try:
            routed = self.chat.generate(messages, SCHEMA, self.max_tokens)
            payload = _Payload.model_validate(parse_object(routed.result.text))
        except (AllModelsFailed, NotJson, ValidationError) as error:
            self.failed = str(error).splitlines()[0]
            log.warning("question not rewritten: %s", self.failed)
            return None
        seen = {_plain(question)}
        kept = []
        for text in [payload.goal, *payload.queries]:
            text = " ".join(text.split())[:MAX_TEXT]
            if text and _plain(text) not in seen:
                seen.add(_plain(text))
                kept.append(text)
        if not kept:
            return None
        goal = " ".join(payload.goal.split())[:MAX_TEXT] or kept[0]
        queries = tuple(t for t in kept if t != goal)[:MAX_QUERIES]
        return Rewrite(goal, queries, routed.model)


def _plain(text: str) -> str:
    return " ".join(text.lower().split()).strip(" ?.!")
