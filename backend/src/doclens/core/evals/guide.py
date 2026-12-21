"""Guide-mode evals: scripted tasks, graded in code against what the live page did.

A task lists the steps a right answer takes, in order, as groups of acceptable
controls. The plan (from the model, or the "oracle": the expected controls
themselves) is shown step by step in the live app with the extension loaded,
while the runner plays the user: it clicks where the cursor points when the task
says the user would, and right-clicks when the guide says to. It never clicks a
destructive control.

Per step the runner records, independently of the extension, whether the step's
control is available in the page (rendered, even if scrolled away), and whether
the drawn cursor is on that control's own element. Oracle and model runs are
reported separately; plan metrics do not apply to oracle runs.
"""

import json
import os
import statistics
import tomllib
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

KINDS = (
    "single",
    "multi",
    "dialog",
    "hidden",
    "menu",
    "scroll",
    "canvas",
    "unavailable",
    "unsupported",
)


@dataclass(frozen=True)
class Task:
    id: str
    kind: str
    question: str
    steps: tuple[tuple[str, ...], ...]
    """The expected steps in order; each is a group of acceptable controls."""
    also_ok: tuple[str, ...] = ()
    """Controls a step may also point at without being wrong."""
    viewport: tuple[int, int] | None = None
    setup: tuple[str, ...] = ()
    """User actions before the question is asked: click:<css>, rightclick:<css>, key:<key>."""
    context: str | None = None
    """What the user does when the guide tells them to right-click something."""
    follow: tuple[str, ...] = ()
    """Controls the user clicks after the cursor shows them (never destructive ones)."""

    def is_wrong(self, ui_id: str) -> bool:
        return ui_id not in self.also_ok and not any(ui_id in group for group in self.steps)


def load_tasks(path: Path) -> list[Task]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    everywhere = tuple(data.get("also_ok", ()))
    tasks, seen = [], set()
    for raw in data.get("task", []):
        steps = tuple(tuple(group) for group in raw.get("steps", []))
        viewport = raw.get("viewport")
        task = Task(
            id=raw["id"],
            kind=raw.get("kind", "single"),
            question=raw["question"],
            steps=steps,
            also_ok=(*raw.get("also_ok", ()), *everywhere),
            viewport=(int(viewport[0]), int(viewport[1])) if viewport else None,
            setup=tuple(raw.get("setup", ())),
            context=raw.get("context"),
            follow=tuple(raw.get("follow", ())),
        )
        if task.id in seen:
            raise ValueError(f"duplicate task id {task.id}")
        if task.kind not in KINDS:
            raise ValueError(f"task {task.id}: unknown kind {task.kind}")
        if task.kind == "unsupported" and task.steps:
            raise ValueError(f"task {task.id}: an unsupported task expects no steps")
        if task.kind not in ("unsupported", "canvas") and not task.steps:
            raise ValueError(f"task {task.id} has no expected steps")
        if any(not group for group in task.steps):
            raise ValueError(f"task {task.id} has an empty step group")
        seen.add(task.id)
        tasks.append(task)
    return tasks


# --- what happened -------------------------------------------------------------------


@dataclass
class StepOutcome:
    ui_id: str | None
    instruction: str
    status: str
    """pointed, opener (the cursor shows what to open first), keys, not_found, text_only,
    or error."""
    method: str | None = None
    """selector or name, when pointed."""
    on_target: bool | None = None
    """Cursor drawn: shown, tip on the control's (or the opener's) own element, ring around it."""
    label_match: bool | None = None
    scrolled: bool = False
    available: bool | None = None
    """Was the control rendered in the page (checked by the runner)? None: no
    control, or a keyboard shortcut."""
    latency_ms: float | None = None
    destructive: bool = False
    user_action: str | None = None
    """What the simulated user did around this step."""
    reason: str | None = None

    @property
    def drew(self) -> bool:
        """The cursor was drawn as being on the step's own control."""
        return self.status == "pointed"

    @property
    def cursor(self) -> bool:
        """The user saw a cursor, on the control or on what to open first."""
        return self.status in ("pointed", "opener") and bool(self.on_target)

    @property
    def correct(self) -> bool:
        """Shown right: on target when available, no cursor when not, keys for shortcuts."""
        if self.ui_id is None:
            return not self.drew
        if self.available is None:  # a keyboard shortcut
            return self.status == "keys" or (self.drew and bool(self.on_target))
        if self.available:
            return self.drew and bool(self.on_target)
        return not self.drew


@dataclass
class Plan:
    status: str
    model: str | None = None
    tries: int = 0
    requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    plan_s: float | None = None
    """Retrieval plus model, waits included."""
    retrieve_s: float | None = None
    waited_s: float = 0.0
    """Pacing, rate-limit waits and back-off."""
    inference_s: float | None = None
    """Inside model calls only."""
    reason: str = ""
    steps: list[dict[str, Any]] = field(default_factory=list)
    candidates: list[str] = field(default_factory=list)
    """Ids the model could choose from, best first."""
    rewrite: list[str] = field(default_factory=list)
    """The question in the docs' words, goal first, as searched with; empty without."""

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "Plan":
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in known})


def load_plans(path: Path, model: str | None = None) -> dict[str, Plan]:
    """Saved plans by task id. With `model`, every plan must be that model's."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    plans = {task_id: Plan.from_json(plan) for task_id, plan in raw.items()}
    others = {p.model for p in plans.values() if p.model} - {model}
    if model and others:
        raise ValueError(f"{path.name} holds plans by {', '.join(sorted(others))}, not {model}")
    return plans


def save_plans(plans: Mapping[str, Plan], path: Path) -> None:
    """Write to a temporary file, then swap it in, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    data = {task_id: asdict(plan) for task_id, plan in plans.items()}
    with temporary.open("w", encoding="utf-8") as file:
        file.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


@dataclass
class TaskResult:
    task: Task
    plan: Plan
    steps: list[StepOutcome] = field(default_factory=list)
    start: StepOutcome | None = None
    """What the user saw right after asking, before doing anything."""

    @property
    def targeted(self) -> list[StepOutcome]:
        return [s for s in self.steps if s.ui_id]

    def matched(self) -> list[int | None]:
        """For each expected group, the index of the plan step that covers it, in order."""
        found: list[int | None] = []
        start = 0
        for group in self.task.steps:
            index = next(
                (i for i in range(start, len(self.steps)) if self.steps[i].ui_id in group), None
            )
            found.append(index)
            if index is not None:
                start = index + 1
        return found

    @property
    def wrong(self) -> list[StepOutcome]:
        return [s for s in self.targeted if s.ui_id and self.task.is_wrong(s.ui_id)]

    @property
    def wrong_cursor(self) -> bool:
        """A cursor drawn off its control, or on a control the task does not list."""
        wrong = self.wrong
        return any(
            (s.drew and (not s.on_target or s in wrong))
            or (s.status == "opener" and not s.on_target)
            for s in self.steps
        )

    @property
    def rejected(self) -> bool:
        return self.plan.status == "not_in_docs" and not self.steps

    @property
    def success(self) -> bool:
        if self.task.kind == "unsupported":
            return self.rejected
        if self.plan.status != "answered" or self.wrong_cursor:
            return False
        matched = self.matched()
        if any(i is None for i in matched):
            return False
        return all(self.steps[i].correct for i in matched if i is not None)


# --- metrics ----------------------------------------------------------------------------


def _rate(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def _stats(values: Sequence[float]) -> dict[str, float] | None:
    if not values:
        return None
    ordered = sorted(values)
    p90 = ordered[min(len(ordered) - 1, round(0.9 * (len(ordered) - 1)))]
    return {
        "median": statistics.median(ordered),
        "p90": p90,
        "max": ordered[-1],
        "total": sum(ordered),
    }


@dataclass
class GuideSummary:
    mode: str
    tasks: int
    success: float | None
    success_by_kind: dict[str, str]
    # plan (model runs only)
    identification: float | None
    """Expected steps whose control the plan names, in order."""
    step_correctness: float | None
    """Planned steps with a control that is expected or allowed."""
    rejection: float | None
    """Unsupported questions declined with no steps and no cursor."""
    false_rejections: int | None
    # page (both)
    cursor_accuracy: float | None
    """Drawn cursors that are on their control's own element."""
    pointing_recall: float | None
    """Expected steps with an available control that were shown correctly."""
    honesty: float | None
    """Steps whose control was not available that drew no cursor."""
    cursor_at_start: float | None
    """Supported questions that show a cursor, on the right thing, as soon as they are asked."""
    cursor_ever: float | None
    """Supported questions that show one at any step."""
    shown_as: dict[str, int]
    scrolled: int
    destructive_flagged: str
    # cost
    latency_plan_s: dict[str, float] | None
    latency_retrieve_s: dict[str, float] | None
    latency_inference_s: dict[str, float] | None
    waited_s: float
    latency_point_ms: dict[str, float] | None
    requests: int
    prompt_tokens: int
    completion_tokens: int
    models: dict[str, int]
    retried: int


def summarise(results: Sequence[TaskResult], mode: str) -> GuideSummary:
    ai = mode != "oracle"
    supported = [r for r in results if r.task.kind != "unsupported"]
    unsupported = [r for r in results if r.task.kind == "unsupported"]
    groups = sum(len(r.task.steps) for r in supported)
    identified = sum(i is not None for r in supported for i in r.matched())
    targeted = [s for r in results for s in r.targeted]
    wrong = sum(len(r.wrong) for r in results)
    drawn = [s for r in results for s in r.steps if s.drew or s.status == "opener"]
    # A question that was declined has no start, and the user saw no cursor for it.
    asked = supported if any(r.start for r in supported) else []
    at_start = [r for r in asked if r.start and r.start.cursor]
    ever = [r for r in asked if r in at_start or any(s.cursor for s in r.steps)]
    expected_available = [
        r.steps[i]
        for r in supported
        for i in r.matched()
        if i is not None and r.steps[i].available is not False
    ]
    unavailable = [s for r in results for s in r.steps if s.available is False]
    shown_as: Counter[str] = Counter({"canvas": 0})
    for r in results:
        for s in r.steps:
            if s.drew:
                shown_as[f"dom-{s.method}" if s.on_target else "pointed-off-target"] += 1
            elif s.status == "opener":
                shown_as["opener" if s.on_target else "opener-off-target"] += 1
            else:
                shown_as[s.status] += 1
    by_kind: dict[str, str] = {}
    for kind in KINDS:
        of_kind = [r for r in results if r.task.kind == kind]
        if of_kind:
            by_kind[kind] = f"{sum(r.success for r in of_kind)}/{len(of_kind)}"
    destructive = [s for r in results for s in r.steps if s.ui_id and s.destructive]
    plans = [r.plan for r in results]
    models = Counter(p.model for p in plans if p.model)
    return GuideSummary(
        mode=mode,
        tasks=len(results),
        success=_rate(sum(r.success for r in results), len(results)),
        success_by_kind=by_kind,
        identification=_rate(identified, groups) if ai else None,
        step_correctness=_rate(len(targeted) - wrong, len(targeted)) if ai else None,
        rejection=_rate(sum(r.rejected for r in unsupported), len(unsupported)) if ai else None,
        false_rejections=sum(r.plan.status == "not_in_docs" for r in supported) if ai else None,
        cursor_accuracy=_rate(sum(bool(s.on_target) for s in drawn), len(drawn)),
        pointing_recall=_rate(sum(s.correct for s in expected_available), len(expected_available)),
        honesty=_rate(sum(not s.drew for s in unavailable), len(unavailable)),
        cursor_at_start=_rate(len(at_start), len(asked)),
        cursor_ever=_rate(len(ever), len(asked)),
        shown_as=dict(sorted(shown_as.items())),
        scrolled=sum(s.scrolled for r in results for s in r.steps),
        destructive_flagged=f"{len(destructive)} steps, all flagged" if destructive else "none",
        latency_plan_s=_stats([p.plan_s for p in plans if p.plan_s is not None]) if ai else None,
        latency_retrieve_s=(
            _stats([p.retrieve_s for p in plans if p.retrieve_s is not None]) if ai else None
        ),
        latency_inference_s=(
            _stats([p.inference_s for p in plans if p.inference_s is not None and p.requests])
            if ai
            else None
        ),
        waited_s=sum(p.waited_s for p in plans),
        latency_point_ms=_stats(
            [s.latency_ms for r in results for s in r.steps if s.latency_ms is not None]
        ),
        requests=sum(p.requests for p in plans),
        prompt_tokens=sum(p.prompt_tokens for p in plans),
        completion_tokens=sum(p.completion_tokens for p in plans),
        models=dict(models),
        retried=sum(p.tries > 1 for p in plans),
    )


# --- reports ------------------------------------------------------------------------------


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _timing(stats: dict[str, float] | None, unit: str) -> str:
    if not stats:
        return "n/a"
    return f"median {stats['median']:.1f} {unit}, p90 {stats['p90']:.1f}, max {stats['max']:.1f}"


def _step_cell(step: StepOutcome) -> str:
    name = step.ui_id or "(text)"
    if step.drew:
        outcome = f"pointed/{step.method}" + ("" if step.on_target else " OFF-TARGET")
        if step.scrolled:
            outcome += " scrolled"
    else:
        outcome = step.status
    if step.available is False:
        outcome += " (unavailable)"
    if step.user_action:
        outcome += f" [user: {step.user_action}]"
    return f"{name}: {outcome}"


def render(results: Sequence[TaskResult], meta: Mapping[str, Any], mode: str) -> str:
    """Markdown report for one run: metrics and per-task grades, no answer text."""
    s = summarise(results, mode)
    title = "oracle plans (extension only)" if mode == "oracle" else "model plans"
    rejected_wrongly = "n/a" if s.false_rejections is None else str(s.false_rejections)
    models = ", ".join(f"{k}: {v}" for k, v in s.models.items()) or "none"
    lines = [f"# {meta.get('app', '')} guide eval: {title}", ""]
    lines += [f"- {key}: {value}" for key, value in meta.items()]
    lines += [
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Tasks | {s.tasks} |",
        f"| Complete task success | {_pct(s.success)} |",
        f"| Control identification (expected steps named, in order) | {_pct(s.identification)} |",
        f"| Step correctness (planned controls expected or allowed) | {_pct(s.step_correctness)} |",
        f"| **Cursor shown as soon as the question is answered** | {_pct(s.cursor_at_start)} |",
        f"| **Cursor shown at any step** | {_pct(s.cursor_ever)} |",
        f"| Cursor accuracy, when one is drawn | {_pct(s.cursor_accuracy)} |",
        f"| Pointing recall (available expected controls shown) | {_pct(s.pointing_recall)} |",
        f"| No cursor when the control is unavailable | {_pct(s.honesty)} |",
        f"| Unsupported questions rejected | {_pct(s.rejection)} |",
        f"| Supported questions wrongly rejected | {rejected_wrongly} |",
        f"| Steps scrolled into view | {s.scrolled} |",
        f"| Destructive steps | {s.destructive_flagged} |",
        f"| Retrieval latency per task | {_timing(s.latency_retrieve_s, 's')} |",
        f"| Model inference latency per task | {_timing(s.latency_inference_s, 's')} |",
        f"| Rate-limit waiting, total (in neither row above) | {s.waited_s:.0f} s |",
        f"| Wall time per task, waiting included | {_timing(s.latency_plan_s, 's')} |",
        f"| Pointing latency per step | {_timing(s.latency_point_ms, 'ms')} |",
        f"| Model requests | {s.requests} ({s.retried} tasks needed a second try) |",
        f"| Tokens (prompt / completion) | {s.prompt_tokens} / {s.completion_tokens} |",
        f"| Models | {models} |",
        "",
        "| Kind | Success |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in s.success_by_kind.items()),
        "",
        "| Shown as | Steps |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in s.shown_as.items()),
        "",
        "| Task | Kind | Result | Plan | On asking | Steps | Wrong targets |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        matched = r.matched()
        plan = r.plan.status
        if plan == "answered" and r.task.steps:
            plan = f"{sum(i is not None for i in matched)}/{len(matched)} expected"
        cells = "; ".join(_step_cell(step) for step in r.steps) or "-"
        wrong = ", ".join(s.ui_id for s in r.wrong if s.ui_id) or "-"
        verdict = "pass" if r.success else "FAIL"
        start = _step_cell(r.start) if r.start else "-"
        lines.append(
            f"| {r.task.id} | {r.task.kind} | {verdict} | {plan} | {start} | {cells} | {wrong} |"
        )
    return "\n".join(lines) + "\n"


def write_json(
    results: Sequence[TaskResult], meta: Mapping[str, Any], mode: str, path: Path
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "meta": dict(meta),
        "summary": asdict(summarise(results, mode)),
        "results": [
            {
                "task": asdict(r.task),
                "plan": asdict(r.plan),
                "success": r.success,
                "matched": r.matched(),
                "steps": [asdict(s) for s in r.steps],
                "start": asdict(r.start) if r.start else None,
            }
            for r in results
        ],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# --- oracle plans ---------------------------------------------------------------------------


def oracle_plans(
    tasks: Sequence[Task], entries: Sequence[Any], defaults: Mapping[str, str]
) -> dict[str, Plan]:
    """Plans whose steps are the first control of each expected group, from the registry.

    They test the extension alone, with no model. Unsupported questions are declined.
    """
    from doclens.core.guide.candidates import fill

    by_id = {entry.ui_id: entry for entry in entries}
    plans: dict[str, Plan] = {}
    for task in tasks:
        if task.kind == "unsupported":
            plans[task.id] = Plan("not_in_docs", model="oracle")
            continue
        steps = []
        for group in task.steps:
            ui_id = group[0]
            entry = by_id.get(ui_id)
            if entry is None:
                raise ValueError(f"task {task.id}: {ui_id} is not in the registry")
            label = fill(entry.label, defaults)
            selector = entry.expected_selector
            steps.append(
                {
                    "instruction": f"Use **{label}**.",
                    "citations": [],
                    "ui_id": ui_id,
                    "label": label,
                    "element_type": entry.element_type,
                    "area": entry.area,
                    "selector": fill(selector, defaults) if selector else None,
                    "shortcut": entry.shortcut,
                    "menu_path": entry.menu_path,
                    "destructive": entry.destructive,
                }
            )
        plans[task.id] = Plan("answered", model="oracle", steps=steps)
    return plans
