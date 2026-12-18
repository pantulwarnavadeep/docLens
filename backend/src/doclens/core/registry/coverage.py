"""How much of the documentation the registry can point at.

A documented task is one list item in user documentation. Its steps are the UI
names it marks: `**bold**` names and `<kbd>` keys. A task is covered when every
step resolves to a registry entry. Items that mark nothing are not counted.

Mouse gestures ("Ctrl/Cmd+click", a lone "Shift") act on clips and the canvas,
not on a named control, so they are counted apart and are not steps here.

Not every bold phrase is a control. A bold lead-in such as "**Track lock** — ..."
names the feature, so it is not a step, and bold runs of more than five words are
emphasis. Everything else that fails to resolve is listed, so a person can tell a
missing entry from a phrase the rules misread.
"""

import html
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from doclens.core.registry.keys import combos, looks_like_keys, only_modifiers
from doclens.core.schemas import UIEntry

_FENCE = re.compile(r"^\s*(```|~~~)")
_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$")
_KBD_RUN = re.compile(r"(?:<kbd>[^<]+</kbd>[\s+/]*)+")
_BOLD = re.compile(r"\*\*([^*]+)\*\*")
_LEAD = re.compile(r"^\s*\*\*[^*]+\*\*\s*(?:—|\u2013|-|:)")
_WORD = re.compile(r"[\w+]+")
_GESTURE = re.compile(r"\b(click|double-click|dbl-click|drag|scroll|wheel|tap|pinch)\b", re.I)
MAX_NAME_WORDS = 5


@dataclass(frozen=True)
class Ref:
    text: str
    keys: bool
    """Written as keys (in <kbd> or as a key spec in bold)."""
    gesture: bool = False
    """A mouse or touch gesture, possibly with modifier keys."""


@dataclass(frozen=True)
class Task:
    url: str
    text: str
    refs: tuple[Ref, ...]


@dataclass
class Coverage:
    tasks: int = 0
    covered: int = 0
    refs: int = 0
    resolved_refs: int = 0
    gestures: int = 0
    unresolved: list[tuple[Task, Ref]] = field(default_factory=list)
    docs_refs: dict[str, str] = field(default_factory=dict)
    """ui_id -> the first docs URL whose task names it."""

    @property
    def ratio(self) -> float:
        return self.covered / self.tasks if self.tasks else 0.0


def doc_tasks(markdown: str, url: str) -> list[Task]:
    """List items of one docs page, each with continuation lines joined on."""
    items: list[list[str]] = []
    indent = -1
    in_fence = False
    for line in markdown.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
            indent = -1
            continue
        if in_fence:
            continue
        match = _ITEM.match(line)
        if match:
            items.append([match.group(2)])
            indent = len(match.group(1))
        elif items and indent >= 0 and line.strip() and _indent(line) > indent:
            items[-1].append(line.strip())
        else:
            indent = -1
    tasks = []
    for lines in items:
        text = " ".join(lines)
        refs = tuple(_refs(text))
        tasks.append(Task(url, text, refs))
    return tasks


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _refs(text: str) -> Iterable[Ref]:
    seen: set[Ref] = set()
    for match in _KBD_RUN.finditer(text):
        name = _plain(match.group(0)).strip(" +/")
        ref = Ref(name, keys=True, gesture=_is_gesture(name))
        if ref.text and ref not in seen:
            seen.add(ref)
            yield ref
    lead = _LEAD.match(text)
    for match in _BOLD.finditer(text):
        name = _plain(match.group(1)).strip(" :.,")
        if not name:
            continue
        if _is_gesture(name):
            ref = Ref(name, keys=True, gesture=True)
        elif looks_like_keys(name):
            ref = Ref(name, keys=True)
        elif (lead and match.start() == text.index("**")) or len(name.split()) > MAX_NAME_WORDS:
            continue
        else:
            ref = Ref(name, keys=False)
        if ref not in seen:
            seen.add(ref)
            yield ref


def _is_gesture(name: str) -> bool:
    return (bool(_GESTURE.search(name)) and not looks_like_keys(name)) or only_modifiers(name)


def _plain(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    return " ".join(html.unescape(text).split())


def normalise(name: str) -> str:
    """Lower case, words only: "⬇ Export…" and "export" compare equal."""
    return " ".join(_WORD.findall(html.unescape(name).lower().replace("_", " ")))


class Resolver:
    """Finds the registry entries a docs reference names."""

    def __init__(self, entries: Sequence[UIEntry]):
        self._names: list[tuple[tuple[str, ...], UIEntry]] = []
        self._keys: list[tuple[frozenset[str], UIEntry]] = []
        for entry in entries:
            for name in _aliases(entry):
                words = tuple(normalise(name).split())
                if words:
                    self._names.append((words, entry))
            if entry.shortcut:
                self._keys.append((combos(entry.shortcut), entry))

    def resolve(self, ref: Ref) -> list[UIEntry]:
        if not ref.keys:
            found = self._by_name(ref.text)
            if found or not looks_like_keys(ref.text):
                return found
        wanted = combos(ref.text)
        return _unique(entry for keys, entry in self._keys if keys & wanted)

    def _by_name(self, text: str) -> list[UIEntry]:
        words = tuple(normalise(text).split())
        if not words:
            return []
        exact = [entry for name, entry in self._names if name == words]
        if exact:
            return _unique(exact)
        # "Lock" names "Lock clip"; a much longer name is a different control
        wanted = set(words)
        return _unique(
            entry
            for name, entry in self._names
            if wanted <= set(name) and len(name) <= len(words) + 2
        )


def _aliases(entry: UIEntry) -> list[str]:
    names = [entry.label]
    if entry.description:
        # a tooltip's first phrase often names an icon button: "Delete selected (Del)"
        names.append(re.split(r" — |: |\. | \(", entry.description)[0])
    return names


def _unique(entries: Iterable[UIEntry]) -> list[UIEntry]:
    out, seen = [], set()
    for entry in entries:
        if entry.ui_id not in seen:
            seen.add(entry.ui_id)
            out.append(entry)
    return out


def coverage(entries: Sequence[UIEntry], docs: Iterable[tuple[str, str]]) -> Coverage:
    """Coverage of `docs`, given as (url, markdown) pairs of user documentation."""
    resolver = Resolver(entries)
    report = Coverage()
    for url, markdown in docs:
        for task in doc_tasks(markdown, url):
            if not task.refs:
                continue
            steps = [ref for ref in task.refs if not ref.gesture]
            report.gestures += len(task.refs) - len(steps)
            if not steps:
                continue
            report.tasks += 1
            covered = True
            for ref in steps:
                report.refs += 1
                found = resolver.resolve(ref)
                if found:
                    report.resolved_refs += 1
                    for entry in found:
                        report.docs_refs.setdefault(entry.ui_id, url)
                else:
                    covered = False
                    report.unresolved.append((task, ref))
            report.covered += covered
    return report
