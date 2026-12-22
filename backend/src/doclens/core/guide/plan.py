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
With the live page at hand, `match` finds the control there, or the way to it. The page
goes into the prompt only if the user shares it, or if every model runs on this computer.

When a step points at nothing, code looks for the one control of the docs, the UI graph
or the page that its text names, if exactly one does; when no step points anywhere, the
one the answer or else the question names. Such a step is marked as found on the page,
not in the docs.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from doclens.core.answer.engine import (
    SYSTEM,
    Answer,
    AnswerEngine,
    ChatBackend,
    RetrieverLike,
    asked,
    check_answer,
    excerpts,
    parse_failure,
)
from doclens.core.answer.terms import normalise, ui_terms
from doclens.core.guide.candidates import LIMIT, candidates, fill, phrase, words
from doclens.core.guide.catalog import FROM_PAGE, Catalog, entry_for, is_control
from doclens.core.guide.match import Match, Page, match, tagged, tags_for
from doclens.core.guide.targets import AppHints, Reach, Targets, is_name
from doclens.core.interfaces import ChatMessage, JsonSchema
from doclens.core.llm.jsontext import NotJson, parse_object
from doclens.core.retrieval.index import SearchFilter
from doclens.core.retrieval.retriever import RankedChunk
from doclens.core.schemas import ElementType, UIEntry
from doclens.core.uigraph.model import Control

if TYPE_CHECKING:
    from doclens.core.answer.rewrite import Rewrite
    from doclens.core.recipes.find import Found, RecipeFinder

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
        "- Steps use the app's controls. Never tell the person to edit a project file or"
        " JSON by hand, or to call an API. If an excerpt sets a value by name (`props.speed`)"
        " and a listed control's details say it sets that value, use that control and the"
        " excerpt's value.",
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
class Seen:
    """A control a step's check looks for, and where it would be on the page."""

    label: str
    match: Match


@dataclass
class Expect:
    """What is true once a step is done (a recipe's `then`). The extension moves on when it
    becomes true after the step was shown, or once the user used the step's control."""

    shows: list[Seen] = field(default_factory=list)
    hides: list[Seen] = field(default_factory=list)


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
    match: Match | None = None
    """Where it is on the page that was sent along, or the way to it."""
    origin: Literal["docs", "page"] = "docs"
    """page: the model pointed at nothing, and code found the one control its answer names
    in the UI graph or on the page. The docs do not tie that control to the step."""
    expect: Expect | None = None
    """How to tell that the step worked. Only recipes say so."""


@dataclass
class Guide(Answer):
    steps: list[GuideStep] = field(default_factory=list)
    candidates: list[str] = field(default_factory=list)
    """Ids the model could choose from, best first."""
    recipe: str | None = None
    """The id of the recipe the steps come from; None: a model wrote them."""


def controls_list(
    entries: Sequence[UIEntry],
    defaults: Mapping[str, str],
    notes: Mapping[str, str] | None = None,
) -> str:
    """`notes` say what is known of them on the user's page."""
    lines = []
    for entry in entries:
        parts = [entry.ui_id, fill(entry.label, defaults), entry.element_type, entry.area]
        if entry.description and entry.description != entry.label:
            parts.append(entry.description[:120])
        if entry.shortcut:
            parts.append(f"shortcut {entry.shortcut}")
        if entry.menu_path:
            parts.append("reach: " + " > ".join(entry.menu_path))
        if notes and entry.ui_id in notes:
            parts.append(notes[entry.ui_id])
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
        catalog: Catalog | None = None,
        private: bool = False,
        recipes: "RecipeFinder | None" = None,
        limit: int = LIMIT,
        max_tokens: int = MAX_TOKENS,
        **options,
    ) -> None:
        """`private`: every model runs on this computer, so it may see the live page.
        `recipes`: tried before the model; a question one of them clearly fits is guided by
        it, with no model asked to write steps."""
        super().__init__(retriever, chat, app_title, max_tokens=max_tokens, **options)
        self.defaults = dict(defaults or {})
        self.catalog = catalog or Catalog(entries, defaults)
        self.entries = self.catalog.entries
        self.targets = Targets(self.entries, defaults, hints)
        self.private = private
        self.recipes = recipes
        self.limit = limit

    def guide(
        self,
        app: str,
        question: str,
        where: SearchFilter | None = None,
        page: Page | None = None,
    ) -> Guide:
        if self.recipes is not None:
            found = self.recipes.find(question)
            if found.recipe is not None:  # no model at all
                also = (found.recipe.goal,)
                ranked = self.retriever.retrieve(
                    app, question, self.candidates, self.top_k, where, also=also
                )
                return self.from_recipe(found, question, ranked, page)
        ranked, rewrite = self.search(app, question, where)
        if self.recipes is not None and rewrite is not None:
            found = self.recipes.find(question, rewrite.texts)
            if found.recipe is not None:  # the short rewrite call, but no answer call
                return self.from_recipe(found, question, ranked, page, rewrite)
        return self.guide_from(question, ranked, page, rewrite)

    def from_recipe(
        self,
        found: "Found",
        question: str,
        ranked: list[RankedChunk],
        page: Page | None = None,
        rewrite: "Rewrite | None" = None,
    ) -> Guide:
        """The recipe's steps, with the excerpts found for the question as its sources."""
        from doclens.core.recipes.play import guide_for

        assert found.recipe is not None
        guide = guide_for(self, found.recipe, question, page)
        guide.sources, guide.reason, guide.rewrite = ranked, found.why, rewrite
        return guide

    def choose(
        self,
        question: str,
        ranked: Sequence[RankedChunk],
        page: Page | None = None,
        rewrite: "Rewrite | None" = None,
    ) -> tuple[list[UIEntry], dict[str, str]]:
        """The controls the model may pick from, best first, and notes on them. A rewrite's
        goal counts beside the question, for words and for meaning.

        Without the user's consent nothing here depends on the page, so a prompt does not
        give away what is on it.
        """
        seen = page if page and (page.share or self.private) else None
        extra = self._only_on_page(seen) if seen else []
        near = self.catalog.nearness(question)
        if rewrite is not None:
            other = self.catalog.nearness(rewrite.goal)
            near = {i: max(v, other.get(i, v)) for i, v in near.items()}
        chosen = candidates(
            [*self.entries, *extra],
            f"{question} {rewrite.goal}" if rewrite else question,
            (r.chunk.text for r in ranked),
            self.defaults,
            self.limit,
            self.targets.hints.opener,
            near,
        )
        return chosen, self._notes(chosen, seen) if seen else {}

    def _only_on_page(self, page: Page) -> list[UIEntry]:
        """Controls of the page that neither the docs nor the graph know."""
        known = {key for keys in self.catalog.keys.values() for key in keys}
        if self.catalog.graph:
            known |= self.catalog.graph.controls.keys()
        made = []
        for c in page.controls:
            if c.key in known or c.kind not in ("control", "canvas") or not is_control(c.name):
                continue
            saved = {"role": c.role, "name": c.name, "title": c.title, "nearbyText": c.near}
            control = Control(saved={**saved, "parentPath": c.panels, "locators": []})
            made.append(entry_for(FROM_PAGE + c.key, control, self.entries[0]))
        return made

    def _notes(self, chosen: Sequence[UIEntry], page: Page) -> dict[str, str]:
        state = {c.key: c for c in page.controls}
        tags = {t.key: t for t in page.tags if t.key}
        notes = {}
        for entry in chosen:
            said = []
            keys = self._keys(entry.ui_id)
            here = [state[k] for k in keys if k in state]
            if here:
                said.append("on screen, disabled" if here[0].disabled else "on screen")
            for tag in (tags[k] for k in keys if k in tags):
                said.append(f'the user calls it "{tag.label}"' + f" ({tag.task})" * bool(tag.task))
            if said:
                notes[entry.ui_id] = "; ".join(said)
        return notes

    def _without_ids(self, text: str, by_id: Mapping[str, UIEntry]) -> str:
        for ui_id, entry in by_id.items():
            if ui_id.startswith(FROM_PAGE):
                text = text.replace(ui_id, entry.label)
        return self.targets.without_ids(text)

    def _keys(self, ui_id: str) -> tuple[str, ...]:
        if ui_id.startswith(FROM_PAGE):
            return (ui_id.removeprefix(FROM_PAGE),)
        return self.catalog.keys.get(ui_id, ())

    def place(self, question: str, steps: Sequence[GuideStep], page: Page) -> None:
        """Find each step's control on the page, or the way to it. The user's tags win."""
        for step in steps:
            if step.ui_id and step.ui_id.startswith(FROM_PAGE):
                step.match = Match("page", True, self._keys(step.ui_id))
            elif step.ui_id:
                step.match = match(self.catalog, step.ui_id, page, f"{question} {step.instruction}")
        so_far = [(s.instruction, s.match) for s in steps]
        for n, tag in tags_for(question, so_far, page.tags).items():
            steps[n].match = tagged(self.catalog, tag, page)

    def guide_from(
        self,
        question: str,
        ranked: list[RankedChunk],
        page: Page | None = None,
        rewrite: "Rewrite | None" = None,
    ) -> Guide:
        best = ranked[0].rerank_score if ranked else 0.0
        if best < self.min_score:
            return Guide(
                question,
                "not_in_docs",
                "The documentation does not cover this.",
                ranked,
                reason=f"best excerpt score {best:.3f} is below {self.min_score}",
                rewrite=rewrite,
            )
        chosen, notes = self.choose(question, ranked, page, rewrite)
        by_id = {entry.ui_id: entry for entry in chosen}
        system = SYSTEM.format(app=self.app_title) + "\n" + GUIDE_RULES
        user = (
            f"Excerpts:\n\n{excerpts(ranked)}\n\n"
            f"Controls (id | label | type | area | details):\n"
            f"{controls_list(chosen, self.defaults, notes)}\n\n"
            f"{asked(question, rewrite)}"
        )
        messages = [ChatMessage("system", system), ChatMessage("user", user)]
        schema = guide_schema(list(by_id))
        guide = self._run(
            messages, schema, lambda raw: self._check_guide(question, ranked, by_id, raw)
        )
        guide.candidates = list(by_id)
        guide.rewrite = rewrite
        self.fallback(question, guide, page)
        if page:
            self.place(question, guide.steps, page)
        return guide

    def fallback(self, question: str, guide: Guide, page: Page | None = None) -> None:
        """Controls for steps that point at nothing, where exactly one fits: by the step's
        own text; and if then no step points anywhere, by the answer, else the question.
        Not things of the user's own, such as a clip, and nothing that removes work."""
        if guide.status != "answered":
            return
        pool = [*self.entries, *(self._only_on_page(page) if page else [])]
        pool = [e for e in pool if self._pointable(e)]
        for n, step in enumerate(guide.steps):
            if step.ui_id is None and (entry := self._named_once(step.instruction, pool)):
                guide.steps[n] = make_step(self.targets, step.instruction, step.citations, entry)
                guide.steps[n].origin = "page"
        if any(step.ui_id for step in guide.steps):
            return
        said = "\n".join([guide.text, *(step.instruction for step in guide.steps)])
        entry = self._named_once(said, pool) or self._spoken_once(question, pool)
        if entry is None:
            return
        label = self.targets.label(entry)
        for n, step in enumerate(guide.steps):
            if self._names(step.instruction, entry):
                guide.steps[n] = make_step(self.targets, step.instruction, step.citations, entry)
                guide.steps[n].origin = "page"
                return
        if len(guide.steps) < MAX_STEPS:
            guide.steps.append(make_step(self.targets, f"Use **{label}**.", [], entry))
            guide.steps[-1].origin = "page"

    def _pointable(self, entry: UIEntry) -> bool:
        if entry.destructive or entry.element_type in _NOT_POINTED:
            return False
        if entry.ui_id.startswith(FROM_PAGE):
            return True
        keys = self.catalog.keys.get(entry.ui_id, ())
        graph = self.catalog.graph
        if graph and any(graph.controls[k].saved.get("userContent") for k in keys):
            return False
        return bool(entry.expected_selector or keys)

    def _names(self, text: str, entry: UIEntry) -> bool:
        """A bold UI name of `text` is its label, or a `value` in code is one it sets."""
        label = self.targets.label(entry)
        if any(is_name(term, label) for term in ui_terms(text)):
            return True
        about = (entry.description or "").lower()
        return any(f'"{value}"' in about for value in _code_values(text))

    def _named_once(self, text: str, pool: Sequence[UIEntry]) -> UIEntry | None:
        fits = [e for e in pool if self._names(text, e)]
        return fits[0] if len(fits) == 1 else None

    def _spoken_once(self, question: str, pool: Sequence[UIEntry]) -> UIEntry | None:
        """Questions have no bold: a label of three letters or more said as it is."""
        asked = f" {phrase(question)} "
        fits = [
            e
            for e in pool
            if len(name := phrase(self.targets.label(e))) >= 3 and f" {name} " in asked
        ]
        return fits[0] if len(fits) == 1 else None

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
        payload.answer = self._without_ids(payload.answer, by_id)
        for step in payload.steps:
            step.instruction = self._without_ids(step.instruction, by_id)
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


_NOT_POINTED = frozenset({ElementType.SHORTCUT, ElementType.DIALOG, ElementType.SECTION})
_CODE = re.compile(r"`([A-Za-z_][\w.]*)`")


def _code_values(text: str) -> set[str]:
    """`props.speed` -> speed: the names of values that code spans in `text` speak of."""
    return {found.rsplit(".", 1)[-1].lower() for found in _CODE.findall(text)}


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
