"""Tag controls of a live app in the DevTools panel, reload, and check what the tags find.

Picking is done with the real mouse in the real panel. Which element is the right one is
decided by the app's own list of CSS selectors, which the extension never sees: the cursor
that `Show` draws has to stand on that element.
"""

import contextlib
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from doclens.core.evals.devtools import Panel, PanelError
from doclens.core.evals.guide_live import drawn_on

Send = Callable[[Mapping[str, Any]], dict[str, Any]]

# What the app gets to see of the mouse and the keys while its controls are picked.
_LISTEN = """() => {
  window.__seen = [];
  for (const kind of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click', 'keydown'])
    document.addEventListener(kind, (e) => window.__seen.push(kind), true);
}"""
_SEEN = "() => window.__seen.splice(0).length"
_BOX = """(css) => {
  const all = document.querySelectorAll(css);
  if (all.length !== 1) return null;
  const { x, y, width, height } = all[0].getBoundingClientRect();
  return { x, y, width, height };
}"""
_ON = """([css, x, y]) => {
  const hit = document.elementFromPoint(x, y);
  return !!hit && document.querySelector(css).contains(hit);
}"""
_AT_TOP = """(css) => {
  const e = document.querySelector(css);
  const r = e.getBoundingClientRect();
  for (const fy of [0.5, 0.2, 0.8]) for (const fx of [0.5, 0.2, 0.8]) {
    const [x, y] = [r.x + r.width * fx, r.y + r.height * fy];
    if (e.contains(document.elementFromPoint(x, y))) return [x, y];
  }
  return null;
}"""


@dataclass(frozen=True)
class Target:
    """A control to tag. `css` fits only this element, and `opener` brings it on screen."""

    label: str
    css: str
    opener: str | None = None


@dataclass
class Result:
    target: Target
    said: str = ""
    """What the panel called the element."""
    seen: int = 0
    """Mouse and key events the app got while it was picked. Should be none."""
    after: dict[str, str] = field(default_factory=dict)
    """For each check: the status the panel showed."""
    right: dict[str, bool] = field(default_factory=dict)
    """For each check: did `Show` draw the cursor on this element?"""

    @property
    def expected(self) -> str:
        """After a reload every dialog is closed."""
        return "hidden" if self.target.opener else "ready"

    def ok(self) -> bool:
        known = bool(self.after) and all(s == self.expected for s in self.after.values())
        return known and all(self.right.get(c) for c in self.after) and self.seen == 0


def tag_all(panel: Panel, targets: Iterable[Target]) -> list[Result]:
    page = panel.page
    page.evaluate(_LISTEN)
    results = []
    for target in targets:
        if target.opener:
            page.click(target.opener, timeout=4000)
            page.wait_for_selector(target.css, timeout=4000)
        page.locator(target.css).scroll_into_view_if_needed()
        point = page.evaluate(_AT_TOP, target.css)
        if point is None:
            raise RuntimeError(f"{target.label}: something is drawn over {target.css}")
        page.evaluate(_SEEN)
        panel.pick(*point)
        result = Result(target, panel.form(), page.evaluate(_SEEN))
        panel.save(target.label, notes="made by tag-eval")
        results.append(result)
        if target.opener:
            page.keyboard.press("Escape")
    return results


def check(panel: Panel, send: Send, results: Sequence[Result], name: str) -> None:
    """Read the panel's word for each tag, then have each one shown and see where that is."""
    page = panel.page
    expected = {r.target.label: r.expected for r in results}
    # The app may still be loading the project. The panel looks again by itself.
    each = "Object.entries(args[0]).every(([l, s]) => row(l)?.dataset.status === s)"
    with contextlib.suppress(PanelError):  # the table says what was shown instead
        panel.wait(f"return {each}", expected)
    shown = panel.tags()
    for r in results:
        r.after[name] = shown.get(r.target.label, "no tag")
    ids = {t["label"]: t["id"] for t in send({"kind": "doclens:tag-list"})["tags"]}
    for r in results:
        if r.target.opener:
            page.click(r.target.opener, timeout=4000)
            page.wait_for_selector(r.target.css, timeout=4000)
        drawn = send({"kind": "doclens:tag-show", "id": ids[r.target.label]}).get("drawn") or {}
        box, tip = page.evaluate(_BOX, r.target.css), drawn.get("tip") or {"x": -1, "y": -1}
        on_tip = page.evaluate(_ON, [r.target.css, tip["x"], tip["y"]])
        r.right[name] = box is not None and drawn_on(drawn, box) and on_tip
        send({"kind": "doclens:tag-show"})
        if r.target.opener:
            page.keyboard.press("Escape")


def remove_all(panel: Panel, results: Sequence[Result]) -> None:
    for r in results:
        panel.click("Remove", r.target.label)
        panel.click("Remove this tag", r.target.label)
    panel.wait("return !document.querySelector('.tags > li')")


def render(results: Sequence[Result], meta: Mapping[str, Any]) -> str:
    checks = list(results[0].after) if results else []
    lines = ["# Tags found again", "", *(f"- {key}: {value}" for key, value in meta.items())]
    lines += [
        "",
        "| Tag | The panel calls it | " + " | ".join(checks) + " | Events the app got |",
        "|---|---|" + "---|" * (len(checks) + 1),
    ]
    for r in results:
        cells = [f"{r.after[c]}, {'right' if r.right.get(c) else 'WRONG'}" for c in checks]
        row = [r.target.label, r.said.replace("|", "/"), *cells, str(r.seen)]
        lines.append(f"| {' | '.join(row)} |")
    lines += [
        "",
        "Status: `ready` can be used now, `hidden` is in the page but not on screen (a closed",
        "dialog, which is then opened). Right: the cursor drawn by `Show` stood on the element,",
        "by the app's own selector, which the extension does not get.",
    ]
    return "\n".join(lines) + "\n"
