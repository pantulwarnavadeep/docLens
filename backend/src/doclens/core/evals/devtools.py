"""Use the extension's panel inside the real DevTools window, as a person would.

The browser must be started with `extension_browser(..., devtools=True)`. Playwright does
not show the DevTools window as a page, so its targets are spoken to over the DevTools
Protocol, through the inspected page's own session. Opening the panel goes through the
DevTools front end's own module, which can change between browsers: it is checked against
the Chromium that the pinned Playwright brings.
"""

import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from doclens.core.evals.guide_live import Browser

_OPEN = """(async (name) => {
  const { ViewManager } = (await import('./ui/legacy/legacy.js')).ViewManager;
  const manager = ViewManager.instance();
  const ours = (k) => k.startsWith('chrome-extension://') && k.endsWith(name);
  const id = [...manager.views.keys()].find(ours);
  if (id) await manager.showView(id);
  return !!id;
})"""
# React keeps its own copy of a field's value, so it is set through the element's prototype.
_HELPERS = """
const shown = (e) => e.checkVisibility();
const button = (text, within) => [...within.querySelectorAll('button')]
  .find((b) => shown(b) && b.textContent.trim() === text);
const row = (label) => [...document.querySelectorAll('.tags > li')]
  .find((li) => li.querySelector('strong')?.textContent === label);
const type = (name, value) => {
  const e = document.querySelector(`.tag-form [name="${name}"]`);
  const proto = e.localName === 'textarea' ? HTMLTextAreaElement : HTMLInputElement;
  Object.getOwnPropertyDescriptor(proto.prototype, 'value').set.call(e, value);
  e.dispatchEvent(new Event('input', { bubbles: true }));
};
"""


class PanelError(Exception):
    pass


class _Target:
    """One target of the browser that Playwright has no object for."""

    def __init__(self, page: Any, cdp: Any, target_id: str):
        self._page, self._cdp = page, cdp
        self._calls = 0
        self._replies: dict[int, dict[str, Any]] = {}
        cdp.on("Target.receivedMessageFromTarget", self._heard)
        attached = cdp.send("Target.attachToTarget", {"targetId": target_id, "flatten": False})
        self._session = attached["sessionId"]

    def _heard(self, event: dict[str, Any]) -> None:
        message = json.loads(event["message"])
        if event["sessionId"] == self._session and "id" in message:
            self._replies[message["id"]] = message

    def evaluate(self, expression: str, timeout: float = 15) -> Any:
        self._calls += 1
        call = self._calls
        params = {"expression": expression, "awaitPromise": True, "returnByValue": True}
        message = {"id": call, "method": "Runtime.evaluate", "params": params}
        self._cdp.send(
            "Target.sendMessageToTarget",
            {"sessionId": self._session, "message": json.dumps(message)},
        )
        reply = _until(self._page, lambda: self._replies.pop(call, None), "an answer", timeout)
        result = reply.get("result", {})
        if "error" in reply or "exceptionDetails" in result:
            raise PanelError(str(reply.get("error") or result["exceptionDetails"]))
        return result["result"].get("value")


def _until[T](page: Any, ready: Callable[[], T | None], what: str, timeout: float = 15) -> T:
    end = time.monotonic() + timeout
    while not (value := ready()):
        if time.monotonic() > end:
            raise PanelError(f"waited {timeout:g} s for {what}")
        page.wait_for_timeout(25)  # also lets the events come in
    return value


class Panel:
    def __init__(self, page: Any, target: _Target, show: Callable[[], Any]):
        self.page = page
        self._target = target
        self.show = show
        """Bring the panel to the front again, after another one was opened."""

    def run(self, body: str, *args: Any) -> Any:
        """Run a function body in the panel, with `args` as its arguments."""
        given = ", ".join(json.dumps(a) for a in args)
        return self._target.evaluate(f"(async (...args) => {{{_HELPERS}{body}}})({given})")

    def wait(self, body: str, *args: Any, timeout: float = 15) -> Any:
        """Wait until the function body returns something, and return it."""
        return _until(self.page, lambda: self.run(body, *args), f"{body!r} {args}", timeout)

    def reload_page(self) -> None:
        """Reload the page, and wait until the panel has dropped what it showed for the old one."""
        self.run("document.querySelectorAll('.tags > li').forEach((li) => { li.dataset.old = 1 })")
        self.page.reload()
        self.wait("return !document.querySelector('[data-old]')")

    def text(self) -> str:
        return self.run("return document.body.innerText")

    def click(self, text: str, tag: str | None = None) -> None:
        """Press a button, of one tag if it is named."""
        self.wait(
            "const at = args[1] === null ? document : row(args[1]);"
            "const b = at && button(args[0], at); if (!b || b.disabled) return false;"
            "b.click(); return true",
            text,
            tag,
        )

    def pick(self, x: float, y: float) -> None:
        """Press "Pick an element" and click a point of the page with the real mouse."""
        self.click("Pick an element")
        self.wait("return !!button('Stop picking', document)")
        self.page.mouse.move(x, y)
        self.page.mouse.click(x, y)
        self.wait("return !!button('Pick an element', document)")

    def form(self) -> str:
        """What the open form says about the picked element."""
        return self.wait("return document.querySelector('.tag-form .words')?.textContent")

    def fill(self, label: str, task: str = "", notes: str = "") -> None:
        self.run(
            "type('label', args[0]); type('task', args[1]); type('notes', args[2])",
            label,
            task,
            notes,
        )

    def save(self, label: str, task: str = "", notes: str = "") -> None:
        """Fill in the form of the picked element and wait until the tag is in the list."""
        self.form()
        self.fill(label, task, notes)
        self.click("Save tag")
        self.wait("return !!row(args[0])", label)

    def tags(self) -> dict[str, str]:
        """Each tag's label and the status shown for it."""
        return dict(
            self.run(
                "return [...document.querySelectorAll('.tags > li[data-status]')]"
                ".map((li) => [li.querySelector('strong').textContent, li.dataset.status])"
            )
        )

    def import_file(self, text: str) -> None:
        self.run(
            "const files = new DataTransfer(); files.items.add(new File([args[0]], 'tags.json'));"
            "const e = document.querySelector('input[type=file]'); e.files = files.files;"
            "e.dispatchEvent(new Event('change', { bubbles: true }))",
            text,
        )


@contextmanager
def open_panel(
    browser: Browser, name: str = "DocLens", page_file: str = "tags-panel.html"
) -> Iterator[Panel]:
    """The extension's panel, in the DevTools window that is open on the browser's page."""
    page = browser.page
    cdp = browser.context.new_cdp_session(page)

    def target(part: str) -> _Target:
        def find() -> str | None:
            known = cdp.send(
                "Target.getTargets", {"filter": [{"type": "tab", "exclude": True}, {}]}
            )
            return next((t["targetId"] for t in known["targetInfos"] if part in t["url"]), None)

        return _Target(page, cdp, _until(page, find, f"the target {part}"))

    try:
        window = target("devtools://devtools/")
        target("/devtools.html")  # the extension's own page, which adds the panel

        def show() -> None:
            _until(page, lambda: window.evaluate(f"{_OPEN}({json.dumps(name)})"), name)

        show()
        panel = Panel(page, target(page_file), show)
        panel.wait("return !!button('Pick an element', document)")
        yield panel
    finally:
        cdp.detach()
