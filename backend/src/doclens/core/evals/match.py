"""Does a documented step lead to the right control, also when it is not on screen?

Each task says where its control is when the question is asked:

- here: it can be used right away, so the cursor must go to it;
- away: it cannot, so the step must say so, and what to click first must lead to it;
- canvas: it is part of a drawing, so only the drawing as a whole may be pointed at;
- none: the docs do not cover it, so there must be no steps.

A plan is graded by where the cursor ends up, looked up in the page by the runner's own
selectors (match_live.py), not by the ids the plan names.
"""

import tomllib
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from doclens.core.evals.guide import Plan
from doclens.core.guide.catalog import Catalog
from doclens.core.guide.plan import GuideEngine, GuideStep, make_step
from doclens.core.guide.targets import Reach

WHERE = ("here", "away", "canvas", "none")
CSS = "css:"
KEY = "key:"


@dataclass(frozen=True)
class MatchTask:
    id: str
    question: str
    where: str
    want: tuple[tuple[str, ...], ...]
    """The controls to lead to, in order; each is a group of acceptable ones."""
    ok: tuple[str, ...] = ()
    """Controls a step may also point at without being wrong."""
    clips: bool = False
    """Starts with a video, picture, sound and title on the timeline."""
    setup: tuple[str, ...] = ()
    viewport: tuple[int, int] | None = None
    names: Mapping[str, str] = field(default_factory=dict)
    """What a control given by a class is called in the UI graph, which keeps no classes."""


def load_tasks(path: Path) -> list[MatchTask]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    everywhere, tasks = data.get("ok", []), []
    for raw in data["task"]:
        task = MatchTask(
            id=raw["id"],
            question=raw["question"],
            where=raw["where"],
            want=tuple(tuple(group) for group in raw["want"]),
            ok=(*raw.get("ok", []), *everywhere),
            clips=raw.get("start", "empty") == "clips",
            setup=tuple(raw.get("setup", [])),
            names=data.get("names", {}),
        )
        if task.where not in WHERE:
            raise ValueError(f"task {task.id}: unknown place {task.where}")
        if (task.where == "none") != (not task.want) or not all(task.want):
            raise ValueError(f"task {task.id}: only a task the docs do not cover wants nothing")
        tasks.append(task)
    if len({t.id for t in tasks}) != len(tasks):
        raise ValueError("two tasks have the same id")
    return tasks


# --- the right controls, as the catalogue has them --------------------------------------


def entries_for(gold: str, catalog: Catalog, names: Mapping[str, str] | None = None) -> list[str]:
    """Ids of the entries that stand for an expected control, as the model can pick them.
    `gold` is an entry id, `css:<selector>`, or `key:<key>` as on a recording."""
    if gold.startswith(KEY):
        key = gold.removeprefix(KEY)
        return [i for i, keys in catalog.keys.items() if key in keys]
    if not gold.startswith(CSS):
        own = catalog.keys.get(gold, ())
        same = [i for i, keys in catalog.keys.items() if i != gold and set(keys) & set(own)]
        return [gold, *same]
    if catalog.graph is None:
        return []
    last, name = gold.removeprefix(CSS).split()[-1], (names or {}).get(gold)
    return [
        i
        for i, keys in catalog.keys.items()
        if any(
            (control := catalog.graph.controls.get(k))
            and (control.css.endswith(last) or control.label == name)
            for k in keys
        )
    ]


def best_rank(
    group: Sequence[str],
    offered: Sequence[str],
    catalog: Catalog,
    names: Mapping[str, str] | None = None,
) -> int | None:
    """The place of the first right control among those the model was offered, from 1."""
    right = {i for gold in group for i in entries_for(gold, catalog, names)}
    return next((n for n, i in enumerate(offered, 1) if i in right), None)


def oracle_plans(tasks: Sequence[MatchTask], engine: GuideEngine) -> dict[str, Plan]:
    """What a faultless model would answer. They test all that comes after the model."""
    from dataclasses import asdict

    by_id = {e.ui_id: e for e in engine.entries}
    plans = {}
    for task in tasks:
        steps = []
        for group in task.want:
            found = [i for gold in group for i in entries_for(gold, engine.catalog, task.names)]
            ids = [i for i in found if i in by_id]
            entry = by_id[ids[0]] if ids else None
            label = engine.targets.label(entry) if entry else group[0]
            steps.append(asdict(make_step(engine.targets, f"Use **{label}**.", [], entry)))
        status = "answered" if steps else "not_in_docs"
        plans[task.id] = Plan(status, model="oracle", steps=steps)
    return plans


def steps_of(plan: Plan) -> list[GuideStep]:
    """A saved plan's steps. What they were matched with is worked out again."""
    known = set(GuideStep.__dataclass_fields__) - {"match", "reach"}
    return [
        GuideStep(
            **{k: v for k, v in raw.items() if k in known},
            reach=[Reach(**r) for r in raw.get("reach") or []],
        )
        for raw in plan.steps
    ]


# --- what happened ------------------------------------------------------------------------


@dataclass
class Shown:
    """One step, first on the page as it was when asked, then followed to its end."""

    ui_id: str | None
    instruction: str
    at_first: str
    """pointed, opener, keys, not_found, text_only or error."""
    by: str | None
    """tag, page or graph: how it was matched. None: the registry alone."""
    clicked: list[str] = field(default_factory=list)
    """What the cursor said to open first, and the runner clicked."""
    status: str = "error"
    method: str | None = None
    landed: list[str] = field(default_factory=list)
    """The expected or allowed controls that the cursor is on."""
    reason: str | None = None


@dataclass
class Result:
    task: MatchTask
    plan: Plan
    steps: list[Shown] = field(default_factory=list)
    on_screen: list[bool] = field(default_factory=list)
    """For each wanted group: could it be used when asked? Checked by the runner."""
    ranks: list[int | None] = field(default_factory=list)
    leaked: bool = False
    state_ms: float = 0.0
    """Time to describe the page."""
    place_ms: float = 0.0
    """Time to match the steps with it."""

    def reaches(self, step: Shown, group: Sequence[str]) -> bool:
        if step.status == "pointed":
            return any(gold in step.landed for gold in group)
        return step.status == "keys" and step.ui_id in group

    def found(self) -> list[int | None]:
        """For each wanted group, the step that reaches it, in order."""
        found: list[int | None] = []
        start = 0
        for group in self.task.want:
            at = next(
                (i for i in range(start, len(self.steps)) if self.reaches(self.steps[i], group)),
                None,
            )
            found.append(at)
            start = start if at is None else at + 1
        return found

    @property
    def wrong(self) -> list[Shown]:
        """Steps that put the cursor on a control that is neither wanted nor allowed."""
        return [s for s in self.steps if s.status == "pointed" and not s.landed]

    @property
    def astray(self) -> list[Shown]:
        """Steps whose way there never got to a control."""
        return [s for s in self.steps if s.clicked and s.status != "pointed"]

    @property
    def placed(self) -> bool:
        """Every wanted step said rightly whether its control was on screen."""
        steps = [self.steps[i] for i in self.found() if i is not None]
        if self.task.where == "away":
            return bool(steps) and all(s.at_first != "pointed" for s in steps)
        return bool(steps) and all(s.at_first in ("pointed", "keys") for s in steps)

    @property
    def success(self) -> bool:
        if self.task.where == "none":
            return self.plan.status == "not_in_docs" and not self.steps
        misled = self.wrong or self.astray
        return None not in self.found() and not misled and self.placed


# --- the report ------------------------------------------------------------------------------


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part / whole:.1%})" if whole else "n/a"


def totals(results: Sequence[Result]) -> dict[str, str]:
    asked = [r for r in results if r.task.where != "none"]
    nothing = [r for r in results if r.task.where == "none"]

    def matched(some: Sequence[Result]) -> str:
        found = [i is not None for r in some for i in r.found()]
        return _share(sum(found), len(found))

    def of(where: str) -> list[Result]:
        return [r for r in asked if r.task.where == where]

    away = of("away")
    led = [r for r in away if None not in r.found()]
    pointed = [s for r in results for s in r.steps if s.status == "pointed"]
    wrong = sum(len(r.wrong) for r in results)
    ranks = [n for r in asked for n in r.ranks]
    ways = Counter(s.method for s in pointed)
    state = sorted(r.state_ms for r in results)
    rows = {
        "whole tasks right": _share(sum(r.success for r in results), len(results)),
        "match accuracy (the cursor gets to the right control)": matched(asked),
        "- on screen when asked": matched(of("here")),
        "- not on screen when asked": matched(away),
        "- canvas": matched(of("canvas")),
        '"not on screen" cases: said so, and the way there led to it': _share(
            sum(r.placed for r in led), len(away)
        ),
        "on screen, and said to be": _share(sum(r.placed for r in of("here")), len(of("here"))),
        "cursor on a wrong control": _share(wrong, len(pointed)) + " of the steps that show one",
        "steps whose way there led nowhere": str(sum(len(r.astray) for r in results)),
        "questions the docs do not cover, declined": _share(
            sum(r.success for r in nothing), len(nothing)
        ),
        "questions the docs cover, declined": str(
            sum(r.plan.status == "not_in_docs" for r in asked)
        ),
        "no usable answer": str(
            sum(r.plan.status not in ("answered", "not_in_docs") for r in asked)
        ),
        "found by": ", ".join(f"{m} {n}" for m, n in ways.most_common()) or "n/a",
        "describing the page": f"median {state[len(state) // 2]:.0f} ms" if state else "n/a",
        "user text in what was told of the page": str(sum(r.leaked for r in results)),
    }
    if any(r.plan.candidates for r in asked):
        for k in (10, 40):
            good = sum(n is not None and n <= k for n in ranks)
            rows[f"right control among the first {k} offered"] = _share(good, len(ranks))
    return rows


def render(results: Sequence[Result], meta: Mapping[str, Any]) -> str:
    lines = ["# Documented steps matched with controls", ""]
    lines += [f"- {k}: {v}" for k, v in meta.items()]
    lines += ["", "| Measure | Result |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in totals(results).items()]
    lines += ["", "## Tasks", "", "| Task | Where | Right | Steps |", "|---|---|---|---|"]
    for r in results:
        cells = []
        for s in r.steps:
            way = "".join(f"{c} → " for c in s.clicked)
            end = ", ".join(s.landed) if s.landed else "a control that is not expected"
            end = end if s.status == "pointed" else f"{s.status}"
            cells.append(f"{s.ui_id or 'text'}: {way}{end}")
        if r.plan.status != "answered":
            cells.append(r.plan.status)
        steps = "<br>".join(c.replace("|", "\\|") for c in cells)
        lines.append(f"| {r.task.id} | {r.task.where} | {'yes' if r.success else 'NO'} | {steps} |")
    return "\n".join(lines) + "\n"


Place = Callable[[str, list[GuideStep], Any], None]
