"""Run guide plans in the live app, with the real extension loaded.

Playwright's bundled Chromium loads the built extension (branded Chrome and Edge
no longer accept --load-extension). The runner sends each step to the content
script through the extension's service worker, exactly as the side panel does.

Independently of the extension, the runner finds each step's control in the page
(by its registry selector, or by its visible name for menu items) to decide
whether it is available, and grades where the overlay drew the cursor: shown, the
tip on the control (the element under the tip is the control or inside it) and
the ring around it.

The runner also plays the user: before a task it runs the task's setup; when the
guide says to right-click, it does the task's context action; after the cursor
shows a control listed in `follow`, it clicks where the cursor points. It never
clicks a destructive control.
"""

import shutil
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from doclens.core.evals.guide import StepOutcome, Task

VIEWPORT = (1600, 1000)
TOLERANCE = 1.5
"""Pixels the drawn ring may differ from where it belongs."""
RING_PAD = 3
"""The ring is drawn this many pixels outside the control."""

_SEND = """async ([pattern, message]) => {
  const tabs = await chrome.tabs.query({ url: pattern });
  if (!tabs.length) return { status: 'error', reason: 'no app tab' };
  try {
    const reply = await chrome.tabs.sendMessage(tabs[0].id, message);
    return reply ?? { status: 'error', reason: 'no reply' };
  } catch (error) {
    return { status: 'error', reason: String(error) };
  }
}"""

# The runner's own finder, in the page's main world: by selector, or by visible
# name without <kbd> hints. Returns the boxes of rendered matches.
_FIND = """
const norm = (t) =>
  (t || '').normalize('NFKC').toLowerCase().replace(/[^\\p{L}\\p{N}]+/gu, ' ').trim();
const rendered = (e) => {
  const r = e.getBoundingClientRect();
  if (r.width < 1 || r.height < 1 || e.closest('[hidden], [inert]')) return false;
  const s = getComputedStyle(e);
  return s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0';
};
const find = (selector, label) => {
  let els = [];
  if (selector) {
    try { els = [...document.querySelectorAll(selector)]; } catch { els = []; }
  } else if (label) {
    const want = norm(label);
    const named = 'button, a[href], [role=menuitem], [role=button], [role=tab]';
    els = [...document.querySelectorAll(named)]
      .filter((e) => {
        const c = e.cloneNode(true);
        c.querySelectorAll('kbd').forEach((k) => k.remove());
        return norm(c.textContent) === want || norm(e.getAttribute('aria-label')) === want;
      });
  }
  return els.filter(rendered);
};
"""
_AVAILABLE = (
    "([selector, label]) => {" + _FIND + "return find(selector, label).map((e) => {"
    " const r = e.getBoundingClientRect();"
    " return {x: r.x, y: r.y, width: r.width, height: r.height}; }); }"
)
_TIP_ON = (
    "([selector, label, x, y]) => {" + _FIND + "const hit = document.elementFromPoint(x, y);"
    " return !!hit && find(selector, label).some((e) => e === hit || e.contains(hit)); }"
)
_RESET = """async () => {
  localStorage.clear();
  sessionStorage.clear();
  if (indexedDB.databases) {
    for (const db of await indexedDB.databases()) if (db.name) indexedDB.deleteDatabase(db.name);
  }
}"""


@dataclass
class Browser:
    context: Any
    worker: Any
    page: Any

    def send(self, url: str, message: Mapping[str, Any]) -> dict[str, Any]:
        pattern = "/".join(url.split("/", 3)[:3]) + "/*"
        return self.worker.evaluate(_SEND, [pattern, dict(message)])


@contextmanager
def extension_browser(
    extension_dir: Path, *, headless: bool = True, channel: str = "chromium", devtools: bool = False
) -> Iterator[Browser]:
    """A browser with the built extension loaded, and one page, on a throwaway profile.

    `devtools` opens the DevTools window with the page (see devtools.py)."""
    from playwright.sync_api import sync_playwright

    if not (extension_dir / "manifest.json").exists():
        raise FileNotFoundError(f"no built extension in {extension_dir}; run: npm run build")
    with (
        tempfile.TemporaryDirectory(prefix="doclens-chromium-") as profile,
        sync_playwright() as playwright,
    ):
        context = playwright.chromium.launch_persistent_context(
            profile,
            channel=channel,
            headless=headless,
            viewport={"width": VIEWPORT[0], "height": VIEWPORT[1]},
            args=[
                f"--disable-extensions-except={extension_dir}",
                f"--load-extension={extension_dir}",
                *(["--auto-open-devtools-for-tabs"] if devtools else []),
            ],
        )
        try:
            worker = (
                context.service_workers[0]
                if context.service_workers
                else context.wait_for_event("serviceworker")
            )
            page = context.pages[0] if context.pages else context.new_page()
            yield Browser(context, worker, page)
        finally:
            context.close()


Serve = Callable[[Path], AbstractContextManager[str]]
"""Starts the app with a data folder and yields its URL."""


@contextmanager
def fresh_app(
    browser: Browser, serve: Serve, ready: str, task: Any, seed: Path | None = None
) -> Iterator[str]:
    """The app on a new data folder, browser storage cleared, the task's window size.

    `seed`: a data folder to start from a copy of."""
    data = Path(tempfile.mkdtemp(prefix=f"doclens-{task.id}-"))
    try:
        if seed:
            shutil.copytree(seed, data, dirs_exist_ok=True)
        with serve(data) as url:
            page = browser.page
            width, height = task.viewport or VIEWPORT
            page.set_viewport_size({"width": width, "height": height})
            page.goto(url)
            page.evaluate(_RESET)
            page.reload()
            page.wait_for_selector(ready)
            page.wait_for_timeout(1200)  # scripts finish building panels and tracks
            for action in task.setup:
                user_action(page, action)
            yield url
    finally:
        shutil.rmtree(data, ignore_errors=True)


def user_action(page: Any, action: str, at: tuple[float, float] | None = None) -> None:
    """click:<css>, rightclick:<css>, key:<key>, or "click" at a point."""
    kind, _, target = action.partition(":")
    if kind == "click" and at is not None and not target:
        page.mouse.click(at[0], at[1])
    elif kind == "click":
        page.click(target, timeout=5000)
    elif kind == "rightclick":
        page.click(target, button="right", timeout=5000)
    elif kind == "key":
        page.keyboard.press(target)
    else:
        raise ValueError(f"unknown user action {action!r}")
    page.wait_for_timeout(500)


def drawn_on(drawn: Mapping[str, Any], box: Mapping[str, float]) -> bool:
    """Is the drawn cursor on `box`: shown, its tip inside, its ring around it?"""
    if not drawn.get("shown"):
        return False
    tip, ring = drawn.get("tip") or {}, drawn.get("ring") or {}
    try:
        inside = (
            box["x"] <= tip["x"] <= box["x"] + box["width"]
            and box["y"] <= tip["y"] <= box["y"] + box["height"]
        )
        around = all(
            abs(ring[k] - expected) <= TOLERANCE
            for k, expected in (
                ("x", box["x"] - RING_PAD),
                ("y", box["y"] - RING_PAD),
                ("width", box["width"] + 2 * RING_PAD),
                ("height", box["height"] + 2 * RING_PAD),
            )
        )
    except (KeyError, TypeError):
        return False
    return inside and around


def _wants_right_click(step: Mapping[str, Any]) -> bool:
    if not step.get("ui_id"):
        return "right-click" in str(step.get("instruction", "")).lower()
    path = step.get("menu_path") or []
    return bool(path) and str(path[0]).lower().startswith("right-click")


def _cursor_on(page: Any, reply: Mapping[str, Any], step: Mapping[str, Any]) -> bool:
    """Is the drawn cursor on the step's control, or on the opener the reply names?"""
    drawn = reply.get("drawn") or {}
    tip = drawn.get("tip") or {}
    if reply.get("status") == "opener":
        selector, label = reply.get("selector"), None
    else:
        selector, label = step.get("selector"), step.get("label")
    if not tip or not (selector or label):
        return False
    boxes = page.evaluate(_AVAILABLE, [selector, label])
    on_tip = page.evaluate(_TIP_ON, [selector, label, tip.get("x", -1), tip.get("y", -1)])
    return any(drawn_on(drawn, box) for box in boxes) and bool(on_tip)


def start_task(
    browser: Browser, url: str, task: Task, steps: Sequence[Mapping[str, Any]], shots: Path | None
) -> StepOutcome | None:
    """What the user sees right after asking: the side panel's own first message."""
    if not steps:
        return None
    started = time.perf_counter()
    reply = browser.send(url, {"kind": "doclens:start", "steps": [dict(s) for s in steps]})
    latency = (time.perf_counter() - started) * 1000
    result = reply.get("result") or {"status": "error", "reason": reply.get("reason")}
    step = steps[int(reply.get("index", 0))]
    outcome = StepOutcome(
        step.get("ui_id"),
        str(step.get("instruction", "")),
        str(result.get("status", "error")),
        method=result.get("method"),
        latency_ms=round(latency, 1),
        destructive=bool(step.get("destructive")),
        reason=result.get("reason"),
    )
    if outcome.status in ("pointed", "opener"):
        outcome.on_target = _cursor_on(browser.page, result, step)
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
        browser.page.wait_for_timeout(500)  # the cursor's move animation
        browser.page.screenshot(path=str(shots / f"{task.id}-0-start.png"))
    browser.send(url, {"kind": "doclens:clear"})
    return outcome


def run_task(
    browser: Browser,
    url: str,
    task: Task,
    steps: Sequence[Mapping[str, Any]],
    shots: Path | None = None,
) -> list[StepOutcome]:
    page = browser.page
    browser.send(url, {"kind": "doclens:clear"})
    outcomes: list[StepOutcome] = []
    context_done = False
    for n, step in enumerate(steps, 1):
        ui_id = step.get("ui_id")
        action_taken = None
        if task.context and not context_done and _wants_right_click(step):
            user_action(page, task.context)
            context_done, action_taken = True, task.context
        selector, label = step.get("selector"), step.get("label")
        shortcut_only = bool(ui_id) and not selector and step.get("element_type") == "shortcut"
        available = None
        if ui_id and not shortcut_only:
            available = bool(page.evaluate(_AVAILABLE, [selector, label]))
        started = time.perf_counter()
        reply = browser.send(url, {"kind": "doclens:point", "step": dict(step)})
        latency = (time.perf_counter() - started) * 1000
        status = str(reply.get("status", "error"))
        outcome = StepOutcome(
            ui_id=ui_id,
            instruction=str(step.get("instruction", "")),
            status=status,
            available=available,
            latency_ms=round(latency, 1),
            destructive=bool(step.get("destructive")),
            user_action=action_taken,
            reason=reply.get("reason"),
        )
        if status == "pointed":
            outcome.method = reply.get("method")
            outcome.label_match = bool(reply.get("labelMatch"))
            outcome.scrolled = bool(reply.get("scrolled"))
        if status in ("pointed", "opener"):
            outcome.on_target = _cursor_on(page, reply, step)
        outcomes.append(outcome)
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            page.wait_for_timeout(500)  # the cursor's move animation
            page.screenshot(path=str(shots / f"{task.id}-{n}.png"))
        if outcome.drew and outcome.on_target and ui_id in task.follow and not outcome.destructive:
            tip = (reply.get("drawn") or {}).get("tip") or {}
            user_action(page, "click", (tip["x"], tip["y"]))
            outcome.user_action = "clicked where the cursor pointed"
    browser.send(url, {"kind": "doclens:clear"})
    return outcomes
