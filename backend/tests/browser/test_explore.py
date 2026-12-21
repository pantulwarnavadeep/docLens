"""Exploring an app by itself, and recording the way around by hand."""

import json

import pytest

from doclens.core.evals.devtools import open_panel
from doclens.core.uigraph.explore import Explorer, Guard, Walker, replay
from doclens.core.uigraph.model import UiGraph, from_recording
from doclens.core.uigraph.policy import Opener, Policy

OPENS = Opener(".opens", "shows something")


@pytest.fixture
def app(browser, site):
    """(page, url): the made-up app."""
    url = f"{site}/menus.html"
    browser.page.set_viewport_size({"width": 1200, "height": 1000})
    browser.page.goto(url)
    return browser.page, url


@pytest.fixture
def explore(browser, site, app):
    """Explore it with these openers: what was found, and the ids of all that was pressed."""
    page, url = app
    pressed, sent = [], []

    def seen(request):
        if "pressed=" in request.url:
            pressed.append(request.url.split("pressed=")[1])

    def arrived(request):
        sent.append((request.method, request.url))

    def run(*allow, deny=("#never",)):
        policy = Policy(allow=allow, deny=deny)
        walker = Walker(page, lambda m: browser.send(site, m), url, "#timelinePanel")
        with Guard(page, url, policy) as guard:
            found = Explorer(
                walker,
                guard,
                policy,
                lambda: page.evaluate("window.project"),
                lambda start: UiGraph.model_construct(app="fablecut", version="9.9.9", start=start),
                areas=(("Tabs", "[role=tablist]"),),
                marks=("#file", "#nowhere"),
                private="holiday",
            ).run()
        graph = UiGraph.model_validate(found.graph.model_dump())
        return found, graph, pressed, sent, walker

    page.on("request", seen)
    page.on("requestfinished", arrived)
    yield run
    page.remove_listener("request", seen)
    page.remove_listener("requestfinished", arrived)


def key_of(graph, css):
    return next(k for k, c in graph.controls.items() if c.css == css)


def test_explores_menus_tabs_and_dialogs(explore):
    found, graph, _, _, walker = explore(OPENS)
    assert found.stopped is None
    assert not [p for p in found.presses if p.result.startswith("not pressed")]
    start = graph.screens[graph.start].controls
    for css, way in (
        ("#recent", ["#file"]),
        ("#start", ["#file", "#export"]),
        ("#less", ["#file", "#export", "Details"]),
        ("#sound", ["Sounds"]),
        ("#statsMore", ["#sends"]),
    ):
        route = graph.route(key_of(graph, css), start)
        steps = [graph.controls[s.control] for s in route]
        assert [c.label if c.label in way else c.css for c in steps] == way
    assert graph.controls[key_of(graph, "#format")].options == ("MP4", "WebM")
    assert found.marks == {"#file": {key_of(graph, "#file")}}
    # The open menu holds a twin of this tab's mark. It is still one control, on both screens.
    tab = [k for k, c in graph.controls.items() if c.label == "Effects"]
    assert len(tab) == 1 and found.areas[tab[0]] == "Tabs"
    assert sum(tab[0] in s.controls for s in graph.screens.values()) > 2
    assert all(r.ok for r in replay(walker, graph, lambda _: None))
    assert "holiday" not in graph.model_dump_json()


def test_dangerous_and_unknown_controls_are_never_pressed(explore):
    found, graph, pressed, _, _ = explore(OPENS)
    assert not {"erase", "start", "never", "plain", "recent", "asks", "changes"} & set(pressed)
    why = {graph.controls[k].css: (v.kind, v.why) for k, v in found.verdicts.items()}
    assert why["#erase"] == ("refused", 'says "delete"')
    assert why["#start"] == ("refused", 'says "export"')
    assert why["#never"] == ("refused", "on the deny list (#never)")
    assert why["#plain"] == ("left alone", "not on the allow list")


def test_writes_and_other_computers_are_blocked(explore):
    found, _, _, sent, _ = explore(OPENS)
    line = next(p for p in found.presses if "Statistics" in p.control)
    assert sorted(b.split(" ")[0] for b in line.blocked) == ["GET", "POST"]
    assert all(method == "GET" and "127.0.0.1" in url for method, url in sent)


@pytest.mark.parametrize(
    ("trap", "says"),
    [
        ("#asks", "a dialog: confirm: Tidy everything?"),
        ("#asksInPage", "asks for confirmation"),
        ("#changes", "changed the project"),
    ],
)
def test_a_trap_ends_the_run(explore, trap, says):
    found, _, pressed, _, _ = explore(Opener(trap, "thought to be harmless"), OPENS)
    assert says in found.stopped
    assert pressed[-1] == trap[1:], "nothing is pressed after it"


@pytest.fixture
def panel(browser, app):
    browser.worker.evaluate("() => chrome.storage.local.remove(['tags', 'recording'])")
    with open_panel(browser) as opened:
        yield opened


COUNT = "return document.querySelector('.recorded')?.textContent.startsWith(args[0])"


def test_a_recording_becomes_a_graph(browser, site, app, panel):
    page, _ = app
    panel.click("Record my clicks")
    panel.wait("return !!button('Stop recording', document)")
    page.click("#file")
    panel.wait(COUNT, "1 step,")
    page.click("#export")
    panel.wait(COUNT, "2 steps,")
    panel.click("Stop recording")
    panel.wait("return !!button('Record my clicks', document)")
    page.click("#tabs [data-side=b]")
    page.wait_for_timeout(700)
    file = browser.send(site, {"kind": "doclens:record-export"})["file"]
    assert "holiday" not in json.dumps(file)
    graph = from_recording(file)
    assert (graph.app, graph.version, len(graph.steps)) == ("fablecut", "9.9.9", 2)
    route = graph.route(key_of(graph, "#start"), graph.screens[graph.start].controls)
    assert [graph.controls[s.control].css for s in route] == ["#file", "#export"]
    panel.click("Clear recording")
    panel.wait(COUNT, "0 steps,")


def test_clicks_that_pick_an_element_are_not_recorded(app, panel):
    page, _ = app
    panel.click("Record my clicks")
    panel.wait("return !!button('Stop recording', document)")
    box = page.locator("#file").bounding_box()
    panel.pick(box["x"] + 5, box["y"] + 5)
    page.click(
        "#tabs [data-side=b]"
    )  # one real step, so that a wrong one before it would be counted too
    panel.wait(COUNT, "1 step,")


ASK = (
    "const e = document.querySelector('[name=asked]');"
    "Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(e, args[0]);"
    "e.dispatchEvent(new Event('input', { bubbles: true }))"
)


def test_a_task_keeps_every_click_in_order_with_the_ways_of_asking(browser, site, app, panel):
    page, _ = app
    panel.run(ASK, "How do I export?\n\n  get my video out  \nHow do I export?")
    panel.click("Record a task")
    panel.wait("return !!button('Finish task', document)")
    assert not panel.run("return !!button('Record my clicks', document)")
    for css in ("#file", "#export", "#start", "#start"):  # the same click twice counts once
        page.click(css)
        page.wait_for_timeout(700)
    panel.click("Finish task")
    panel.wait(COUNT, "2 steps,")
    panel.wait("return document.querySelector('.tasks')?.textContent.includes(args[0])", "3 clicks")
    file = browser.send(site, {"kind": "doclens:record-export"})["file"]
    (task,) = file["tasks"]
    assert task["asked"] == ["How do I export?", "get my video out"]
    controls = file["controls"]
    css = [
        next(x["value"] for x in controls[s["control"]]["locators"] if x["by"] == "css")
        for s in task["steps"]
    ]
    assert css == [
        "#file",
        "#export",
        "#start",
    ]
    # The way around is still learnt as before.
    assert len(from_recording(file).steps) == 2
    assert panel.run("return document.querySelector('[name=asked]').value") == ""
