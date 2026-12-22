"""From the control a step names to the one on the user's page.

Everything here runs on this computer, after the model has answered. The page is known by
the keys of the controls that can be used now (extension/lib/uimap/screen.ts). In order:

1. a tag the user made for it;
2. the control itself, when one of its keys is on the page;
3. the way to it, from what is on the page now, by the UI graph;
4. when there is none, but the way from the app's first screen starts at something of the
   user's own that the page lacks (a clip, in an empty project): that it is needed first.

When none applies, the step keeps what the registry says (a selector, a hand-written way).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from doclens.core.guide.candidates import words
from doclens.core.guide.catalog import Catalog
from doclens.core.uigraph.model import Step

Text = Annotated[str, Field(max_length=300)]
KeyText = Annotated[str, Field(min_length=1, max_length=20, pattern=r"^[0-9a-z]+$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PageControl(_Strict):
    """One control that can be used now. Names of the user's own things are left out."""

    key: KeyText
    role: Text
    name: Text
    title: Text = ""
    near: Text = ""
    panels: list[Text] = Field(default_factory=list, max_length=20)
    kind: Literal["control", "canvas", "heading", "dialog", "frame"] = "control"
    disabled: bool = False


class PageTag(_Strict):
    """An element the user marked by hand in the DevTools panel."""

    id: Annotated[str, Field(max_length=100)]
    label: Text
    task: Text = ""
    key: KeyText | None = None
    """None: it is not in the page now."""
    open: bool = False


class Page(_Strict):
    version: Annotated[str, Field(max_length=100)]
    controls: list[PageControl] = Field(max_length=5000)
    tags: list[PageTag] = Field(default_factory=list, max_length=500)
    share: bool = False
    """The user allows cloud models to see this list."""

    @property
    def open(self) -> frozenset[str]:
        return frozenset(c.key for c in self.controls)


@dataclass(frozen=True)
class Hop:
    key: str
    action: str
    label: str
    saved: dict[str, Any]


@dataclass(frozen=True)
class Match:
    by: Literal["tag", "page", "graph"]
    on_screen: bool
    keys: tuple[str, ...] = ()
    """Any of these is the control."""
    tag: str | None = None
    """The id of the user's tag."""
    saved: dict[str, Any] | None = None
    """To find it again when its key has changed."""
    route: tuple[Hop, ...] = field(default=())
    """What to press first, in order, when it is not on screen."""
    needs: str | None = None
    """Something of the user's own the page lacks, such as "Video clip", that the way
    starts from. Then `route` is the way from the app's first screen, to tell, not to take."""


def match(catalog: Catalog, ui_id: str, page: Page, said: str = "") -> Match | None:
    """`said`: the question and the step. They settle which of two ways is meant: to the
    speed of a video lead both a video clip and an audio clip."""
    graph, keys = catalog.graph, catalog.keys.get(ui_id, ())
    if not keys:
        return None
    there = page.open
    if here := tuple(k for k in keys if k in there):
        here = _most_said(catalog, here, said)
        saved = graph.controls[here[0]].saved if here[0] in graph.controls else None
        return Match("page", True, here, saved=saved)
    saved = next((graph.controls[k].saved for k in keys if k in graph.controls), None)
    liked = _said_in(catalog, said)
    if found := _shortest(catalog, keys, there, liked):
        key, way = found
        route = _hops(catalog, way)
        return Match("graph", False, keys, saved=graph.controls[key].saved, route=route)
    if not (found := _shortest(catalog, keys, catalog.start, liked)):
        return None
    key, way = found
    mine = [
        s.control
        for s in way
        if s.control not in there and graph.controls[s.control].saved.get("userContent")
    ]
    if not mine:
        return None
    route, needs = _hops(catalog, way), graph.controls[mine[0]].label
    return Match("graph", False, keys, saved=graph.controls[key].saved, route=route, needs=needs)


def _shortest(
    catalog: Catalog, keys: Sequence[str], there: frozenset[str], liked: Callable[[Step], int]
) -> tuple[str, list[Step]] | None:
    """The key with the shortest way from `there`; of ties, the way spoken of most."""
    ways = [(k, way) for k in keys if (way := catalog.graph.route(k, there, liked))]
    if not ways:
        return None
    return min(ways, key=lambda found: (len(found[1]), -sum(map(liked, found[1]))))


def _most_said(catalog: Catalog, keys: tuple[str, ...], said: str) -> tuple[str, ...]:
    """Of several kinds on the page, those the text names: "the video clip" of four clips.
    When it names none of them apart, all."""
    spoken, controls = words(said), catalog.graph.controls
    told = {k: len(words(controls[k].label) & spoken) if k in controls else 0 for k in keys}
    best = max(told.values())
    return tuple(k for k in keys if told[k] == best) if best > min(told.values()) else keys


def _said_in(catalog: Catalog, said: str) -> Callable[[Step], int]:
    """How many words of a step's control are in a text."""
    spoken = words(said)
    return lambda step: len(words(catalog.graph.controls[step.control].label) & spoken)


def _hops(catalog: Catalog, way: Sequence[Any]) -> tuple[Hop, ...]:
    controls = catalog.graph.controls
    return tuple(
        Hop(s.control, s.action, controls[s.control].label, controls[s.control].saved) for s in way
    )


def tagged(catalog: Catalog, tag: PageTag, page: Page) -> Match:
    if tag.open or tag.key is None or catalog.graph is None:
        return Match("tag", tag.open, (tag.key,) if tag.key else (), tag=tag.id)
    way = catalog.graph.route(tag.key, page.open, _said_in(catalog, tag.label)) or []
    return Match("tag", False, (tag.key,), tag=tag.id, route=_hops(catalog, way))


def tags_for(
    question: str, steps: Sequence[tuple[str, Match | None]], tags: Sequence[PageTag]
) -> dict[int, PageTag]:
    """Which steps the user's tags belong to, as step number -> tag.

    `steps` are the instructions with what was matched so far. A tag belongs to the step
    that already leads to the tagged element. Otherwise to the first step that says all the
    words of its label, or all the words of its task; and if the question says all the words
    of its task and there is one step, to that one. Each tag is used once, and a step gets
    the tag that says the most.
    """
    claims: list[tuple[int, int, PageTag]] = []
    for tag in tags:
        own = next((n for n, (_, m) in enumerate(steps) if m and tag.key in m.keys), None)
        if own is not None:
            claims.append((1000, own, tag))
            continue
        label, task = words(tag.label), words(tag.task)
        for n, (instruction, _) in enumerate(steps):
            said = words(instruction)
            fits = [w for w in (label, task) if w and w <= said]
            if len(steps) == 1 and len(task) > 1 and task <= words(question):
                fits.append(task)
            if fits:
                claims.append((max(map(len, fits)), n, tag))
                break
    chosen: dict[int, PageTag] = {}
    for _, n, tag in sorted(claims, key=lambda c: -c[0]):
        chosen.setdefault(n, tag)
    return chosen
