"""A recipe's steps on the page: each is watched, and once it has worked the guide moves on
by itself. The API is a stand-in that answers with the steps a test sets, so no model is
asked; a recipe's steps reach the extension as such steps, with their checks."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from test_askbar import TOKEN, frame, open_bar, session
from test_target import step

URL = "menus.html"


@pytest.fixture(scope="module")
def api():
    state = {"steps": []}

    class Api(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            reply = {
                "question": body["question"],
                "status": "answered",
                "text": "Export the project",
                "grounded": True,
                "unsupported": [],
                "miscited": [],
                "reason": "",
                "model": None,
                "tries": 0,
                "citations": [],
                "sources": [],
                "steps": state["steps"],
                "candidates": 0,
                "recipe": "export-video",
            }
            data = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield {"url": f"http://127.0.0.1:{server.server_address[1]}", "state": state}
    server.shutdown()
    server.server_close()


@pytest.fixture
def app(browser, site, api):
    settings = {"apiUrl": api["url"], "token": TOKEN, "share": False}
    browser.worker.evaluate("(s) => chrome.storage.local.set(s)", settings)
    browser.worker.evaluate("() => chrome.storage.session.clear()")
    browser.page.set_viewport_size({"width": 1200, "height": 1000})
    browser.page.goto(f"{site}/{URL}")
    yield browser.page
    browser.send(site, {"kind": "doclens:clear"})
    browser.send(site, {"kind": "doclens:bar", "open": False})


@pytest.fixture
def send(browser, site, app):
    return lambda message: browser.send(site, message)


@pytest.fixture
def keys(app, send):
    """Name -> key of the page's controls, those of the File menu and Export dialog too."""
    found = {}
    for opening in ([], ["#file"], ["#file", "#export"], ["#sends"]):
        app.reload()
        for selector in opening:
            app.click(selector)
        found |= {c["name"]: c["key"] for c in send({"kind": "doclens:ui"})["page"]["controls"]}
    app.reload()
    return found


def seen(label, key):
    match = {"by": "graph", "on_screen": False, "keys": [key], "tag": None, "saved": None}
    return {"label": label, "match": {**match, "route": []}}


def checked(name, keys, shows=(), hides=(), **more):
    """A step on control `name` whose check is that `shows` are on screen, `hides` not."""
    expect = {
        "shows": [seen(s, keys[s]) for s in shows],
        "hides": [seen(h, keys[h]) for h in hides],
    }
    return step(
        {"by": "graph", "keys": [keys[name]]},
        instruction=f"Click {name}.",
        label=name,
        expect=expect if shows or hides else None,
        **more,
    )


def follow(page, send, api, steps):
    """Asks from the bar with the stand-in answering `steps`; the card of the first step."""
    api["state"]["steps"] = steps
    bar = open_bar(page, send)
    bar.locator("input").fill("how do I export")
    bar.locator("input").press("Enter")
    card = frame(page, "card")
    card.locator(".card:not([hidden]) .title").wait_for(state="attached")
    card.locator(".card:not([hidden])").wait_for()
    return card


def at_step(page, browser, index, timeout=4000):
    """Waits until the guide shows step `index` (None: the guide has ended)."""
    for _ in range(timeout // 50):
        if session(browser)["current"] == index:
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"the guide is at step {session(browser)['current']}, not {index}")


def test_the_guide_moves_on_as_each_step_works(app, send, api, keys, browser):
    steps = [
        checked("File", keys, shows=["Export…"]),
        checked("Export…", keys, shows=["Export now"]),
        checked("Export now", keys),
    ]
    card = follow(app, send, api, steps)
    assert card.locator(".count").inner_text() == "Step 1 of 3"
    app.click("#file")
    at_step(app, browser, 1)
    card.locator(".count", has_text="Step 2 of 3").wait_for()
    app.click("#export")
    at_step(app, browser, 2)
    card.locator(".count", has_text="Step 3 of 3").wait_for()


def test_a_click_elsewhere_does_not_move_it_on(app, send, api, keys, browser):
    steps = [checked("File", keys, shows=["Export…"]), checked("Export…", keys)]
    card = follow(app, send, api, steps)
    box = card.frame_element().bounding_box()
    # The clip row is the width of the page: clicked to the right of the card.
    app.click(".clip", position={"x": box["x"] + box["width"] + 300, "y": 8})
    app.wait_for_timeout(800)
    assert session(browser)["current"] == 0


def test_a_check_already_true_waits_for_the_steps_own_control(app, send, api, keys, browser):
    steps = [checked("Make it pretty", keys, shows=["Statistics"]), checked("Statistics", keys)]
    follow(app, send, api, steps)
    app.wait_for_timeout(800)
    assert session(browser)["current"] == 0  # true from the start: not by itself
    app.click("#sends")  # another control: no
    app.wait_for_timeout(500)
    assert session(browser)["current"] == 0
    app.click("#plain")
    at_step(app, browser, 1)


def test_a_step_that_did_not_work_says_so(app, send, api, keys, browser):
    steps = [checked("Make it pretty", keys, shows=["More figures"]), checked("Statistics", keys)]
    card = follow(app, send, api, steps)
    app.click("#plain")  # it does not bring up More figures
    note = card.locator(".note")
    note.wait_for(timeout=6000)
    assert note.inner_text() == (
        'That did not seem to work: "More figures" did not appear. Try "Make it pretty" again.'
    )
    assert session(browser)["current"] == 0


def test_the_last_step_working_ends_the_guide(app, send, api, keys, browser):
    follow(app, send, api, [checked("File", keys, shows=["Export…"])])
    app.click("#file")
    at_step(app, browser, None)
    assert app.evaluate("document.querySelectorAll('doclens-guide').length") == 0
