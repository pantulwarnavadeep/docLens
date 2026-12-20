"""Grade how well saved elements are found again after a reload or a changed page.

The check knows which element each one really is, without using the extension's
locators. Finding another element counts as wrong, also when the right one is gone.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Answer:
    """One saved element, after the change."""

    name: str
    truth: str
    """`here`, `gone` (removed from the page) or `unknown` (cannot be told)."""
    status: str
    """What the extension said: `found`, `unsure` or `lost`."""
    same: bool
    """It found the very same element."""
    css: str
    """Where the saved CSS path alone leads: `right`, `wrong` or `none`."""
    healed: bool = False
    """The extension replaced locators that had stopped fitting."""


@dataclass
class Tally:
    change: str
    here: int = 0
    right: int = 0
    unsure: int = 0
    lost: int = 0
    gone: int = 0
    unknown: int = 0
    wrong: int = 0
    """Another element, whether the right one was there or gone."""
    css_right: int = 0
    css_wrong: int = 0
    broken: int = 0
    """Still there, but the saved CSS path no longer leads to it."""
    repaired: int = 0
    """Of `broken`: found, with new locators saved."""
    faults: dict[str, list[str]] = field(default_factory=dict)
    """What went wrong -> the states it was seen in."""

    def add(self, state: str, answers: Iterable[Answer]) -> None:
        for a in answers:
            if a.truth == "unknown":
                self.unknown += 1
                continue
            self.css_wrong += a.css == "wrong"
            found = a.status == "found"
            if a.truth == "gone":
                self.gone += 1
                if found:
                    self._fault("wrong", a, state)
                continue
            self.here += 1
            self.css_right += a.css == "right"
            right = found and a.same
            self.right += right
            if a.css != "right":
                self.broken += 1
                self.repaired += right and a.healed
            if not right:
                self._fault("wrong" if found else a.status, a, state)

    def _fault(self, what: str, a: Answer, state: str) -> None:
        setattr(self, what, getattr(self, what) + 1)
        gone = " (gone from the page)" if a.truth == "gone" else ""
        self.faults.setdefault(f"{what}: {a.name}{gone}", []).append(state)


def share(part: int, whole: int) -> str:
    return f"{part / whole:.1%}" if whole else "n/a"


def render(tallies: Sequence[Tally], meta: Mapping[str, Any]) -> str:
    lines = ["# Finding saved elements again", ""]
    lines += [f"- {key}: {value}" for key, value in meta.items()]
    lines += [
        "",
        "| Change | Elements | Found again | Wrong element | Unsure | Not found "
        "| Repaired | Saved CSS path alone |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for t in tallies:
        lines.append(
            f"| {t.change} | {t.here} | {t.right} ({share(t.right, t.here)}) "
            f"| {t.wrong} ({share(t.wrong, t.here + t.gone)}) | {t.unsure} | {t.lost} "
            f"| {t.repaired} of {t.broken} ({share(t.repaired, t.broken)}) "
            f"| {share(t.css_right, t.here)} right, {t.css_wrong} wrong |"
        )
    lines += [
        "",
        "An element is counted once in every state it was saved in. Wrong: another element was",
        "taken for it. Repaired: its CSS path had stopped working, it was found by other evidence",
        "and its locators were renewed.",
    ]
    for t in tallies:
        notes = []
        if t.gone:
            ok = t.gone - sum(len(s) for f, s in t.faults.items() if f.endswith("the page)"))
            notes.append(f"{t.gone} elements were gone; {ok} were rightly not found.")
        if t.unknown:
            notes.append(f"{t.unknown} could not be checked, since the page itself differed there.")
        if notes or t.faults:
            lines += ["", f"## {t.change}", "", *notes]
            lines += ["", *_faults(t)] if t.faults else []
    return "\n".join(lines) + "\n"


def _faults(t: Tally) -> list[str]:
    ranked = sorted(t.faults.items(), key=lambda f: (not f[0].startswith("wrong"), -len(f[1])))
    lines = [
        f"- {what.replace('|', '/')} — {len(states)} times, first: {states[0]}"
        for what, states in ranked[:40]
    ]
    if len(ranked) > 40:
        lines.append(f"- and {len(ranked) - 40} more")
    return lines
