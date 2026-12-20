"""Grade a UI map from the extension against what Chrome says is on the page.

Coverage is the share of visible controls in Chrome's accessibility tree that the map
also lists as visible. The map may list more: things that only react to the mouse are
not controls to Chrome. What reacts to a click and is in neither list is reported too.
"""

import re
import statistics
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Control:
    place: str
    """Child numbers from the top of the page: the element's identity here."""
    role: str
    name: str
    tag: str
    box: tuple[float, float, float, float]


@dataclass(frozen=True)
class Truth:
    controls: Mapping[str, Control]
    """Visible controls in the accessibility tree, by place."""
    reacts: Mapping[str, tuple[str, list[str]]]
    """Visible elements with their own click listeners: place -> (what, events)."""


@dataclass
class StateResult:
    """One state of the app, such as "Export dialog open"."""

    state: str
    layout: str
    truth: int
    captured: int
    missed: list[str] = field(default_factory=list)
    flagged_hidden: list[str] = field(default_factory=list)
    """In the map, but marked hidden although Chrome shows it."""
    extra: int = 0
    """Visible controls in the map that Chrome does not call controls."""
    hidden: int = 0
    """Controls in the map that are marked hidden."""
    unnamed: int = 0
    by_nearby: int = 0
    """Named by the text beside them."""
    names_compared: int = 0
    wrong_names: list[str] = field(default_factory=list)
    over_tooltip: list[str] = field(default_factory=list)
    """Chrome names these by their tooltip; the map uses a label it can see, and keeps both."""
    boxes_compared: int = 0
    wrong_boxes: list[str] = field(default_factory=list)
    unlisted_clicks: list[str] = field(default_factory=list)
    """React to a click, hold no listed control and are not part of one."""
    unresolved: int = 0
    """Map elements whose own CSS path did not lead back to one element."""
    look_alikes: list[str] = field(default_factory=list)
    """Visible controls that read the same as another one: nothing tells them apart."""
    visible: int = 0
    ms: int = 0
    size: int = 0
    over_cap: int = 0

    @property
    def coverage(self) -> float | None:
        return self.captured / self.truth if self.truth else None


def flat(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return " ".join(re.findall(r"[^\W_]+", text))


def same_name(ours: str, chromes: str) -> bool:
    """Equal apart from icons, case and key hints. An ellipsis in ours stands for the user's
    own text, or for the end of a long name: what is left must be in Chrome's, in order."""
    a, b = flat(ours), flat(chromes)
    if a == b:
        return True
    if "…" in ours:
        pieces = [re.escape(p) for p in map(flat, ours.split("…")) if p]
        return re.search(".*".join(pieces), b) is not None
    return bool(a) and re.search(rf"\b{re.escape(a)}\b", b) is not None


def _apart(a: Sequence[float], box: Mapping[str, float]) -> float:
    return max(abs(x - box[k]) for x, k in zip(a, "xywh", strict=True))


def compare(
    state: str,
    layout: str,
    ui_map: Mapping[str, Any],
    places: Sequence[str | None],
    truth: Truth,
    tolerance: float = 1.5,
) -> StateResult:
    elements = ui_map["elements"]
    ours = {p: e for p, e in zip(places, elements, strict=True) if p is not None}
    controls = [e for e in elements if e["kind"] == "control"]
    result = StateResult(state, layout, len(truth.controls), 0)
    for place, control in truth.controls.items():
        label = f'{control.role} "{control.name[:40]}" <{control.tag}>'
        mine = ours.get(place)
        if mine is None:
            result.missed.append(label)
            continue
        if not mine["visible"]:
            result.flagged_hidden.append(label)
            continue
        result.captured += 1
        if control.name and not mine.get("userContent"):
            result.names_compared += 1
            if not same_name(mine["name"], control.name):
                tooltip = mine["name"] and same_name(mine.get("title") or "", control.name)
                differs = result.over_tooltip if tooltip else result.wrong_names
                differs.append(f'{label}: "{mine["name"][:40]}" ({mine["nameFrom"]})')
        # A field drawn as its label has the label's box on purpose; frames have their own origin.
        if min(control.box[2:]) > 1 and "/f" not in place:
            result.boxes_compared += 1
            if _apart(control.box, mine["box"]) > tolerance:
                result.wrong_boxes.append(f"{label}: {control.box} / {mine['box']}")
    listed = {p for p, e in ours.items() if e["visible"] and e["kind"] != "heading"}
    result.extra = sum(1 for e in controls if e["visible"]) - result.captured
    result.hidden = sum(1 for e in controls if not e["visible"])
    result.unnamed = sum(1 for e in controls if e["visible"] and not e["name"])
    result.by_nearby = sum(1 for e in controls if e["visible"] and e["nameFrom"] == "near")
    alike: dict[tuple, int] = defaultdict(int)
    shown = [e for e in controls if e["visible"]]
    reading = lambda e: (  # noqa: E731
        e["role"],
        e["name"],
        e.get("title"),
        e["nearbyText"],
        tuple(e["parentPath"]),
    )
    for e in shown:
        alike[reading(e)] += 1
    result.visible = len(shown)
    result.look_alikes = [
        f'{e["role"]} "{e["name"]}" in {" > ".join(e["parentPath"]) or "the page"}'
        for e in shown
        if alike[reading(e)] > 1
    ]
    for place, (what, events) in truth.reacts.items():
        around = any(place == p or place.startswith(f"{p}/") for p in listed)
        holds = any(p.startswith(f"{place}/") for p in listed)
        if not around and not holds:
            result.unlisted_clicks.append(f"{what} ({', '.join(events)})")
    result.unresolved = sum(1 for p in places if p is None)
    result.ms, result.size = ui_map["ms"], len(elements)
    result.over_cap = ui_map["omitted"]["overCap"]
    return result


def totals(results: Sequence[StateResult]) -> dict[str, Any]:
    truth, captured = sum(r.truth for r in results), sum(r.captured for r in results)
    shown = sum(r.visible for r in results)
    names, boxes = sum(r.names_compared for r in results), sum(r.boxes_compared for r in results)
    return {
        "states": len(results),
        "visible_controls": truth,
        "captured": captured,
        "coverage": captured / truth if truth else None,
        "worst_state": min((r.coverage for r in results if r.truth), default=None),
        "name_agreement": 1 - sum(len(r.wrong_names) for r in results) / names if names else None,
        "box_agreement": 1 - sum(len(r.wrong_boxes) for r in results) / boxes if boxes else None,
        "unnamed": sum(r.unnamed for r in results),
        "told_apart": 1 - sum(len(r.look_alikes) for r in results) / shown if shown else None,
        "ms_median": statistics.median(r.ms for r in results) if results else None,
        "ms_max": max((r.ms for r in results), default=None),
    }


def render(results: Sequence[StateResult], meta: Mapping[str, Any]) -> str:
    sums = totals(results)
    pct = lambda v: "n/a" if v is None else f"{v:.1%}"  # noqa: E731
    lines = ["# UI map coverage", ""]
    lines += [f"- {key}: {value}" for key, value in meta.items()]
    lines += [
        "",
        f"**{sums['captured']} of {sums['visible_controls']} visible controls captured "
        f"({pct(sums['coverage'])}), over {sums['states']} states.** "
        f"Worst state: {pct(sums['worst_state'])}.",
        "",
        f"- Names that agree with Chrome's: {pct(sums['name_agreement'])}",
        f"- Boxes within 1.5 px of Chrome's: {pct(sums['box_agreement'])}",
        f"- Controls that read differently from every other one: {pct(sums['told_apart'])}",
        f"- Visible controls left without a name: {sums['unnamed']}",
        f"- Time to build: median {sums['ms_median']} ms, longest {sums['ms_max']} ms",
        "",
        "The same control is counted once in every state it is visible in.",
        "",
        "| State | Layout | Controls | Captured | Extra | Hidden, listed | Named by nearby text "
        "| No name | ms |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {r.state} | {r.layout} | {r.truth} | {r.captured} ({pct(r.coverage)}) | {r.extra} "
        f"| {r.hidden} | {r.by_nearby} | {r.unnamed} | {r.ms} |"
        for r in results
    ]
    for title, pick in (
        ("Missed", lambda r: r.missed),
        ("Listed as hidden, but shown", lambda r: r.flagged_hidden),
        ("Names that differ", lambda r: r.wrong_names),
        ("Named by a visible label where Chrome uses the tooltip", lambda r: r.over_tooltip),
        ("Boxes that differ", lambda r: r.wrong_boxes),
        ("Read the same as another control", lambda r: r.look_alikes),
        ("React to a click, but are not listed", lambda r: r.unlisted_clicks),
    ):
        found: dict[str, list[str]] = {}
        for r in results:
            for item in dict.fromkeys(pick(r)):
                found.setdefault(item, []).append(r.state)
        lines += ["", f"## {title}", ""]
        lines += [
            f"- {item.replace('|', '/')} — {len(where)} states, first: {where[0]}"
            for item, where in found.items()
        ] or ["None."]
    return "\n".join(lines) + "\n"
