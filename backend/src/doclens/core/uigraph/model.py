"""The UI graph: an app's screens, and which click leads from one to the next.

Controls are kept with the same evidence as tags (extension/lib/uimap/resolve.ts), under
keys the extension gives them. The user's own things share one key per sort, such as "a
video clip", so a graph made on one project fits another.
"""

import json
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Action = Literal["click", "right-click"]
Key = Annotated[str, Field(min_length=1, max_length=20, pattern=r"^[0-9a-z]+$")]
MAX_HOPS = 6


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Control(_Strict):
    saved: dict[str, Any]
    """What the extension needs to find it again (`Saved`)."""
    options: tuple[str, ...] = ()
    """What a list offers. Only read on a scratch project."""

    @property
    def label(self) -> str:
        return self.saved.get("name") or self.css

    @property
    def css(self) -> str:
        return next((x["value"] for x in self.saved["locators"] if x["by"] == "css"), "")

    def __str__(self) -> str:
        return f'{self.saved["role"]} "{self.label}"'


class Screen(_Strict):
    name: str
    """How it was first reached: "Editor > Export"."""
    controls: frozenset[Key]


class Step(_Strict):
    start: Key
    action: Action
    control: Key
    end: Key


class UiGraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: str
    version: str
    start: Key
    """The screen of the app as it opens."""
    controls: dict[Key, Control] = Field(default_factory=dict)
    screens: dict[Key, Screen] = Field(default_factory=dict)
    steps: list[Step] = Field(default_factory=list)
    known: dict[str, tuple[Key, ...]] = Field(default_factory=dict)
    """Registry id -> the controls here that are it (a selector may fit several)."""

    @model_validator(mode="after")
    def _is_whole(self) -> "UiGraph":
        for step in self.steps:
            if step.start not in self.screens or step.end not in self.screens:
                raise ValueError("a step leads from or to a screen that is not in the graph")
            if step.control not in self.controls:
                raise ValueError("a step uses a control that is not in the graph")
        if any(not screen.controls <= self.controls.keys() for screen in self.screens.values()):
            raise ValueError("a screen has a control that is not in the graph")
        if any(not self.controls.keys() >= set(keys) for keys in self.known.values()):
            raise ValueError("a known control is not in the graph")
        return self

    def add_step(self, step: Step) -> None:
        if step.start != step.end and step not in self.steps:
            self.steps.append(step)

    def path(self, screen: str) -> list[Step] | None:
        """The shortest way from the start to a screen."""
        ways: dict[str, list[Step]] = {self.start: []}
        queue = deque([self.start])
        while queue:
            at = queue.popleft()
            if at == screen:
                return ways[at]
            for step in self.steps:
                if step.start == at and step.end not in ways:
                    ways[step.end] = [*ways[at], step]
                    queue.append(step.end)
        return None

    def opens(self, step: Step) -> frozenset[str]:
        """The controls that a step brings on screen."""
        return self.screens[step.end].controls - self.screens[step.start].controls

    def route(
        self, control: str, there: Iterable[str], liked: Callable[[Step], int] | None = None
    ) -> list[Step] | None:
        """The fewest clicks that bring `control` on screen when `there` can be used now.

        It need not start on a screen the graph knows: a step can be taken wherever its
        control is. Of ways that are as short, the one whose first steps are `liked` most is
        taken. None: no way is known.
        """
        steps = sorted(self.steps, key=lambda s: -liked(s)) if liked else self.steps
        first = frozenset(there)
        queue: deque[tuple[frozenset[str], list[Step]]] = deque([(first, [])])
        seen = {first}
        while queue:
            now, way = queue.popleft()
            if control in now:
                return way
            if len(way) == MAX_HOPS:
                continue
            for step in steps:
                if step.control not in now:
                    continue
                before, after = self.screens[step.start].controls, self.screens[step.end].controls
                # Not all of `after`: what was there before the click (a clip, say) need not
                # be in this project, and the click does not bring it.
                then = (now - (before - after)) | (after - before)
                if then not in seen:
                    seen.add(then)
                    queue.append((then, [*way, step]))
        return None

    def add(self, other: "UiGraph") -> None:
        """Take in what another graph of the same version knows."""
        if (other.app, other.version) != (self.app, self.version):
            raise ValueError(
                f"this is for {other.app} {other.version}, the graph for {self.app} {self.version}"
            )
        self.controls = {**other.controls, **self.controls}
        self.screens = {**other.screens, **self.screens}
        self.known = {**other.known, **self.known}
        for step in other.steps:
            self.add_step(step)


def from_recording(data: Mapping[str, Any]) -> UiGraph:
    """The graph in a recording exported from the DevTools panel. Raises ValueError."""
    if data.get("doclens") != "recording" or data.get("format") != 1:
        raise ValueError("this is not a DocLens recording")
    steps = [
        Step(start=s["from"], action=s["action"], control=s["control"], end=s["to"])
        for s in data["steps"]
    ]
    if not steps:
        raise ValueError("the recording has no steps")
    controls = {key: Control(saved=saved) for key, saved in data["controls"].items()}
    names: dict[str, str] = {}
    for s in steps:
        names.setdefault(s.end, f"Recorded > {controls[s.control].label}")
    screens = {
        key: Screen(name=names.get(key, "Recorded"), controls=frozenset(keys))
        for key, keys in data["screens"].items()
    }
    return UiGraph(
        app=data["app"],
        version=data["version"],
        start=steps[0].start,
        controls=controls,
        screens=screens,
        steps=steps,
    )


def graph_file(data_dir: Path, app: str, version: str) -> Path:
    return data_dir / "uigraph" / f"{app}-{version}.json"


def write(graph: UiGraph, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = graph.model_dump(mode="json")
    for screen in data["screens"].values():
        screen["controls"].sort()
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)  # never leaves half a graph


def read(path: Path) -> UiGraph:
    return UiGraph.model_validate_json(path.read_text(encoding="utf-8"))
