"""Follow planned steps on the live page, as a user would who does what the cursor says.

The runner clicks only what the cursor names as the thing to open first. Those are menus,
tabs, dialogs and clips that the UI graph or the registry knows to be harmless. It never
clicks the control that a step is about.
"""

import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from doclens.core.evals.guide_live import RING_PAD, TOLERANCE, Browser
from doclens.core.evals.match import CSS, MatchTask, Place, Result, Shown, steps_of
from doclens.core.guide.match import Page

MAX_CLICKS = 6

# The runner's own finder. By selector, or for a control without one by its visible words.
_FIND = """
const norm = (t) =>
  (t || '').normalize('NFKC').toLowerCase().replace(/[^\\p{L}\\p{N}]+/gu, ' ').trim();
const words = (e) => {
  const c = e.cloneNode(true);
  c.querySelectorAll('kbd').forEach((k) => k.remove());
  return norm(c.textContent);
};
const find = ([selector, label]) => selector
  ? [...document.querySelectorAll(selector)]
  : [...document.body.querySelectorAll('*')].filter((e) => words(e) === norm(label));
const drawnFor = (e) => [e, ...(e.labels ?? [])];
const hitBy = (e, x, y) => {
  const hit = document.elementFromPoint(x, y);
  return !!hit && (e === hit || e.contains(hit));
};
"""
_LANDED = (
    "([golds, ring, tip, pad, slack]) => {"
    + _FIND
    + """
  const rings = (e) => {
    const r = e.getBoundingClientRect();
    return Math.abs(ring.x - (r.x - pad)) <= slack && Math.abs(ring.y - (r.y - pad)) <= slack
      && Math.abs(ring.width - (r.width + 2 * pad)) <= slack
      && Math.abs(ring.height - (r.height + 2 * pad)) <= slack;
  };
  // Other things lie on a canvas, such as the playhead on the ruler.
  const on = (e) => rings(e) && (hitBy(e, tip.x, tip.y) || e.localName === 'canvas');
  const fits = ([, ...how]) => find(how).some((e) => drawnFor(e).some(on));
  return golds.filter(fits).map(([id]) => id);
}"""
)
_USABLE = (
    "(golds) => {"
    + _FIND
    + """
  const usable = (e) => {
    const r = e.getBoundingClientRect();
    return r.width >= 1 && r.height >= 1 && !e.closest('[hidden], [inert]')
      && getComputedStyle(e).visibility !== 'hidden';
  };
  const fits = ([, ...how]) => find(how).some((e) => drawnFor(e).some(usable));
  return golds.filter(fits).map(([id]) => id);
}"""
)


def how_to_find(gold: str, known: Mapping[str, tuple[str | None, str]]) -> list[Any] | None:
    """[id, selector, label]. `known`: registry id -> (selector, label)."""
    if gold.startswith(CSS):
        return [gold, gold.removeprefix(CSS), None]
    if gold not in known:
        raise ValueError(f"{gold} is not in the registry")
    return None if gold.startswith("key:") else [gold, *known[gold]]


def follow(
    browser: Browser,
    url: str,
    task: MatchTask,
    plan: Any,
    place: Place,
    known: Mapping[str, tuple[str | None, str]],
    secret: str,
    shots: Path | None = None,
) -> Result:
    page, result = browser.page, Result(task, plan)
    every = dict.fromkeys([*(g for group in task.want for g in group), *task.ok])
    golds = [how for gold in every if (how := how_to_find(gold, known))]
    usable = set(page.evaluate(_USABLE, golds))
    result.on_screen = [bool(usable & set(group)) for group in task.want]

    began = time.perf_counter()
    told = browser.send(url, {"kind": "doclens:ui"})
    result.state_ms = (time.perf_counter() - began) * 1000
    if "page" not in told:
        raise RuntimeError(f"the extension did not describe the page: {told}")
    result.leaked = secret in str(told)
    steps = steps_of(plan)
    began = time.perf_counter()
    place(task.question, steps, Page.model_validate(told["page"]))
    result.place_ms = (time.perf_counter() - began) * 1000

    def point(step: Mapping[str, Any]) -> dict[str, Any]:
        return browser.send(url, {"kind": "doclens:point", "step": dict(step)})

    sent = [asdict(step) for step in steps]
    # First all of them on the page as it is, since each click below changes it.
    firsts = [str(point(step).get("status", "error")) for step in sent]
    for n, (step, raw, first) in enumerate(zip(steps, sent, firsts, strict=True), 1):
        by = step.match.by if step.match else None
        shown = Shown(step.ui_id, step.instruction, first, by)
        reply = point(raw)
        while reply.get("status") == "opener" and len(shown.clicked) < MAX_CLICKS:
            tip = reply["drawn"]["tip"]
            button = "right" if reply["action"] == "right-click" else "left"
            page.mouse.click(tip["x"], tip["y"], button=button)
            shown.clicked.append(str(reply["label"]))
            page.wait_for_timeout(500)
            reply = point(raw)
        shown.status = str(reply.get("status", "error"))
        shown.method, shown.reason = reply.get("method"), reply.get("reason")
        drawn = reply.get("drawn") or {}
        if shown.status == "pointed" and drawn.get("shown"):
            where = [golds, drawn["ring"], drawn["tip"], RING_PAD, TOLERANCE]
            shown.landed = page.evaluate(_LANDED, where)
        result.steps.append(shown)
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            page.wait_for_timeout(500)  # the cursor's move animation
            page.screenshot(path=str(shots / f"{task.id}-{n}.png"))
    browser.send(url, {"kind": "doclens:clear"})
    return result


def misplaced(results: Sequence[Result]) -> list[str]:
    """Tasks whose file says something else of the page than the page itself."""
    return [
        r.task.id for r in results if r.task.want and all(r.on_screen) != (r.task.where != "away")
    ]
