"""The ask bar over the app, the step card under the cursor, and the conversation they share.

The API is a stand-in on 127.0.0.1 that answers every question with the same two steps, so
no model is asked. The hotkey itself is Chrome's to deliver: here the bar is opened with
the message the hotkey's handler sends."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from test_target import step

URL = "menus.html"
TOKEN = "test-token"
STEPS = [
    step(None, instruction="Click Make it pretty.", label="Make it pretty", selector="#plain"),
    step(None, instruction="Then click Statistics.", label="Statistics", selector="#sends"),
]


def reply(question: str) -> dict:
    return {
        "question": question,
        "status": "answered",
        "text": "Click Make it pretty [1], then Statistics [1].",
        "grounded": True,
        "unsupported": [],
        "miscited": [],
        "reason": "",
        "model": "fake",
        "tries": 1,
        "citations": [1],
        "sources": [],
        "steps": STEPS,
        "candidates": 1,
    }


@pytest.fixture(scope="module")
def api():
    asked: list[dict] = []

    class Api(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            asked.append({"path": self.path, "auth": self.headers["Authorization"], "body": body})
            data = json.dumps(reply(body["question"])).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield {"url": f"http://127.0.0.1:{server.server_address[1]}", "asked": asked}
    server.shutdown()
    server.server_close()


@pytest.fixture
def app(browser, site, api):
    settings = {"apiUrl": api["url"], "token": TOKEN, "share": False}
    browser.worker.evaluate("(s) => chrome.storage.local.set(s)", settings)
    browser.worker.evaluate("() => chrome.storage.session.clear()")
    browser.worker.evaluate("() => chrome.storage.local.remove('barPlace')")
    api["asked"].clear()
    browser.page.set_viewport_size({"width": 1200, "height": 1000})
    browser.page.goto(f"{site}/{URL}")
    yield browser.page
    browser.send(site, {"kind": "doclens:clear"})
    browser.send(site, {"kind": "doclens:bar", "open": False})


@pytest.fixture
def send(browser, site, app):
    return lambda message: browser.send(site, message)


def frame(page, name: str):
    """The extension frame showing `name`.html, once its page has run."""
    for _ in range(400):  # 20 s: a busy machine can stall the first frame for seconds
        found = next((f for f in page.frames if f.url.endswith(f"/{name}.html")), None)
        if found:
            found.wait_for_load_state()
            return found
        page.wait_for_timeout(50)
    raise AssertionError(f"no {name} frame: {[f.url for f in page.frames]}")


def open_bar(page, send):
    assert send({"kind": "doclens:bar", "open": True}) is not None
    bar = frame(page, "askbar")
    bar.locator("input").wait_for()
    return bar


def ask(page, send, question="how do I make it pretty"):
    bar = open_bar(page, send)
    bar.locator("input").fill(question)
    bar.locator("input").press("Enter")
    try:
        card = frame(page, "card")
    except AssertionError as missing:
        said = bar.locator(".said").inner_text()
        raise AssertionError(f"{missing}; the bar said {said!r}") from None
    card.locator(".card:not([hidden]) .count").wait_for()
    return bar, card


def tip_on(page, browser) -> str | None:
    """The id of the page's own element under the cursor's tip, for the step shown now."""
    shown = session(browser)
    tip = shown["results"][str(shown["current"])]["drawn"]["tip"]
    return page.evaluate(
        """([x, y]) => document.elementsFromPoint(x, y)
          .find((e) => !e.localName.startsWith('doclens-'))?.closest('[id]')?.id""",
        [tip["x"], tip["y"]],
    )


def bar_box(bar) -> dict:
    return bar.frame_element().bounding_box()


def drag(page, handle, dx: int, dy: int):
    """Drags `handle` by (dx, dy) with the mouse, a few pixels at a time like a hand would."""
    box = handle.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 9):
        page.mouse.move(x + dx * i / 8, y + dy * i / 8)
        page.wait_for_timeout(30)
    page.mouse.up()


def settles(page, bar, x: float, y: float) -> dict:
    """The bar's box once its top left corner is at (x, y), give or take a pixel."""
    for _ in range(60):
        box = bar_box(bar)
        if abs(box["x"] - x) <= 1.5 and abs(box["y"] - y) <= 1.5:
            return box
        page.wait_for_timeout(50)
    raise AssertionError(f"the bar is at {box['x']}, {box['y']}, not {x}, {y}")


def session(browser):
    stored = browser.worker.evaluate("() => chrome.storage.session.get(null)")
    (value,) = [v for k, v in stored.items() if k.startswith("session:")]
    return value


def test_the_hotkey_is_declared():
    from conftest import EXTENSION

    manifest = json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["commands"]["ask"]["suggested_key"]["default"] == "Alt+Shift+H"
    shown = manifest["web_accessible_resources"][0]
    assert sorted(shown["resources"]) == ["askbar.html", "card.html"]


def test_the_bar_takes_the_keys_and_gives_focus_back(app, send):
    app.focus("#plain")
    app.evaluate(
        "() => { window.keys = [];"
        " document.addEventListener('keydown', (e) => keys.push(e.key), true); }"
    )
    bar = open_bar(app, send)
    bar.locator("input").type("cut a clip k j l")
    # Not one key reached the app: its shortcuts (here, any listener) never see them.
    assert app.evaluate("() => keys") == []
    assert bar.locator("input").input_value() == "cut a clip k j l"
    bar.locator("input").press("Escape")
    app.wait_for_function("() => document.activeElement?.id === 'plain'")
    assert app.evaluate("() => keys") == []
    # The bar is not part of the app: the map of its controls has no trace of it.
    names = [c["name"] for c in send({"kind": "doclens:ui"})["page"]["controls"]]
    assert "Ask DocLens" not in names and not any("DocLens" in n for n in names)


def test_asking_from_the_bar_points_and_shows_the_card(browser, app, send, api):
    bar, card = ask(app, send)
    (call,) = api["asked"]
    assert call["path"] == "/v1/guide" and call["auth"] == f"Bearer {TOKEN}"
    assert call["body"]["app"] == "fablecut"
    assert call["body"]["question"] == "how do I make it pretty"
    # The cursor took over, so the bar got out of the way.
    bar.frame_element().wait_for_element_state("hidden")
    # The sentence names the control, so it is said once, with the name highlighted.
    assert card.locator(".body").inner_text() == "Click Make it pretty."
    assert card.locator(".body mark").inner_text() == "Make it pretty"
    assert not card.locator(".title").is_visible()
    assert card.locator(".count").inner_text() == "Step 1 of 2"
    assert card.locator(".back").is_disabled() and not card.locator(".next").is_disabled()
    stored = session(browser)
    assert (stored["question"], stored["current"], stored["asking"]) == (
        "how do I make it pretty",
        0,
        False,
    )
    assert stored["results"]["0"]["status"] == "pointed"
    assert tip_on(app, browser) == "plain"
    # The card is under the control, not over it.
    target = app.locator("#plain").bounding_box()
    box = card.frame_element().bounding_box()
    assert box["y"] >= target["y"] + target["height"]


def test_next_back_and_close_move_the_cursor_and_the_conversation(browser, app, send):
    _, card = ask(app, send)
    card.locator(".next").click()
    card.locator(".count", has_text="Step 2 of 2").wait_for()
    assert card.locator(".body mark").inner_text() == "Statistics"
    assert card.locator(".next").inner_text() == "Done"
    assert session(browser)["current"] == 1
    assert tip_on(app, browser) == "sends"
    card.locator(".back").click()
    card.locator(".count", has_text="Step 1 of 2").wait_for()
    assert session(browser)["current"] == 0 and tip_on(app, browser) == "plain"
    card.locator(".close").click()
    app.wait_for_function("() => !document.querySelector('doclens-guide')")
    for _ in range(50):  # the page is cleared first, then the conversation is stored
        if (stored := session(browser))["current"] is None:
            break
        app.wait_for_timeout(50)
    # The cursor is gone; the answer stays for the side panel.
    assert stored["current"] is None and len(stored["reply"]["steps"]) == 2


def test_clicks_on_the_card_never_reach_the_app(app, send):
    app.evaluate(
        "() => { window.hits = 0;"
        " for (const t of ['pointerdown', 'mousedown', 'click'])"
        " document.addEventListener(t, () => hits++, true); }"
    )
    _, card = ask(app, send)
    card.locator(".next").click()
    card.locator(".count", has_text="Step 2 of 2").wait_for()
    # FableCut closes its menus on any pointerdown in the page; the card's are its own.
    assert app.evaluate("() => hits") == 0


def test_without_a_token_the_bar_says_how_to_set_up(browser, app, send, api):
    browser.worker.evaluate("() => chrome.storage.local.set({ token: '' })")
    bar = open_bar(app, send)
    bar.locator("input").fill("how do I export")
    bar.locator("input").press("Enter")
    said = bar.locator(".status:not([hidden]) .said")
    said.wait_for()
    assert said.inner_text().startswith("Set up DocLens first")
    assert api["asked"] == []


def test_done_on_the_last_step_ends_the_guide(browser, app, send):
    _, card = ask(app, send)
    card.locator(".next").click()
    card.locator(".next", has_text="Done").click()
    app.wait_for_function("() => !document.querySelector('doclens-guide')")


def test_the_bar_moves_where_it_is_dragged_and_stays_there(app, send):
    app.evaluate(
        "() => { window.seen = [];"
        " for (const k of ['pointerdown', 'pointermove', 'pointerup', 'click'])"
        "   document.addEventListener(k, (e) => seen.push(k)); }"
    )
    bar = open_bar(app, send)
    start = bar_box(bar)
    assert abs(start["x"] + start["width"] / 2 - 600) <= 1.5  # at first: top, in the middle

    bar.locator(".grip").click()  # a click is not a move
    app.wait_for_timeout(500)
    assert bar_box(bar) == start

    # Far and fast: the pointer leaves the bar's frame at once.
    drag(app, bar.locator(".grip"), -250, 300)
    moved = settles(app, bar, start["x"] - 250, start["y"] + 300)
    drag(app, bar.locator(".logo"), 40, 20)  # by its logo too
    moved = settles(app, bar, moved["x"] + 40, moved["y"] + 20)
    assert app.evaluate("seen") == []  # the app never saw the drags
    assert bar.locator("input").evaluate("(e) => e === document.activeElement")
    app.mouse.click(5, 990)  # let go, the app has the pointer back
    assert app.evaluate("seen")[-3:] == ["pointerdown", "pointerup", "click"]

    # Where the user left it, after the page is loaded again.
    send({"kind": "doclens:bar", "open": False})
    app.reload()
    bar = open_bar(app, send)
    settles(app, bar, moved["x"], moved["y"])

    # Never off the window.
    drag(app, bar.locator(".grip"), 3000, 3000)
    settles(app, bar, 1200 - 8 - moved["width"], 1000 - 8 - moved["height"])

    # The arrow keys move it; Home and a double-click put it back.
    bar.locator(".grip").focus()
    bar.locator(".grip").press("Home")
    settles(app, bar, start["x"], start["y"])
    bar.locator(".grip").press("ArrowDown")
    settles(app, bar, start["x"], start["y"] + 24)
    bar.locator(".grip").dblclick()
    settles(app, bar, start["x"], start["y"])


def test_the_hotkey_opens_and_closes_the_bar(app, send):
    def shown():
        return frame(app, "askbar").frame_element().is_visible()

    for want in (True, False, True):
        send({"kind": "doclens:bar", "open": "toggle"})
        for _ in range(40):
            if shown() == want:
                break
            app.wait_for_timeout(50)
        assert shown() == want
