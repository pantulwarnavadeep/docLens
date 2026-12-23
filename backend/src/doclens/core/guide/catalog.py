"""Every control a step may point at: the docs' registry joined with the UI graph.

The registry knows what the docs call a control, its shortcut and its tooltip. The graph
knows which controls the app really shows, under keys the live page has too, and how to get
to them. A control of the graph that no registry entry describes gets an entry of its own.
"""

import math
import re
from collections.abc import Callable, Mapping, Sequence

from doclens.core.guide.candidates import fill, phrase, words
from doclens.core.guide.said import SENTENCES
from doclens.core.schemas import ElementType, UIEntry
from doclens.core.uigraph.model import Control, UiGraph
from doclens.core.uigraph.policy import DANGER

Embed = Callable[[Sequence[str]], list[Sequence[float]]]
Describe = Callable[[Control], str | None]
"""An app's note on a control, such as the project value it sets."""

FROM_GRAPH = "ui:"
"""Starts the id of an entry made from the graph."""
FROM_PAGE = "page:"
"""Starts the id of an entry made from the live page."""
_TYPES = {
    "button": ElementType.BUTTON,
    "link": ElementType.LINK,
    "tab": ElementType.TAB,
    "menuitem": ElementType.MENU_ITEM,
    "textbox": ElementType.TEXT_FIELD,
    "searchbox": ElementType.TEXT_FIELD,
    "spinbutton": ElementType.TEXT_FIELD,
    "combobox": ElementType.DROPDOWN,
    "listbox": ElementType.DROPDOWN,
    "checkbox": ElementType.CHECKBOX,
    "radio": ElementType.CHECKBOX,
    "switch": ElementType.CHECKBOX,
    "slider": ElementType.SLIDER,
}
_PRESSED = frozenset({ElementType.BUTTON, ElementType.MENU_ITEM, ElementType.LINK})
_ECHO = frozenset({"option"})
"""Entries of a search box only repeat what the app has elsewhere."""
MAX_OPTIONS = 100


def element_type(role: str) -> ElementType:
    return _TYPES.get(role, ElementType.OTHER)


class Catalog:
    def __init__(
        self,
        entries: Sequence[UIEntry],
        defaults: Mapping[str, str] | None = None,
        graph: UiGraph | None = None,
        embed: Embed | None = None,
        describe: Describe | None = None,
        said: Mapping[str, Sequence[str]] | None = None,
    ) -> None:
        """`said`: what the docs say about each name they put in bold (see `said.py`)."""
        self.graph = graph
        self._said = said or {}
        self._describe = describe or (lambda control: None)
        self.keys: dict[str, tuple[str, ...]] = {}
        """Entry id -> the keys it has in the graph and on the live page."""
        self._defaults = dict(defaults or {})
        self._embed = embed
        self._vectors: list[Sequence[float]] | None = None
        self.entries = list(entries)
        if graph is None or not entries:
            return
        self._start = graph.screens[graph.start].controls
        self._hops: dict[str, list[str]] = {}
        for entry in entries:
            keys = graph.known.get(entry.ui_id) or self._by_name(entry)
            if keys:
                self.keys[entry.ui_id] = tuple(keys)
        self.entries = [self._with_details(entry) for entry in entries]
        self.entries += self._graph_only(entries[0])

    @property
    def start(self) -> frozenset[str]:
        """The controls of the app's first screen, as explored on a scratch project."""
        return self._start

    def about(self, entry: UIEntry) -> str:
        """What is compared with the question's meaning: the control's name, description,
        path and area, and what the docs say about it."""
        label = fill(entry.label, self._defaults)
        path = " > ".join(entry.menu_path or [])
        name = phrase(label)
        said = self._said.get(name, ())[:SENTENCES] if len(name) >= 3 else ()
        parts = [label, entry.description or "", path, entry.area, *said]
        return " | ".join(p for p in parts if p)

    def nearness(self, question: str) -> dict[str, float]:
        """How close each entry's meaning is to the question's, from -1 to 1."""
        if self._embed is None:
            return {}
        if self._vectors is None:
            self._vectors = [_unit(v) for v in self._embed([self.about(e) for e in self.entries])]
        asked = _unit(self._embed([question])[0])
        return {
            entry.ui_id: math.sumprod(asked, vector)
            for entry, vector in zip(self.entries, self._vectors, strict=True)
        }

    # --- joining the two

    def hops(self, key: str) -> list[str]:
        """The labels to press on the way from the app's first screen to a control."""
        assert self.graph is not None
        if key not in self._hops:
            way = self.graph.route(key, self._start) or []
            self._hops[key] = [self.graph.controls[s.control].label for s in way]
        return self._hops[key]

    def _by_name(self, entry: UIEntry) -> tuple[str, ...]:
        """For an entry without a selector, such as a menu item: the controls with its name
        that are reached through, or are in, what its menu path names last."""
        assert self.graph is not None
        holders = [p for p in entry.menu_path or () if p != entry.label]
        keys_only = entry.element_type == ElementType.SHORTCUT
        if entry.expected_selector or not holders or keys_only:
            return ()
        name = phrase(entry.label)
        around = words(holders[-1])
        section = entry.element_type == ElementType.SECTION
        pressed = entry.element_type in _PRESSED
        found: dict[int, list[str]] = {}
        for key, control in self.graph.controls.items():
            if not name or phrase(control.label) != name or control.saved["role"] in _ECHO:
                continue
            if (control.saved.get("kind") == "heading") != section:
                continue
            # "Tags…" in a menu is not the field called Tags.
            if pressed and element_type(control.saved["role"]) not in {
                *_PRESSED,
                ElementType.OTHER,
            }:
                continue
            here = " ".join([*self.hops(key), *control.saved.get("parentPath", [])])
            if shared := len(around & words(here)):
                found.setdefault(shared, []).append(key)
        return tuple(sorted(found[max(found)])) if found else ()

    def _with_details(self, entry: UIEntry) -> UIEntry:
        """What the graph adds to the docs' description: the options and the app's note."""
        assert self.graph is not None
        controls = [self.graph.controls[k] for k in self.keys.get(entry.ui_id, ())]
        options = next((c.options for c in controls if c.options), ())
        note = next((n for c in controls if (n := self._describe(c))), None)
        # The note first: the Controls list cuts long descriptions.
        added = [note] if note else []
        added += [f"offers: {_cut(', '.join(options))}"] if options else []
        if not added:
            return entry
        about = "; ".join([*([entry.description] if entry.description else []), *added])
        return entry.model_copy(update={"description": about})

    def _graph_only(self, model: UIEntry) -> list[UIEntry]:
        """Entries for the controls no registry entry describes. Those that read the same
        and are reached the same way share one."""
        assert self.graph is not None
        taken = {key for keys in self.keys.values() for key in keys}
        groups: dict[tuple[str, ...], list[str]] = {}
        for key, control in sorted(self.graph.controls.items()):
            saved = control.saved
            if key in taken or saved["role"] in _ECHO:
                continue
            if saved.get("kind") not in ("control", "canvas") or not is_control(control.label):
                continue
            hops = self.hops(key)
            groups.setdefault((saved["role"], control.label, *hops[-1:]), []).append(key)
        made = []
        for keys in groups.values():
            control = self.graph.controls[keys[0]]
            hops = self.hops(keys[0])
            entry = entry_for(FROM_GRAPH + keys[0], control, model, hops, self._describe(control))
            self.keys[entry.ui_id] = tuple(keys)
            made.append(entry)
        return made


def is_control(name: str) -> bool:
    """Can it be spoken of? Not when it has no words, or when the extension cut a name out
    of it ("… 4 KB"): then it is one of many files."""
    return bool(words(name)) and "…" not in name.split()


def entry_for(
    ui_id: str,
    control: Control,
    model: UIEntry,
    hops: Sequence[str] = (),
    note: str | None = None,
) -> UIEntry:
    """`model` gives the app, the version and where they come from; `note` is the app's."""
    saved = control.saved
    panels = [p for p in saved.get("parentPath", []) if p != control.label]
    details = [saved.get("title"), saved.get("nearbyText"), note]
    if control.options:
        details.append(f"offers: {_cut(', '.join(control.options))}")
    about = "; ".join(dict.fromkeys(d for d in details if d and d != control.label))
    return UIEntry(
        app=model.app,
        version=model.version,
        source_url=model.source_url,
        ui_id=ui_id,
        label=control.label,
        element_type=element_type(saved["role"]),
        area=re.sub(r"\s+", " ", panels[-1]).strip().lower() if panels else "app",
        description=about or None,
        menu_path=[*hops, control.label] if hops else None,
        destructive=bool(DANGER.search(control.label)),
        confidence=0.9,
        source="uigraph",
    )


def _cut(text: str) -> str:
    return text if len(text) <= MAX_OPTIONS else text[:MAX_OPTIONS].rsplit(",", 1)[0] + ", ..."


def _unit(vector: Sequence[float]) -> list[float]:
    size = math.sqrt(math.sumprod(vector, vector)) or 1.0
    return [v / size for v in vector]
