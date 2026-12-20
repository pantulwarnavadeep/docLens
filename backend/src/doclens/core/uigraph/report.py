"""What an exploration found, what it left alone, and everything it did."""

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from doclens.core.uigraph.explore import Found, Replayed

Named = Mapping[str, tuple[str, str, str]]
"""Controls the app is known to have, from its source: id -> (CSS, label, area)."""


def _cell(value: object) -> str:
    return " ".join(str(value).split()).replace("|", "/")


def _table(head: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return [*lines, *("| " + " | ".join(map(_cell, row)) + " |" for row in rows), ""]


def totals(found: Found, again: Sequence[Replayed], named: Named) -> dict[str, Any]:
    graph, kinds = found.graph, Counter(v.kind for v in found.verdicts.values())
    reached = sum(found.marks.get(css) is not None for css, _, _ in named.values())
    pressed = [p for p in found.presses if not p.result.startswith("not pressed")]
    good = sum(r.ok for r in again)
    return {
        "screens": len(graph.screens),
        "controls": len(graph.controls) - kinds["not a control"],
        "steps": len(graph.steps),
        "clicks made": len(pressed),
        "clicks skipped because the control was not reached": len(found.presses) - len(pressed),
        "controls refused as dangerous (never pressed)": kinds["refused"],
        "controls left alone (not on the allow list, or disabled)": kinds["left alone"],
        "clicks that changed the project": sum(p.project != "unchanged" for p in pressed),
        "requests blocked": sum(len(p.blocked) for p in pressed),
        "controls known from the source that are in the graph": f"{reached} of {len(named)}",
        "screens reached again in a new session": f"{good} of {len(again)}",
    }


def render(
    found: Found,
    again: Sequence[Replayed],
    named: Named,
    areas: Sequence[tuple[str, str]],
    meta: Mapping[str, Any],
) -> str:
    graph = found.graph
    lines = ["# UI exploration", ""]
    lines += [f"- {key}: {value}" for key, value in {**meta, **totals(found, again, named)}.items()]
    lines += ["", "## Coverage by part of the window", ""]
    rows = []
    for area in [*(name for name, _ in areas), None]:
        keys = [k for k in graph.controls if found.areas.get(k) == area]
        kinds = Counter(found.verdicts[k].kind for k in keys)
        controls = len(keys) - kinds["not a control"]
        row = (area or "Elsewhere", controls, kinds["press"], kinds["refused"])
        rows.append((*row, kinds["left alone"]))
    lines += _table(["Part", "Controls", "Opened", "Refused", "Left alone"], rows)

    lines += ["## Controls known from the source, by area", ""]
    by_area: dict[str, list[tuple[str, bool]]] = {}
    for css, label, area in named.values():
        by_area.setdefault(area, []).append((label, css in found.marks))
    lines += _table(
        ["Area", "In the graph", "Not in the graph"],
        [
            (
                area,
                f"{sum(there for _, there in entries)} of {len(entries)}",
                ", ".join(label for label, there in entries if not there) or "-",
            )
            for area, entries in sorted(by_area.items())
        ],
    )

    lines += ["## Screens", "", "Seen again: the same controls appeared in a new session.", ""]
    replayed = {r.name: r for r in again}
    rows = []
    for screen in graph.screens.values():
        r = replayed.get(screen.name)
        rows.append((screen.name, len(screen.controls), "start" if r is None else r))
    lines += _table(["Screen", "Controls", "Seen again"], rows)

    refused = [
        (graph.controls[k], found.areas.get(k, "-"), v.why)
        for k, v in found.verdicts.items()
        if v.kind == "refused"
    ]
    lines += ["## Refused: never pressed", ""]
    lines += _table(["Control", "Part", "Why"], sorted(refused, key=str))

    lines += ["## Action log", "", "Every click that was made or tried, in order.", ""]
    lines += _table(
        ["#", "Screen", "Action", "Control", "Allowed because", "Result", "Project", "Blocked"],
        [
            (n, p.screen, p.action, p.control, p.why, p.result, p.project, "; ".join(p.blocked))
            for n, p in enumerate(found.presses, 1)
        ],
    )
    return "\n".join(lines).rstrip() + "\n"
