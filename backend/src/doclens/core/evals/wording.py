"""Is a question understood however it is put?

For each way of asking, two things decide before any answer is written whether the user
can be guided: the right control must be among those the model may pick from, and the
best excerpt must clear the "not in the docs" bar. Both are checked here, with the
question put in the docs' words first or not. Only that step calls a model.

The ways of asking come from two places:

- `evals/<app>/wording.toml`: the match tasks put in everyday and in short words. Written
  by the developer after seeing the tasks, so a probe, not a fair test;
- recordings from the DevTools panel: the user's own words for a task, and the control its
  last click was on (not a thing of the user's own, such as a clip).
"""

import statistics
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from doclens.core.evals.match import KEY, MatchTask, best_rank, entries_for
from doclens.core.guide.catalog import Catalog
from doclens.core.guide.plan import GuideEngine

KINDS = ("original", "everyday", "short", "recorded", "not covered")


@dataclass(frozen=True)
class Case:
    task: str
    kind: str
    question: str
    want: tuple[str, ...]
    """Any of these is the right control; empty when the docs do not cover the task."""
    names: Mapping[str, str] = field(default_factory=dict)


def cases_from_file(path: Path, tasks: Sequence[MatchTask]) -> list[Case]:
    """Each match task as asked, and in the file's other words for it."""
    by_id = {t.id: t for t in tasks}
    other = {raw["id"]: raw for raw in tomllib.loads(path.read_text(encoding="utf-8"))["task"]}
    unknown = set(other) - set(by_id)
    if unknown:
        raise ValueError(f"no match task called {', '.join(sorted(unknown))}")
    cases = []
    for task in tasks:
        if not task.want:
            cases.append(Case(task.id, "not covered", task.question, ()))
            continue
        want, names = task.want[-1], task.names
        cases.append(Case(task.id, "original", task.question, want, names))
        for kind in ("everyday", "short"):
            if question := other.get(task.id, {}).get(kind):
                cases.append(Case(task.id, kind, question, want, names))
    return cases


def cases_from_recording(data: Mapping[str, Any]) -> list[Case]:
    """The recorded tasks of a DevTools export, one case for each way of asking."""
    if data.get("doclens") != "recording":
        raise ValueError("this is not a DocLens recording")
    controls = data.get("controls", {})
    cases = []
    for n, task in enumerate(data.get("tasks", []), 1):
        mine = [s for s in task["steps"] if not controls.get(s["control"], {}).get("userContent")]
        if not mine:
            continue
        want = (KEY + mine[-1]["control"],)
        cases += [Case(f"recorded-{n}", "recorded", asked, want) for asked in task["asked"]]
    return cases


@dataclass(frozen=True)
class Probe:
    case: Case
    rank: int | None
    """Of the right control among those offered, from 1; None: not offered."""
    best: float
    declined: bool
    """The best excerpt is below the bar: no model would be asked."""
    known: bool
    """The catalogue knows the right control at all."""
    rewrite: tuple[str, ...] = ()


def probe(cases: Sequence[Case], engine: GuideEngine, app: str) -> list[Probe]:
    catalog: Catalog = engine.catalog
    found = []
    for case in cases:
        ranked, rewrite = engine.search(app, case.question)
        chosen, _ = engine.choose(case.question, ranked, None, rewrite)
        ids = [e.ui_id for e in chosen]
        best = ranked[0].rerank_score if ranked else 0.0
        known = any(entries_for(gold, catalog, case.names) for gold in case.want)
        found.append(
            Probe(
                case,
                best_rank(case.want, ids, catalog, case.names) if case.want else None,
                round(best, 4),
                best < engine.min_score,
                known,
                rewrite.texts if rewrite else (),
            )
        )
    return found


def totals(probes: Sequence[Probe]) -> dict[str, dict[str, Any]]:
    by_kind: dict[str, dict[str, Any]] = {}
    for kind in KINDS:
        got = [p for p in probes if p.case.kind == kind]
        if not got:
            continue
        offered = lambda k, got=got: sum(p.rank is not None and p.rank <= k for p in got)  # noqa: E731
        by_kind[kind] = {
            "asked": len(got),
            "offered@10": offered(10),
            "offered@40": offered(40),
            "declined": sum(p.declined for p in got),
            "unknown control": sum(bool(p.case.want) and not p.known for p in got),
            "median best score": round(statistics.median(p.best for p in got), 3),
        }
    return by_kind


def render(probes: Sequence[Probe], meta: Mapping[str, Any]) -> str:
    lines = [f"# Wording: {meta['app']} {meta['version']}", ""]
    lines += [f"- {k}: {v}" for k, v in meta.items() if k not in ("app", "version")]
    lines += [
        "",
        "Offered: the right control is among the first N the model may pick from."
        ' Declined: the best excerpt is below the "not in the docs" bar, so no model is asked;'
        ' for "not covered" tasks that is right, for the others wrong.',
        "",
        "| asked | ways | offered @10 | offered @40 | declined | control unknown | median best |",
        "|---|---|---|---|---|---|---|",
    ]
    for kind, t in totals(probes).items():
        lines.append(
            f"| {kind} | {t['asked']} | {t['offered@10']} | {t['offered@40']} | {t['declined']}"
            f" | {t['unknown control']} | {t['median best score']} |"
        )
    lines += ["", "## Each way of asking", ""]
    lines += [
        "| task | asked | question | offered at | best | searched also as |",
        "|---|---|---|---|---|---|",
    ]
    for p in probes:
        at = "—" if not p.case.want else (str(p.rank) if p.rank else "no")
        also = "; ".join(p.rewrite).replace("|", "/")
        question = p.case.question.replace("|", "/")
        lines.append(f"| {p.case.task} | {p.case.kind} | {question} | {at} | {p.best} | {also} |")
    return "\n".join(lines) + "\n"
