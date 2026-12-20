"""What a guide step really points at.

The model names one control per step. This module turns that into something the
cursor can be drawn on, from the registry and a little help from the app's adapter:

- a keyboard shortcut whose button is in the registry becomes that button, with
  the keys shown beside it;
- a step with no control, but which names exactly one, gets it;
- a control that is only reachable after something else (open a dialog, select a
  clip) carries that route, so the cursor can show the way there;
- ids from the controls list never reach the reader: they become labels.

Nothing here guesses: when more than one control fits, the step is left alone.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from doclens.core.answer.terms import normalise, ui_terms
from doclens.core.guide.candidates import fill, phrase, words
from doclens.core.schemas import ElementType, UIEntry


@dataclass(frozen=True)
class Reach:
    """One thing to do before a control is on screen."""

    label: str
    """What the person acts on, such as "Export" or "a clip"."""
    selector: str | None = None
    """None: nothing to point at; `missing` says what is needed."""
    action: str = "click"
    """click or right-click."""
    done: str | None = None
    """CSS that matches once this has been done."""
    missing: str | None = None
    """Shown when there is nothing to point at, such as no clip in the project."""
    ui_id: str | None = None
    """The registry control behind it, if any."""


@dataclass(frozen=True)
class AppHints:
    """What an adapter knows about getting around its app."""

    reach: Mapping[str, Sequence[Reach]] = field(default_factory=dict)
    """First part of a control's menu path -> the way there, in order."""
    things: Mapping[str, str] = field(default_factory=dict)
    """Plain words for things on screen, such as "clip" -> the ui_id that shows one."""

    def opener(self, entry: UIEntry) -> str | None:
        """The control that opens the dialog, panel or menu holding `entry`."""
        route = self.route(entry)
        return route[-1].ui_id if route else None

    def route(self, entry: UIEntry) -> Sequence[Reach]:
        # A shortcut's menu path is where the help lists it, not where it is used.
        if entry.element_type == ElementType.SHORTCUT:
            return ()
        head = entry.menu_path[0] if entry.menu_path else entry.ui_id
        return self.reach.get(head, ())


_ACTION = re.compile(
    r"^\W*(?:\(?optional(?:ly)?\)?\W*)?(?:then |next |now |and |or |first,? )?"
    r"(?:click|double-click|right-click|press|tap|open|choose|select|pick|use|switch|check|tick"
    r"|enable|disable|turn|enter|type|go|drag|set|toggle|adjust|change|move|place|position|find"
    r"|in the)\b",
    re.IGNORECASE,
)


def _keys(shortcut: str) -> set[str]:
    """`I / O` is i and o; `V B R` is v, b and r; `⇧+Del` is shift+delete."""
    parts = re.split(r"\s+/\s+", normalise(shortcut))
    if len(parts) == 1:
        parts = parts[0].split()
    return {p for p in parts if p}


class Targets:
    def __init__(
        self,
        entries: Sequence[UIEntry],
        defaults: Mapping[str, str] | None = None,
        hints: AppHints | None = None,
    ) -> None:
        self.entries = list(entries)
        self.defaults = dict(defaults or {})
        self.hints = hints or AppHints()
        self.by_id = {e.ui_id: e for e in self.entries}
        self._buttons = self._pair_shortcuts()
        hidden = [e.ui_id for e in self.entries if re.search(r":|[a-z][A-Z]", e.ui_id)]
        hidden.sort(key=len, reverse=True)
        ids = "|".join(re.escape(i) for i in hidden)
        self._ids = re.compile(rf"(?<![\w:])({ids})(?![\w:]|-\w)") if ids else None
        self._aside = re.compile(rf"\s*\([*`]*(?:{ids})[*`]*\)") if ids else None

    def label(self, entry: UIEntry) -> str:
        return fill(entry.label, self.defaults)

    # --- ids never reach the reader

    def without_ids(self, text: str) -> str:
        if self._ids is None or self._aside is None:
            return text
        text = self._aside.sub("", text)

        def name(match: re.Match[str]) -> str:
            entry = self.by_id[match.group(1)]
            if entry.element_type == ElementType.SHORTCUT and entry.shortcut:
                return entry.shortcut
            return self.label(entry)

        return self._ids.sub(name, text)

    # --- what the cursor can be drawn on

    def resolve(self, entry: UIEntry | None, instruction: str) -> UIEntry | None:
        """The control to show for a step, given the one the model chose (or none)."""
        if entry is None:
            return self._named(instruction)
        if entry.element_type == ElementType.SHORTCUT:
            return self._button_for(entry, instruction) or entry
        return entry

    def route(self, entry: UIEntry) -> list[Reach]:
        return [
            Reach(**{**r.__dict__, "selector": fill(r.selector, self.defaults)})
            if r.selector
            else r
            for r in self.hints.route(entry)
        ]

    def _pair_shortcuts(self) -> dict[str, list[UIEntry]]:
        """Shortcut entry id -> the buttons that do the same.

        The same key can mean different things in different places, so a button goes to
        the shortcut whose description shares the most words with it, and to none if
        nothing is shared.
        """

        def about(entry: UIEntry) -> set[str]:
            return words(f"{entry.label} {entry.description or ''}")

        shortcuts = [
            (e, _keys(e.shortcut), about(e))
            for e in self.entries
            if e.element_type == ElementType.SHORTCUT and e.shortcut
        ]
        paired: dict[str, list[UIEntry]] = {}
        for button in self.entries:
            if not button.shortcut or not button.expected_selector:
                continue
            key, said = normalise(button.shortcut), about(button)
            best, most = None, 0
            for entry, keys, text in shortcuts:
                shared = len(said & text)
                if key in keys and shared > most:
                    best, most = entry, shared
            if best is not None:
                paired.setdefault(best.ui_id, []).append(button)
        return paired

    def _button_for(self, entry: UIEntry, instruction: str) -> UIEntry | None:
        buttons, keys = self._buttons.get(entry.ui_id, []), _keys(entry.shortcut or "")
        if len(buttons) == 1 and len(keys) == 1:
            return buttons[0]
        # Only terms that are nothing but keys count: "Jump to start / end" is not End.
        terms = [_keys(term) for term in ui_terms(instruction)]
        said = {key for term in terms if term <= keys for key in term}
        named = [b for b in buttons if normalise(b.shortcut or "") in said]
        return named[0] if len(named) == 1 else None

    def _named(self, instruction: str) -> UIEntry | None:
        if not _ACTION.match(instruction):
            return None
        terms = ui_terms(instruction)
        for term in terms:
            fits = [
                e
                for e in self.entries
                if e.expected_selector
                and e.element_type != ElementType.DIALOG
                and is_name(term, self.label(e))
            ]
            if len(fits) == 1:
                return fits[0]
        if terms:
            return None  # it names something, but not one control we know
        spoken = re.findall(r"[a-z]+", instruction.lower())
        if "bin" in spoken:
            return None  # a clip in the bin is not the one on the timeline
        for word in spoken:
            if word in self.hints.things:
                return self.by_id.get(self.hints.things[word])
        return None


def is_name(term: str, label: str) -> bool:
    """Is `term` the control's own label, apart from icons and case? Never by one letter."""
    want = normalise(label)
    if len(want) >= 2 and normalise(term) == want:
        return True
    spoken = phrase(label)
    return len(spoken) >= 3 and phrase(term) == spoken
