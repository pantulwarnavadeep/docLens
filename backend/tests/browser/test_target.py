"""The cursor on what the server matched: by key, by tag, after a change, and on the way."""

import pytest

URL = "menus.html"


@pytest.fixture
def app(browser, site):
    browser.worker.evaluate("() => chrome.storage.local.remove(['tags', 'healLog'])")
    browser.page.set_viewport_size({"width": 1200, "height": 1000})
    browser.page.goto(f"{site}/{URL}")
    return browser.page


@pytest.fixture
def send(browser, site, app):
    return lambda message: browser.send(site, message)


def keys(send):
    """Name -> key of all that can be used now."""
    return {c["name"]: c["key"] for c in send({"kind": "doclens:ui"})["page"]["controls"]}


def saved(send, name):
    elements = send({"kind": "doclens:map"})["map"]["elements"]
    ids = [e["id"] for e in elements if e["name"] == name]
    return send({"kind": "doclens:save", "ids": ids[:1]})["saved"][0]


def step(match=None, **more):
    about = {
        "instruction": "Do it.",
        "citations": [1],
        "ui_id": "x",
        "label": None,
        "element_type": "button",
        "area": None,
        "selector": None,
        "shortcut": None,
        "menu_path": None,
        "destructive": False,
    }
    base = {"by": "page", "on_screen": True, "keys": [], "tag": None, "saved": None, "route": []}
    return {**about, **more, "match": match and {**base, **match}}


def point(send, at):
    return send({"kind": "doclens:point", "step": at})


def under_tip(page, reply):
    tip = reply["drawn"]["tip"]
    return page.evaluate(
        "([x, y]) => document.elementFromPoint(x, y)?.closest('[id]')?.id", [tip["x"], tip["y"]]
    )


def test_the_page_as_told_to_the_server(app, send):
    state = send({"kind": "doclens:ui"})["page"]
    names = [c["name"] for c in state["controls"]]
    assert state["version"] == "9.9.9" and state["tags"] == []
    assert "File" in names and "Export…" not in names  # its menu is closed
    assert "holiday" not in str(state)  # the user's clip
    assert set(state["controls"][0]) == {
        *("key", "role", "name", "title", "near", "panels", "kind", "disabled")
    }


def test_by_key(app, send):
    reply = point(send, step({"keys": ["none", keys(send)["Statistics"]]}))
    assert (reply["status"], reply["method"]) == ("pointed", "key")
    assert under_tip(app, reply) == "sends"


def test_a_control_out_of_view_is_scrolled_to(app, send):
    key = keys(send)["Statistics"]
    app.evaluate("document.getElementById('tabs').style.marginBottom = '3000px'")
    reply = point(send, step({"keys": [key]}))
    assert reply["scrolled"] and under_tip(app, reply) == "sends"


def test_a_disabled_control_is_said_to_be(app, send):
    key = keys(send)["Statistics"]
    app.evaluate("document.getElementById('sends').disabled = true")
    assert point(send, step({"keys": [key]}))["disabled"] is True


def test_a_changed_control_is_found_again_and_logged(browser, app, send):
    kept, key = saved(send, "Statistics"), keys(send)["Statistics"]
    app.evaluate("document.getElementById('sends').textContent = 'Statistics now'")
    assert "Statistics" not in keys(send)
    reply = point(send, step({"keys": [key], "saved": kept}))
    assert reply["method"] == "healed" and under_tip(app, reply) == "sends"
    log = browser.worker.evaluate("async () => (await chrome.storage.local.get('healLog')).healLog")
    assert log[-1]["element"] == "Statistics"
    assert any("Statistics now" in c["after"] for c in log[-1]["changes"])


def test_the_way_there_moves_on_as_the_user_clicks(app, send):
    route = [{"key": keys(send)["File"], "action": "click", "label": "File"}]
    route[0]["saved"] = saved(send, "File")
    app.click("#file")
    route.append({"key": keys(send)["Export…"], "action": "click", "label": "Export…"})
    route[1]["saved"] = saved(send, "Export…")
    app.click("#export")
    target = keys(send)["Export now"]
    app.keyboard.press("Escape")

    at = step({"by": "graph", "on_screen": False, "keys": [target], "route": route})
    reply = point(send, at)
    assert (reply["status"], reply["label"]) == ("opener", "File")
    assert under_tip(app, reply) == "file"
    app.click("#file")
    ring = "document.querySelectorAll('doclens-guide').length"
    assert app.evaluate(ring) == 1
    reply = point(send, at)
    assert reply["label"] == "Export…" and under_tip(app, reply) == "export"
    app.click("#export")
    reply = point(send, at)
    assert (reply["status"], reply["method"]) == ("pointed", "key")
    assert under_tip(app, reply) == "start"


def test_a_tag_is_pointed_at_and_told(app, send):
    tag = {"id": "t1", "label": "My list", "task": "", "notes": "", "at": "2026-12-21"}
    assert send({"kind": "doclens:tag-save", "tag": {**tag, "saved": saved(send, "Sounds")}})["ok"]
    told = send({"kind": "doclens:ui"})["page"]["tags"]
    assert told == [
        {"id": "t1", "label": "My list", "task": "", "key": keys(send)["Sounds"], "open": True}
    ]
    reply = point(send, step({"by": "tag", "tag": "t1", "keys": [keys(send)["Effects"]]}))
    assert reply["method"] == "tag"
    tip = reply["drawn"]["tip"]
    at = "([x, y]) => document.elementFromPoint(x, y).textContent"
    assert app.evaluate(at, [tip["x"], tip["y"]]) == "Sounds"


def test_without_a_match_the_registry_is_used(app, send):
    reply = point(send, step(selector="#plain"))
    assert (reply["status"], reply["method"]) == ("pointed", "selector")
    # A match that is nowhere on the page leaves it to the registry too.
    reply = point(send, step({"keys": ["none"]}, selector="#plain"))
    assert (reply["status"], reply["method"]) == ("pointed", "selector")


def test_start_goes_to_the_first_step_with_a_place(app, send):
    steps = [step(None, ui_id=None), step({"keys": [keys(send)["File"]]})]
    reply = send({"kind": "doclens:start", "steps": steps})
    assert reply["index"] == 1 and under_tip(app, reply["result"]) == "file"


def test_what_to_make_first_is_said(app, send):
    clip = {"role": "clickable", "name": "Video clip", "userContent": True, "scope": []}
    hop = {
        "key": "zz1",
        "action": "click",
        "label": "Video clip",
        "saved": {**clip, "locators": []},
    }
    match = {"by": "graph", "on_screen": False, "keys": ["zz2"], "route": [hop]}
    reply = point(send, step({**match, "needs": "Video clip"}))
    assert reply == {
        "status": "not_found",
        "reason": "First add a video clip: there is none here yet",
    }
    # Without it, nothing is said beyond that it is not here.
    assert point(send, step(match))["reason"] != reply["reason"]
