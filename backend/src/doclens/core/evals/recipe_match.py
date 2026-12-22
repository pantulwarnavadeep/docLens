"""Does a question find the right recipe, or none when there is none (R3)?

Each case is a match task's question, or the other ways of asking for it in
`wording.toml`, or a recording's; the right recipe is the one with the task's id, and none
for a task no working recipe covers. The reranker's scores are kept, so the bar and the
margin can be tried after one pass: set them on the docs-worded questions ("original"),
and read the everyday and short ones as the test.

As in the guide: the question alone first, with no model; if no recipe is clear, the
question with its rewrite (its goal and queries in the docs' words), when one was made.
"""

import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from doclens.core.evals.wording import KINDS, Case
from doclens.core.recipes.find import Found

BARS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
MARGINS = (0.0, 0.05, 0.1, 0.2)


@dataclass(frozen=True)
class Outcome:
    case: Case
    want: str | None
    """The recipe the case asks for; None: no working recipe covers it."""
    found: Found
    """With the question alone."""
    seconds: float
    rewritten: Found | None = None
    """With the question and its rewrite; None: not rewritten."""

    def chosen(self, bar: float, margin: float) -> str | None:
        alone = _clear(self.found, bar, margin)
        if alone or self.rewritten is None:
            return alone
        return _clear(self.rewritten, bar, margin)

    def without_model(self, bar: float, margin: float) -> bool:
        return _clear(self.found, bar, margin) is not None

    def grade(self, bar: float, margin: float) -> str:
        """right, wrong (another recipe), missed (none, though one fits) or declined (none,
        rightly)."""
        chosen = self.chosen(bar, margin)
        if chosen is None:
            return "missed" if self.want else "declined"
        return "right" if chosen == self.want else "wrong"


def _clear(found: Found, bar: float, margin: float) -> str | None:
    """The best recipe if it clears the bar and the next by the margin."""
    if not found.ranked:
        return None
    (top, score), second = found.ranked[0], found.ranked[1][1] if len(found.ranked) > 1 else 0.0
    return top if score >= bar and score - second >= margin else None


def tally(outcomes: Iterable[Outcome], bar: float, margin: float) -> dict[str, int]:
    counts = dict.fromkeys(("right", "wrong", "missed", "declined"), 0)
    for outcome in outcomes:
        counts[outcome.grade(bar, margin)] += 1
    return counts


def by_kind(outcomes: Sequence[Outcome]) -> dict[str, list[Outcome]]:
    kinds = {k: [o for o in outcomes if o.case.kind == k] for k in KINDS}
    return {k: v for k, v in kinds.items() if v}


def render(outcomes: Sequence[Outcome], bar: float, margin: float, meta: Mapping[str, str]) -> str:
    kinds = by_kind(outcomes)
    lines = ["# Questions matched with recipes", ""]
    lines += [f"- {key}: {value}" for key, value in meta.items()]
    seconds = [o.seconds for o in outcomes]
    lines += [f"- time per question: median {statistics.median(seconds):.2f} s"]
    alone = sum(o.without_model(bar, margin) for o in outcomes)
    lines += [f"- a recipe chosen with no model call: {alone} of {len(outcomes)}", ""]
    lines += [
        f"## At bar {bar} and margin {margin}",
        "",
        "| Asked | Cases | Right | Wrong | Missed | Declined |",
        "|---|---|---|---|---|---|",
    ]
    for kind, some in kinds.items():
        t = tally(some, bar, margin)
        lines.append(
            f"| {kind} | {len(some)} | "
            + " | ".join(str(t[k]) for k in ("right", "wrong", "missed", "declined"))
            + " |"
        )
    lines += ["", "## Other bars and margins", "", "right / wrong of the cases of each kind", ""]
    lines += ["| Bar | Margin | " + " | ".join(kinds) + " |", "|---|---|" + "---|" * len(kinds)]
    for b in BARS:
        for m in MARGINS:
            cells = []
            for some in kinds.values():
                t = tally(some, b, m)
                cells.append(f"{t['right']} / {t['wrong']}")
            lines.append(f"| {b} | {m} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Each question",
        "",
        "| Task | Asked | Question | Want | Best three | Result |",
        "|---|---|---|---|---|---|",
    ]
    for o in outcomes:
        best = ", ".join(f"{i} {s:.2f}" for i, s in o.found.ranked[:3])
        if o.rewritten is not None:
            best += "; rewritten: " + ", ".join(f"{i} {s:.2f}" for i, s in o.rewritten.ranked[:3])
        lines.append(
            f"| {o.case.task} | {o.case.kind} | {o.case.question} | {o.want or '-'} | {best}"
            f" | {o.grade(bar, margin)} |"
        )
    return "\n".join(lines) + "\n"
