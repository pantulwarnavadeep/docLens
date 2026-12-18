"""Check registry entries against the running app, without changing anything in it.

Each checked entry's selector must match exactly one element whose accessible
name contains the entry's label. For a visible element the name is the browser's
own (Playwright's aria snapshot). A hidden element (a closed dialog) has no
accessible name, so its name is read from the DOM: aria-label, its labels, its
text, then its title. Nothing is clicked or typed.
"""

import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from playwright.sync_api import Page

from doclens.core.registry.coverage import normalise
from doclens.core.schemas import UIEntry


class Status(StrEnum):
    OK = "ok"
    HIDDEN = "hidden"  # present with the right label, not on screen now (a closed dialog)
    LABEL_MISMATCH = "label_mismatch"
    AMBIGUOUS = "ambiguous"  # the selector matches more than one element
    MISSING = "missing"
    NOT_CHECKED = "not_checked"  # no selector, or reached only through a menu or a selection


@dataclass(frozen=True)
class Check:
    ui_id: str
    status: Status
    name: str | None = None
    """The accessible name found."""
    how: str | None = None
    """"aria" (the browser's) or "dom" (read from attributes and text)."""
    reason: str | None = None


_SNAPSHOT_NAME = re.compile(r'^- [\w-]+ "((?:[^"\\]|\\.)*)"')
_DOM_NAME = """el => {
  const squash = (s) => (s || "").replace(/\\s+/g, " ").trim();
  const byId = (el.getAttribute("aria-labelledby") || "").split(/\\s+/).filter(Boolean)
    .map((id) => document.getElementById(id)?.textContent).join(" ");
  const labels = el.labels ? [...el.labels].map((l) => l.textContent).join(" ") : "";
  return squash(byId) || squash(el.getAttribute("aria-label")) || squash(labels)
    || squash(el.textContent) || squash(el.getAttribute("title"))
    || squash(el.getAttribute("placeholder"));
}"""


def check_entries(
    page: Page,
    entries: Sequence[UIEntry],
    defaults: Mapping[str, str],
    skip: Callable[[UIEntry], str | None],
) -> list[Check]:
    """`skip` returns why an entry cannot be checked on the page as loaded, or None."""
    checks = []
    for entry in entries:
        reason = "no selector" if not entry.expected_selector else skip(entry)
        if reason:
            checks.append(Check(entry.ui_id, Status.NOT_CHECKED, reason=reason))
            continue
        checks.append(_check(page, entry, defaults))
    return checks


def _check(page: Page, entry: UIEntry, defaults: Mapping[str, str]) -> Check:
    assert entry.expected_selector
    selector = entry.expected_selector.format_map(defaults)
    label = entry.label.format_map(defaults)
    found = page.locator(selector)
    count = found.count()
    if count == 0:
        return Check(entry.ui_id, Status.MISSING, reason=selector)
    if count > 1:
        return Check(entry.ui_id, Status.AMBIGUOUS, reason=f"{count} elements match {selector}")
    element = found.first
    visible = element.is_visible()
    name, how = None, None
    if visible:
        match = _SNAPSHOT_NAME.match(element.aria_snapshot())
        if match:
            name, how = match.group(1).replace('\\"', '"'), "aria"
    if name is None:
        name, how = element.evaluate(_DOM_NAME), "dom"
    if not label_matches(label, name):
        return Check(entry.ui_id, Status.LABEL_MISMATCH, name=name, how=how)
    return Check(entry.ui_id, Status.OK if visible else Status.HIDDEN, name=name, how=how)


def label_matches(label: str, name: str) -> bool:
    """The found name contains the expected label (by words, or as is for symbols)."""
    wanted = normalise(label)
    if not wanted:
        return " ".join(label.split()) in " ".join(name.split())
    return f" {wanted} " in f" {normalise(name)} "


def summary(checks: Sequence[Check]) -> Counter[str]:
    return Counter(check.status.value for check in checks)


def verify_url(
    url: str,
    ready_selector: str,
    entries: Sequence[UIEntry],
    defaults: Mapping[str, str],
    skip: Callable[[UIEntry], str | None],
    settle_ms: int = 1500,
) -> list[Check]:
    """Open `url` in headless Chromium and check the entries once the page is ready."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.goto(url)
            page.wait_for_selector(ready_selector)
            page.wait_for_timeout(settle_ms)  # scripts finish building panels and tracks
            return check_entries(page, entries, defaults, skip)
        finally:
            browser.close()
