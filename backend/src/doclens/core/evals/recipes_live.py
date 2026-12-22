"""Play a recipe on a scratch copy of the app, as a user who does what the cursor says (R2).

For each step the player asks the extension to point, clicks what the cursor says to open
first, then uses the step's own control as the user would (a click or right-click at the
cursor's tip, or the keys) and waits for the step's check. It holds back from a control that
could change the project, unless exploring already pressed it safely, and from one that needs
a value chosen or typed: such a step counts when the cursor lands on its control. The first
step that does not work ends the recipe, since the next ones start from where it should have
left the app.
"""

import time
from collections.abc import Collection, Mapping
from dataclasses import asdict
from typing import Any

from doclens.core.evals.guide_live import RING_PAD, TOLERANCE, Browser
from doclens.core.evals.match_live import _LANDED, _USABLE, MAX_CLICKS, how_to_find
from doclens.core.guide.catalog import Catalog
from doclens.core.guide.match import Page
from doclens.core.guide.plan import Expect, GuideEngine
from doclens.core.recipes.checked import RecipeResult, StepResult
from doclens.core.recipes.model import Recipe, RecipeStep
from doclens.core.recipes.play import guide_for
from doclens.core.schemas import UIEntry
from doclens.core.uigraph.policy import DANGER

WAIT_MS = 3000
"""How long a step's check may take to come true after the control was used."""
SETTLE_MS = 400
"""How long to wait before pointing once more when the ring was not on the control."""
_KEYS = {"ctrl": "Control", "cmd": "Meta", "shift": "Shift", "alt": "Alt", "esc": "Escape"}


def held(step: RecipeStep, entry: UIEntry | None, explored: Collection[str]) -> str | None:
    """Why the player should not use the step's control, or None."""
    if step.action in ("type", "choose", "drag"):
        return "needs a value from the user"
    if entry is None:
        return None
    if entry.destructive:
        return "changes or removes work"
    if entry.ui_id in explored:
        return None  # exploring pressed it, and nothing changed
    if DANGER.search(entry.label) or DANGER.search(entry.description or ""):
        return "could change the project"
    return None


def graph_selector(catalog: Catalog, ui_id: str, *, by_position: bool = False) -> str | None:
    """A CSS selector exploring found to match the control alone, for a control the docs
    give none: how the player tells whether the ring is on it. One by position only when
    asked: a menu's items change with what was right-clicked, so the player tries the
    control's label first."""
    for key in catalog.keys.get(ui_id, ()):
        control = catalog.graph.controls.get(key) if catalog.graph else None
        for locator in control.saved.get("locators") or [] if control else []:
            value = str(locator.get("value", ""))
            placed = ":nth-" in value
            if locator.get("by") == "css" and locator.get("matches") == 1 and placed == by_position:
                return value
    return None


def keys_for_playwright(keys: str) -> str:
    """ "Ctrl+Shift+K" -> "Control+Shift+K"."""
    return "+".join(_KEYS.get(part.lower(), part) for part in keys.replace(" ", "").split("+"))


def check_on(controls: Collection[str], expect: Expect) -> bool:
    """`controls`: keys of what can be used now."""
    there = lambda seen: any(k in controls for k in seen.match.keys)  # noqa: E731
    return all(there(s) for s in expect.shows) and not any(there(h) for h in expect.hides)


def play(
    browser: Browser,
    url: str,
    recipe: Recipe,
    engine: GuideEngine,
    known: Mapping[str, tuple[str | None, str]],
    explored: Collection[str],
) -> RecipeResult:
    """`known`: catalog id -> (selector, label), to tell whether the ring is on the control."""
    page, began = browser.page, time.perf_counter()

    def send(message: dict[str, Any]) -> dict[str, Any]:
        return browser.send(url, message)

    def usable() -> set[str]:
        return {c["key"] for c in send({"kind": "doclens:ui"})["page"]["controls"]}

    def waited(expect: Expect) -> bool:
        for _ in range(WAIT_MS // 100):
            if check_on(usable(), expect):
                return True
            page.wait_for_timeout(100)
        return check_on(usable(), expect)

    told = send({"kind": "doclens:ui"})
    if "page" not in told:
        return RecipeResult(passed=False, error=f"the extension did not describe the page: {told}")
    guide = guide_for(engine, recipe, recipe.asks[0], Page.model_validate(told["page"]))
    by_id = {entry.ui_id: entry for entry in engine.entries}
    steps: list[StepResult] = []
    for step, made in zip(recipe.steps, guide.steps, strict=True):
        result = StepResult(say=step.say, control=step.control, status="error")
        steps.append(result)
        if step.action == "keys":
            page.keyboard.press(keys_for_playwright(step.keys or ""))
            result.status, result.pressed = "keys", True
            result.check = waited(made.expect) if made.expect else None
        else:
            raw = asdict(made)
            reply = send({"kind": "doclens:point", "step": raw})
            while reply.get("status") == "opener" and len(result.opened) < MAX_CLICKS:
                tip = reply["drawn"]["tip"]
                button = "right" if reply["action"] == "right-click" else "left"
                page.mouse.click(tip["x"], tip["y"], button=button)
                result.opened.append(str(reply["label"]))
                page.wait_for_timeout(500)
                reply = send({"kind": "doclens:point", "step": raw})
            control = step.control or ""
            gold = how_to_find(control, known) if control in known else None
            placed = graph_selector(engine.catalog, control, by_position=True)
            if gold and gold[1] is None and placed and not page.evaluate(_USABLE, [gold]):
                gold = [control, placed, None]  # its words are not as shown, such as "StarShape"
            for again in (False, True):
                if again:  # a menu still opening moves after the ring is drawn
                    page.wait_for_timeout(SETTLE_MS)
                    reply = send({"kind": "doclens:point", "step": raw})
                result.status = str(reply.get("status", "error"))
                drawn = reply.get("drawn") or {}
                if result.status != "pointed" or not drawn.get("shown"):
                    break
                where = [[gold] if gold else [], drawn["ring"], drawn["tip"], RING_PAD, TOLERANCE]
                result.landed = bool(gold) and bool(page.evaluate(_LANDED, where))
                if result.landed or not gold:
                    break
            if result.status == "pointed" and drawn.get("shown"):
                result.held = held(step, by_id.get(step.control or ""), explored)
                if result.held is None:
                    tip = drawn["tip"]
                    button = "right" if step.action == "right-click" else "left"
                    page.mouse.click(tip["x"], tip["y"], button=button)
                    result.pressed = True
                    result.check = waited(made.expect) if made.expect else None
        if not result.worked:
            break
    send({"kind": "doclens:clear"})
    passed = len(steps) == len(recipe.steps) and all(s.worked for s in steps)
    return RecipeResult(passed=passed, steps=steps, seconds=time.perf_counter() - began)
