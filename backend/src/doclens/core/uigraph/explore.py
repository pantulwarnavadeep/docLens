"""Explore an app by itself: open its menus, tabs and dialogs, and note what appears.

Runs only in a browser and on a project made for it (the caller starts both). Screens are
visited breadth first, so each is known by the shortest way to it. To get back to a screen
the page is loaded anew and the way is walked again; what can be walked again is also what
a user can be told to do.
"""

import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from doclens.core.uigraph.model import Control, Screen, Step, UiGraph
from doclens.core.uigraph.policy import (
    Opener,
    Policy,
    Verdict,
    asks_first,
    facts_from,
    judge,
    may_request,
)

Send = Callable[[Mapping[str, Any]], dict[str, Any]]

_AT = """
const at = ([scope, css]) => {
  try {
    let root = document;
    for (const step of scope) {
      const host = root.querySelector(step);
      root = host.contentDocument || host.shadowRoot;
    }
    return root.querySelector(css);
  } catch { return null; }
};"""
_FACTS = (
    "([items, allow, deny, areas, marks]) => {"
    + _AT
    + """
  const fits = (list, test) => list.flatMap((css, i) => (test(css) ? [i] : []));
  const isDialog = (e) => e.matches('dialog, [role*=dialog]');
  const marked = (e, css) => {
    try {
      if (e.matches(css) || (!!e.control && e.control.matches(css))) return true;
      return isDialog(e) && !!e.parentElement && e.parentElement.matches(css);
    } catch { return false; }
  };
  return items.map((item) => {
    const e = at(item);
    if (!e) return null;
    const isList = e.localName === 'select';
    return {
      allowed: fits(allow, (css) => e.matches(css)),
      denied: fits(deny, (css) => e.closest(css)),
      shows: e.matches('[role=tab], [aria-haspopup], [aria-expanded], summary'),
      disabled: e.matches(':disabled, [aria-disabled=true]'),
      options: isList ? [...e.options].map((o) => o.text.trim()).slice(0, 80) : [],
      said: isDialog(e) || /^H[1-3]$/.test(e.tagName) ? e.innerText.slice(0, 600) : '',
      area: areas.findIndex((css) => e.closest(css)),
      marks: fits(marks, (css) => marked(e, css)),
    };
  });
}"""
)
_POINT = (
    "(item) => {"
    + _AT
    + """
  const e = at(item);
  if (!e) return null;
  e.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
  const r = e.getBoundingClientRect();
  for (const fy of [0.5, 0.25, 0.75, 0.1]) for (const fx of [0.5, 0.25, 0.75, 0.1]) {
    const [x, y] = [r.x + r.width * fx, r.y + r.height * fy];
    let hit = document.elementFromPoint(x, y);
    while (hit && hit.shadowRoot && hit !== e) hit = hit.shadowRoot.elementFromPoint(x, y);
    if (!hit || !e.contains(hit)) continue;
    const inner = hit.closest('button, input, select, a');  // not a button inside it
    if (!inner || inner === e || !e.contains(inner)) return [x, y];
  }
  return null;
}"""
)


class Stopped(Exception):
    """Exploring ended early, to be safe. What was found so far is kept."""


@dataclass
class Press:
    """One line of the action log."""

    screen: str
    action: str
    control: str
    why: str
    result: str = ""
    blocked: list[str] = field(default_factory=list)
    """Requests the browser refused during it."""
    project: str = "unchanged"


@dataclass
class Found:
    graph: UiGraph
    presses: list[Press] = field(default_factory=list)
    verdicts: dict[str, Verdict] = field(default_factory=dict)
    """By control key."""
    areas: dict[str, str] = field(default_factory=dict)
    """Which part of the window each control is in."""
    marks: dict[str, set[str]] = field(default_factory=dict)
    """For each mark asked for (a CSS selector): the controls it fits."""
    stopped: str | None = None


class Guard:
    """Refuses requests that could change or send something. Notes what must end the run:
    a dialog of the browser, a download, a new window."""

    def __init__(self, page: Any, home: str, policy: Policy):
        self._page, self._home, self._policy = page, home, policy
        self.blocked: list[str] = []
        self.alarms: list[str] = []
        self._hears = {
            "dialog": self._dialog,
            "download": lambda d: (self.alarms.append("a download"), d.cancel()),
            "popup": lambda p: (self.alarms.append(f"a new window: {p.url}"), p.close()),
        }

    def __enter__(self) -> "Guard":
        self._page.route("**/*", self._request)
        for event, hear in self._hears.items():
            self._page.on(event, hear)
        return self

    def __exit__(self, *_: object) -> None:
        self._page.unroute("**/*", self._request)
        for event, hear in self._hears.items():
            self._page.remove_listener(event, hear)

    def _request(self, route: Any) -> None:
        request = route.request
        if may_request(request.method, request.url, self._home, self._policy):
            route.continue_()
            return
        self.blocked.append(f"{request.method} {request.url.split('?')[0]}")
        route.abort()

    def _dialog(self, dialog: Any) -> None:
        if dialog.type == "beforeunload":
            dialog.accept()  # leaving the page to load it anew
            return
        self.alarms.append(f"a dialog: {dialog.type}: {dialog.message}")
        dialog.dismiss()


class Walker:
    """Moves through the app by a graph: loads it, reads the screen, presses controls."""

    def __init__(self, page: Any, send: Send, home: str, ready: str):
        self.page, self._send, self._home, self._ready = page, send, home, ready

    def screen(self, known: Sequence[str] = ()) -> dict[str, Any]:
        reply = self._send({"kind": "doclens:screen", "known": list(known)})
        if "screen" not in reply:
            raise RuntimeError(f"the extension gave no screen: {reply}")
        return reply["screen"]

    def settled(
        self, known: Sequence[str] = (), quiet: float = 0.4, most: float = 6
    ) -> dict[str, Any]:
        """The screen once it has stayed the same for `quiet` seconds."""
        seen = self.screen(known)
        since = began = time.monotonic()
        while time.monotonic() - since < quiet and time.monotonic() - began < most:
            self.page.wait_for_timeout(80)
            now = self.screen(known)
            if now["id"] != seen["id"]:
                since = time.monotonic()
            seen = now
        return seen

    def load(self) -> None:
        """The app as someone sees it who opens the project for the first time."""
        self.page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
        self.page.mouse.move(0, 0)
        self.page.goto(self._home)
        self.page.wait_for_selector(self._ready)

    def press(self, key: str, action: str) -> bool:
        """Press a control with the real mouse. False: it is not there to press."""
        at = self._send({"kind": "doclens:at", "key": key}).get("at")
        point = self.page.evaluate(_POINT, at) if at else None
        if point is None:
            return False
        self.page.mouse.click(*point, button="right" if action == "right-click" else "left")
        # Off the control again, so that its tooltip or hover look is not part of the screen.
        self.page.mouse.move(0, 0)
        return True


class Explorer:
    def __init__(
        self,
        walker: Walker,
        guard: Guard,
        policy: Policy,
        project: Callable[[], str],
        graph_of: Callable[[str], UiGraph],
        *,
        areas: Sequence[tuple[str, str]] = (),
        marks: Sequence[str] = (),
        private: str | None = None,
        max_depth: int = 4,
        max_screens: int = 120,
        say: Callable[[str], None] = lambda _: None,
    ):
        self._walker, self._guard, self._policy = walker, guard, policy
        self._project, self._graph_of = project, graph_of
        self._areas, self._marks = list(areas), list(marks)
        self._private = private
        """Part of every name the scratch project gives. Some lists offer the user's clips."""
        self._max_depth, self._max_screens, self._say = max_depth, max_screens, say
        self._at: str | None = None
        self._tried: set[tuple[str, str, tuple[str, ...]]] = set()
        self._selected: dict[str, tuple[str, ...]] = {}
        """For each screen, which thing of the user's is selected in it."""

    def run(self) -> Found:
        self._walker.load()
        first = self._walker.settled(quiet=1.5, most=15)
        graph = self._graph_of(first["id"])
        found = Found(graph)
        self._before = self._project()
        self._keep(found, first, "Editor", ())
        queue = deque([first["id"]])
        self._at = first["id"]
        try:
            while queue:
                key = queue.popleft()
                for control, opener in self._todo(found, key):
                    new = self._try(found, key, control, opener)
                    if new:
                        queue.append(new)
        except Stopped as reason:
            found.stopped = str(reason)
        return found

    def _keep(
        self, found: Found, seen: Mapping[str, Any], name: str, selected: tuple[str, ...]
    ) -> None:
        """Take a screen that was not known into the graph, and judge what is new on it."""
        graph = found.graph
        fresh = {key: Control(saved=saved) for key, saved in seen["fresh"].items()}
        raw = self._walker.page.evaluate(
            _FACTS,
            [
                [[c.saved["scope"], c.css] for c in fresh.values()],
                [o.css for o in self._policy.allow],
                list(self._policy.deny),
                [css for _, css in self._areas],
                self._marks,
            ],
        )
        said, roles = [], []
        for (key, control), facts in zip(fresh.items(), raw, strict=True):
            saved = control.saved
            if facts is None:
                found.verdicts[key] = Verdict("left alone", "it went away at once")
            elif saved["kind"] not in ("control", "canvas"):
                found.verdicts[key] = Verdict("not a control", saved["kind"])
            else:
                # Both of an element's texts count: "Trash" with the tooltip "Delete".
                title = saved.get("title") or ""
                found.verdicts[key] = judge(facts_from(facts, saved["name"], title), self._policy)
            if facts is not None:
                options = (
                    o for o in facts["options"] if not self._private or self._private not in o
                )
                control = Control(saved=saved, options=tuple(options))
                if facts["area"] >= 0:
                    found.areas[key] = self._areas[facts["area"]][0]
                for i in facts["marks"]:
                    found.marks.setdefault(self._marks[i], set()).add(key)
                said.append(facts["said"])
                roles.append(saved["role"])
            graph.controls[key] = control
        graph.screens[seen["id"]] = Screen(name=name, controls=frozenset(seen["keys"]))
        self._selected[seen["id"]] = selected
        if asks_first(said, roles):
            raise Stopped(f'"{name}" asks for confirmation; nothing in it was pressed')

    def _todo(self, found: Found, key: str) -> list[tuple[str, Opener]]:
        graph = found.graph
        path = graph.path(key)
        if path is None or len(path) >= self._max_depth or len(graph.screens) >= self._max_screens:
            return []
        selected = self._selected[key]
        todo = []
        for control in sorted(graph.screens[key].controls, key=lambda c: str(graph.controls[c])):
            for opener in found.verdicts[control].openers:
                context = selected if opener.again else ()
                if (control, opener.action, context) not in self._tried:
                    self._tried.add((control, opener.action, context))
                    todo.append((control, opener))
        return todo

    def _try(self, found: Found, key: str, control: str, opener: Opener) -> str | None:
        graph, name = found.graph, found.graph.screens[key].name
        what = graph.controls[control]
        line = Press(name, opener.action, str(what), opener.why)
        if not self._go(graph, key):
            line.result = "not pressed: could not get back to this screen"
            found.presses.append(line)
            return None
        self._guard.blocked.clear()
        if not self._walker.press(control, opener.action):
            line.result = "not pressed: something is drawn over it"
            found.presses.append(line)
            return None
        found.presses.append(line)
        seen = self._walker.settled(list(graph.controls))
        self._at = seen["id"]
        line.blocked = list(dict.fromkeys(self._guard.blocked))
        self._check_safe(line)
        new = seen["id"] not in graph.screens
        if new:
            mine = graph.controls[control].saved.get("userContent") and opener.action == "click"
            selected = (control,) if mine else self._selected[key]
            label = f"right-click {what.label}" if opener.action == "right-click" else what.label
            # Noted before it is judged: a screen that asks for confirmation ends the run.
            line.result = "opened a screen"
            self._keep(found, seen, f"{name} > {label}", selected)
        step = Step(start=key, action=opener.action, control=control, end=seen["id"])
        graph.add_step(step)
        if seen["id"] == key:
            line.result = "nothing changed"
        elif new:
            line.result = f"opened {len(graph.opens(step))} controls"
        else:
            line.result = f'led to "{graph.screens[seen["id"]].name}"'
        self._say(f"{name} > {what}: {line.result}")
        return seen["id"] if new else None

    def _check_safe(self, line: Press) -> None:
        if self._guard.alarms:
            line.result = f"stopped by {self._guard.alarms[-1]}"
            raise Stopped(f"{line.control} on {line.screen}: {line.result}")
        if self._project() != self._before:
            line.project = line.result = "CHANGED"
            raise Stopped(f"{line.control} on {line.screen} changed the project")

    def _go(self, graph: UiGraph, key: str) -> bool:
        """Get to a known screen: as it is, with Escape, or from the start."""
        if self._at == key:
            return True
        if self._at is not None:
            self._walker.page.keyboard.press("Escape")
            self._at = self._walker.settled(list(graph.controls), quiet=0.2)["id"]
            if self._at == key:
                return True
        for _ in range(2):
            if walk(self._walker, graph, graph.path(key) or []):
                self._at = key
                return True
        self._at = None
        return False


def walk(walker: Walker, graph: UiGraph, path: Sequence[Step]) -> bool:
    """Load the app and take these steps. True: each led to the screen it should."""
    walker.load()
    known = list(graph.controls)
    if not _arrives(walker, graph.start, known, 10):
        return False
    for step in path:
        if not walker.press(step.control, step.action):
            return False
        if not _arrives(walker, step.end, known, 6):
            return False
    return True


def _arrives(walker: Walker, screen: str, known: Sequence[str], most: float) -> bool:
    end = time.monotonic() + most
    while time.monotonic() < end:
        if walker.screen(known)["id"] == screen:
            return True
        walker.page.wait_for_timeout(80)
    return False


@dataclass
class Replayed:
    """A screen looked for again, in another session and project."""

    name: str
    wanted: int
    """Controls that its last step should bring on screen."""
    missing: list[str] = field(default_factory=list)
    problem: str | None = None

    def __str__(self) -> str:
        if self.problem:
            return self.problem
        there = f"{self.wanted - len(self.missing)} of {self.wanted}"
        return f"{there}; not {', '.join(self.missing)}" if self.missing else there

    @property
    def ok(self) -> bool:
        return self.problem is None and not self.missing


def replay(walker: Walker, graph: UiGraph, say: Callable[[str], None]) -> list[Replayed]:
    """Walk to every screen of a finished graph, and see whether the same appears there."""
    results, known = [], list(graph.controls)
    for key, screen in graph.screens.items():
        path = graph.path(key)
        if not path:
            continue
        wanted = graph.opens(path[-1]) or screen.controls
        result = Replayed(screen.name, len(wanted))
        walker.load()
        walker.settled(known)
        for step in path:
            if not walker.press(step.control, step.action):
                result.problem = f"could not press {graph.controls[step.control]}"
                break
            seen = walker.settled(known)
        else:
            result.missing = sorted(str(graph.controls[k]) for k in wanted - set(seen["keys"]))
        results.append(result)
        say(f"{'ok  ' if result.ok else 'MISS'} {screen.name} {result}")
    return results
