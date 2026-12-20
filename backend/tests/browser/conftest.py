"""Tests that need a real browser with the built extension in it.

Skipped when either is missing, so `pytest` works without them. With
DOCLENS_BROWSER_TESTS=1 (as in CI) a missing one is a failure instead.
"""

import functools
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from doclens.core.evals.guide_live import extension_browser

PAGES = Path(__file__).parent / "pages"
EXTENSION = Path(__file__).resolve().parents[3] / "extension" / ".output" / "chrome-mv3"


def _missing() -> str | None:
    if not (EXTENSION / "manifest.json").exists():
        return "the extension is not built (npm run build)"
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            return "Chromium is not installed (playwright install chromium)"
    return None


@pytest.fixture(scope="session")
def browser():
    problem = _missing()
    if problem and os.environ.get("DOCLENS_BROWSER_TESTS") != "1":
        pytest.skip(problem)
    assert problem is None, problem
    with extension_browser(EXTENSION, devtools=True) as running:
        yield running


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


@pytest.fixture(scope="session")
def site():
    handler = functools.partial(_Quiet, directory=str(PAGES))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def page(browser, site):
    """The page with known controls, with its frame loaded."""
    browser.page.set_viewport_size({"width": 1200, "height": 1000})
    browser.page.goto(f"{site}/controls.html")
    browser.page.frame_locator("#inner").locator("#inFrame").wait_for()
    return browser.page
