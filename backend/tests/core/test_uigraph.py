"""The UI graph, and what may be pressed or sent while exploring. No browser needed."""

import pytest

from doclens.core.uigraph import model
from doclens.core.uigraph.model import Control, Screen, Step, UiGraph
from doclens.core.uigraph.policy import Facts, Opener, Policy, asks_first, judge, may_request


def saved(name):
    css = {"by": "css", "value": f"#{name}", "matches": 1}
    return {"role": "button", "name": name, "scope": [], "locators": [css]}


def graph(version="1"):
    """start -file-> menu -export-> dialog, and start -tab-> tab."""
    screens = {
        "start": {"file", "tab", "play"},
        "menu": {"file", "tab", "play", "export"},
        "dialog": {"mp4", "close"},
        "tabbed": {"file", "tab", "play", "blur"},
    }
    steps = [("start", "file", "menu"), ("menu", "export", "dialog"), ("start", "tab", "tabbed")]
    keys = set().union(*screens.values())
    return UiGraph(
        app="app",
        version=version,
        start="start",
        controls={k: Control(saved=saved(k)) for k in keys},
        screens={k: Screen(name=k, controls=frozenset(v)) for k, v in screens.items()},
        steps=[Step(start=a, action="click", control=c, end=b) for a, c, b in steps],
    )


def controls(way):
    return way and [step.control for step in way]


def test_path_and_route():
    g = graph()
    assert controls(g.path("dialog")) == ["file", "export"]
    assert g.path("start") == [] and g.path("nowhere") is None
    assert controls(g.route("mp4", {"file", "tab", "play"})) == ["file", "export"]
    assert g.route("play", {"play"}) == []


def test_route_from_a_screen_the_graph_does_not_know():
    g = graph()
    # A tab is open and something new is there: the File menu still leads to the dialog.
    assert controls(g.route("mp4", {"file", "blur", "new"})) == ["file", "export"]
    # The menu is open already.
    assert controls(g.route("mp4", {"export"})) == ["export"]
    assert g.route("mp4", {"play"}) is None
    assert g.route("unknown", {"file"}) is None


def test_a_click_only_brings_what_it_opens():
    g = graph()
    # "play" was there before and after File was pressed. Here it is missing: no click helps.
    assert g.route("play", {"file", "tab"}) is None


def test_steps_are_kept_once_and_only_when_they_lead_somewhere():
    g = graph()
    g.add_step(g.steps[0])
    g.add_step(Step(start="menu", action="click", control="play", end="menu"))
    assert len(g.steps) == 3


def test_adding_a_graph():
    g, other = graph(), graph()
    other.controls["more"] = Control(saved=saved("more"))
    other.screens["extra"] = Screen(name="extra", controls=frozenset({"more"}))
    other.add_step(Step(start="dialog", action="click", control="close", end="extra"))
    g.add(other)
    assert controls(g.route("more", {"file"})) == ["file", "export", "close"]
    with pytest.raises(ValueError, match="app 2"):
        g.add(graph(version="2"))


def test_a_broken_graph_is_refused():
    data = graph().model_dump(mode="json")
    data["steps"][0]["end"] = "gone"
    with pytest.raises(ValueError, match="screen that is not in the graph"):
        UiGraph.model_validate(data)


def test_write_and_read(tmp_path):
    path = model.graph_file(tmp_path, "app", "1")
    model.write(graph(), path)
    assert model.read(path) == graph()
    assert [p.name for p in path.parent.iterdir()] == ["app-1.json"]


RECORDING = {
    "doclens": "recording",
    "format": 1,
    "app": "app",
    "version": "1",
    "controls": {"file": saved("file"), "open": saved("open")},
    "screens": {"a": ["file"], "b": ["file", "open"]},
    "steps": [{"from": "a", "to": "b", "action": "click", "control": "file"}],
}


def test_recordings():
    g = model.from_recording(RECORDING)
    assert controls(g.route("open", {"file"})) == ["file"]
    assert g.screens["b"].name == "Recorded > file"
    for part in ({"doclens": "tags"}, {"steps": []}, {"screens": {}}):
        with pytest.raises(ValueError):
            model.from_recording({**RECORDING, **part})


POLICY = Policy(
    allow=(
        Opener("#btnExport", "opens the dialog"),
        Opener(".item", "a small window", r"^Tags…$"),
        Opener("#tabs button", "a panel", again=True),
    ),
    deny=("#danger",),
    writes=(("PUT", r"/api/project"),),
)


@pytest.mark.parametrize(
    ("facts", "kind"),
    [
        # On the list by hand, so the word in its name does not matter.
        (Facts("Export", allowed=(0,)), "press"),
        # The deny list comes before the allow list.
        (Facts("Export", allowed=(0,), denied=(0,)), "refused"),
        (Facts("Export", allowed=(0,), disabled=True), "left alone"),
        (Facts("Tags…", allowed=(1,)), "press"),
        (Facts("Delete clip", allowed=(1,)), "refused"),
        (Facts("Duplicate", allowed=(1,)), "left alone"),
        (Facts("Effects", shows=True), "press"),
        (Facts("Sign out", shows=True), "refused"),
        (Facts("🗑", title="Delete this clip", shows=True), "refused"),
        (Facts("Upload files", shows=True), "refused"),
        (Facts("Buy more", shows=True), "refused"),
        (Facts("Play"), "left alone"),
    ],
)
def test_what_may_be_pressed(facts, kind):
    verdict = judge(facts, POLICY)
    assert verdict.kind == kind
    assert bool(verdict.openers) == (kind == "press")


@pytest.mark.parametrize(
    ("method", "url", "may"),
    [
        ("GET", "http://127.0.0.1:7787/app.js", True),
        ("GET", "blob:http://127.0.0.1:7787/1", True),
        ("PUT", "http://127.0.0.1:7787/api/project", True),
        ("PUT", "http://127.0.0.1:7787/api/projects/other", False),
        ("DELETE", "http://127.0.0.1:7787/api/project", False),
        ("POST", "http://127.0.0.1:7787/api/export/start", False),
        ("GET", "https://fonts.googleapis.com/css", False),
        ("GET", "http://127.0.0.1:7777/api/project", False),
        ("GET", "http://127.0.0.1.example.com:7787/", False),
    ],
)
def test_what_may_be_sent(method, url, may):
    assert may_request(method, url, "http://127.0.0.1:7787/", POLICY) is may


def test_confirmations_are_recognised():
    assert asks_first(["Delete 3 files? This can't be undone."], [])
    assert asks_first([""], ["alertdialog"])
    assert not asks_first(["Export settings", "Keyboard shortcuts"], ["dialog", "button"])


def test_known_controls_are_kept_when_graphs_are_joined_and_must_exist():
    a, b = graph(), graph()
    a.known, b.known = {"btnFile": ("file",)}, {"btnTab": ("tab",)}
    a.add(b)
    assert a.known == {"btnFile": ("file",), "btnTab": ("tab",)}
    with pytest.raises(ValueError, match="not in the graph"):
        UiGraph.model_validate({**graph().model_dump(), "known": {"x": ("nowhere",)}})
