"""Guide mode: an answer plus the steps to take, each pointing at a registry control.

One model call per question (decision 77). The model sees the excerpts, as for a
plain answer, and a list of candidate controls from the registry. Each step names
one of those controls by id, or "none". The JSON schema allows only the listed
ids, and code checks the reply again, because not every provider enforces schemas:

- every target is a listed id or "none";
- a step's citations point at real excerpts;
- a step that names a control mentions it, by label words or shortcut, so a
  model cannot attach an unrelated control to a step;
- bold UI terms in the answer and the steps are grounded as in plain answers, and
  the offered controls' own labels count as grounded too.

Then `targets` settles what the cursor is drawn on: the button behind a shortcut,
the control a step names without targeting it, and the way to one that is hidden.
Finding the control on screen is the extension's job.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, ValidationError

from doclens.core.answer.engine import (
    SYSTEM,
    Answer,
    AnswerEngine,
    ChatBackend,
    RetrieverLike,
    check_answer,
    excerpts,
    parse_failure,
)
from doclens.core.answer.terms import normalise, ui_terms
from doclens.core.guide.candidates import LIMIT, candidates, fill, words
from doclens.core.guide.targets import AppHints, Reach, Targets, is_name
from doclens.core.interfaces import ChatMessage, JsonSchema
from doclens.core.llm.jsontext import NotJson, parse_object
from doclens.core.retrieval.index import SearchFilter
from doclens.core.retrieval.retriever import RankedChunk
from doclens.core.schemas import UIEntry

NONE = "none"
MAX_STEPS = 8
MAX_TOKENS = 1500
"""Reply cap. Guide prompts are long, and the cap counts towards a tokens-a-minute limit."""

GUIDE_RULES = "\n".join(
    [
        "",
        "Guide steps:",
        '- Also list in "steps" the actions the person takes in the interface, in order,'
        f" at most {MAX_STEPS}. Each step has a short instruction in the same style as the"
        " answer, the excerpt numbers it uses, and a target.",
        '- "target" is the id of the control from the Controls list that the step uses.'
        ' Use "none" when no listed control fits, for example a drag on the timeline.'
        " Never pick a control the step does not use, and never invent an id.",
        "- Prefer a button, tab, field or menu item to a keyboard shortcut when both are"
        " listed, and mention the shortcut in the instruction.",
        "- A step's instruction must name its control, by its label or its shortcut. Never"
        " write an id from the Controls list in the answer or an instruction.",
        '- If the excerpts do not answer the question, leave "steps" empty.',
    ]
)


def guide_schema(ids: Sequence[str]) -> JsonSchema:
    return {
        "type": "object",
        "properties": {
            "answerable": {"type": "boolean"},
            "answer": {"type": "string"},
            "citations": {"type": "array", "items": {"type": "integer"}},
            "steps": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "instruction": {"type": "string"},
                        "target": {"type": "string", "enum": [*ids, NONE]},
                        "citations": {"type": "array", "items": {"type": "integer"}},
                    },
                    "required": ["instruction", "target", "citations"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["answerable", "answer", "citations", "steps"],
        "additionalProperties": False,
    }


class _Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    instruction: str
    target: str
    citations: list[int]


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answerable: bool
    answer: str
    citations: list[int]
    steps: list[_Step]


@dataclass
class GuideStep:
    instruction: str
    citations: list[int]
    ui_id: str | None = None
    """None: shown as text only, no cursor."""
    label: str | None = None
    element_type: str | None = None
    area: str | None = None
    selector: str | None = None
    """CSS selector with placeholders filled; None when the control is not a DOM element."""
    shortcut: str | None = None
    menu_path: list[str] | None = None
    destructive: bool = False
    reach: list[Reach] = field(default_factory=list)
    """What to do first when the control is not on screen, in order."""


@dataclass
class Guide(Answer):
    steps: list[GuideStep] = field(default_factory=list)
    candidates: list[str] = field(default_factory=list)
    """Ids the model could choose from, best first."""


def controls_list(entries: Sequence[UIEntry], defaults: Mapping[str, str]) -> str:
    lines = []
    for entry in entries:
        parts = [entry.ui_id, fill(entry.label, defaults), entry.element_type, entry.area]
        if entry.description and entry.description != entry.label:
            parts.append(entry.description[:120])
        if entry.shortcut:
            parts.append(f"shortcut {entry.shortcut}")
        if entry.menu_path:
            parts.append("reach: " + " > ".join(entry.menu_path))
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def mentions_control(instruction: str, entry: UIEntry, defaults: Mapping[str, str]) -> bool:
    """Does the step's text name the control, by a label word or its shortcut?"""
    if words(fill(entry.label, defaults)) & words(instruction):
        return True
    text = normalise(instruction)
    bold = {normalise(term) for term in ui_terms(instruction)}
    for name in (entry.shortcut, fill(entry.label, defaults)):
        piece = normalise(name or "").strip()
        if piece and piece in bold:  # labels such as "+V" and "?" are not words
            return True
        if piece and re.search(rf"(?<![a-z0-9]){re.escape(piece)}(?![a-z0-9])", text):
            return True
    return False


class GuideEngine(AnswerEngine):
    def __init__(
        self,
        retriever: RetrieverLike,
        chat: ChatBackend,
        app_title: str,
        entries: Sequence[UIEntry],
        defaults: Mapping[str, str] | None = None,
        *,
        hints: AppHints | None = None,
        limit: int = LIMIT,
        max_tokens: int = MAX_TOKENS,
        **options,
    ) -> None:
        super().__init__(retriever, chat, app_title, max_tokens=max_tokens, **options)
        self.entries = list(entries)
        self.defaults = dict(defaults or {})
        self.targets = Targets(entries, defaults, hints)
        self.limit = limit

    def guide(self, app: str, question: str, where: SearchFilter | None = None) -> Guide:
        ranked = self.retriever.retrieve(app, question, self.candidates, self.top_k, where)
        return self.guide_from(question, ranked)

    def guide_from(self, question: str, ranked: list[RankedChunk]) -> Guide:
        best = ranked[0].rerank_score if ranked else 0.0
        if best < self.min_score:
            return Guide(
                question,
                "not_in_docs",
                "The documentation does not cover this.",
                ranked,
                reason=f"best excerpt score {best:.3f} is below {self.min_score}",
            )
        chosen = candidates(
            self.entries,
            question,
            (r.chunk.text for r in ranked),
            self.defaults,
            self.limit,
            self.targets.hints.opener,
        )
        by_id = {entry.ui_id: entry for entry in chosen}
        system = SYSTEM.format(app=self.app_title) + "\n" + GUIDE_RULES
        user = (
            f"Excerpts:\n\n{excerpts(ranked)}\n\n"
            f"Controls (id | label | type | area | details):\n"
            f"{controls_list(chosen, self.defaults)}\n\n"
            f"Question: {question}"
        )
        messages = [ChatMessage("system", system), ChatMessage("user", user)]
        schema = guide_schema(list(by_id))
        guide = self._run(
            messages, schema, lambda raw: self._check_guide(question, ranked, by_id, raw)
        )
        guide.candidates = list(by_id)
        return guide

    def _check_guide(
        self,
        question: str,
        ranked: list[RankedChunk],
        by_id: Mapping[str, UIEntry],
        raw: str,
    ) -> tuple[Guide, list[str]]:
        try:
            payload = _Payload.model_validate(parse_object(raw))
        except (NotJson, ValidationError) as error:
            failed, problems = parse_failure(question, ranked, error)
            return _as_guide(failed), problems
        payload.answer = self.targets.without_ids(payload.answer)
        for step in payload.steps:
            step.instruction = self.targets.without_ids(step.instruction)
        step_text = "\n".join(step.instruction for step in payload.steps)
        given = [*payload.citations, *(n for step in payload.steps for n in step.citations)]
        names = {fill(e.label, self.defaults) for e in by_id.values()}
        names |= {part for e in by_id.values() for part in e.menu_path or ()}
        answer, problems = check_answer(
            question,
            ranked,
            payload.answerable,
            payload.answer,
            given,
            step_text,
            lambda term: any(is_name(term, name) for name in names),
        )
        guide = _as_guide(answer)
        if answer.status != "answered":
            return guide, problems
        if len(payload.steps) > MAX_STEPS:
            problems.append(f"give at most {MAX_STEPS} steps")
        for n, step in enumerate(payload.steps, 1):
            entry = by_id.get(step.target)
            if step.target != NONE and entry is None:
                problems.append(f'step {n}: "{step.target}" is not an id from the Controls list')
            elif entry is not None and not mentions_control(step.instruction, entry, self.defaults):
                label = fill(entry.label, self.defaults)
                problems.append(
                    f'step {n} points at {entry.ui_id} ("{label}") but its instruction does not'
                    " name that control; name it, or pick the control the step uses, or none"
                )
                entry = None  # never point the cursor at a control the step does not name
            guide.steps.append(make_step(self.targets, step.instruction, step.citations, entry))
        return guide, problems


def make_step(
    targets: Targets, instruction: str, citations: Sequence[int], chosen: UIEntry | None
) -> GuideStep:
    """The step as the extension gets it. `chosen` is the model's control, or None."""
    instruction, cited = instruction.strip(), sorted(set(citations))
    entry = targets.resolve(chosen, instruction)
    if entry is None:
        return GuideStep(instruction, cited)
    selector = entry.expected_selector
    return GuideStep(
        instruction,
        cited,
        ui_id=entry.ui_id,
        label=targets.label(entry),
        element_type=entry.element_type,
        area=entry.area,
        selector=fill(selector, targets.defaults) if selector else None,
        shortcut=entry.shortcut,
        menu_path=entry.menu_path,
        destructive=entry.destructive,
        reach=targets.route(entry),
    )


def _as_guide(answer: Answer) -> Guide:
    return Guide(**{name: getattr(answer, name) for name in Answer.__dataclass_fields__})
