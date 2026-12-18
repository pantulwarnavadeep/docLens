"""Read key combinations as docs and tooltips write them, so two spellings compare equal.

"⇧E", "Shift+E" and "shift + e" are one combination; "Ctrl/Cmd+K" and "Ctrl/⌘+K" are
read as Ctrl+K, the Windows and Linux spelling. Alternatives are separated by " / ",
" or ", or spaces between single keys ("J K L").
"""

import re

_MODIFIERS = {
    "shift": "shift",
    "⇧": "shift",
    "ctrl": "ctrl",
    "control": "ctrl",
    "cmd": "ctrl",
    "command": "ctrl",
    "⌘": "ctrl",
    "meta": "ctrl",
    "alt": "alt",
    "option": "alt",
    "opt": "alt",
    "⌥": "alt",
}
_GLYPHS = "⇧⌘⌥"
_NAMED = {
    "del": "delete",
    "delete": "delete",
    "backspace": "backspace",
    "⌫": "backspace",
    "esc": "escape",
    "escape": "escape",
    "enter": "enter",
    "return": "enter",
    "↵": "enter",
    "space": "space",
    "spacebar": "space",
    "tab": "tab",
    "home": "home",
    "end": "end",
    "pgup": "pageup",
    "pageup": "pageup",
    "pgdn": "pagedown",
    "pagedown": "pagedown",
    "←": "left",
    "left": "left",
    "→": "right",
    "right": "right",
    "↑": "up",
    "up": "up",
    "↓": "down",
    "down": "down",
}
_FUNCTION_KEY = re.compile(r"^f([1-9]|1[0-2])$")
_ALTERNATIVES = re.compile(r"\s+/\s+|\s+or\s+|\s*,\s+")
_ORDER = ("ctrl", "alt", "shift")


def combos(text: str) -> frozenset[str]:
    """Every combination the text names, normalised. Empty if it is not a key spec."""
    found: set[str] = set()
    for alternative in _ALTERNATIVES.split(text.strip()):
        if not alternative:
            continue
        # "J K L" lists three keys; "Ctrl + K" is one combination
        words = re.sub(r"\s*\+\s*", "+", alternative).split()
        # "J/L" and "[/]" list single keys; "Ctrl/Cmd+K" is one combination
        words = [
            piece for word in words for piece in (word.split("/") if _is_key_list(word) else [word])
        ]
        for word in words:
            combo = _combo(word)
            if combo is None:
                return frozenset()
            found.add(combo)
    return frozenset(found)


def _is_key_list(word: str) -> bool:
    pieces = word.split("/")
    return "+" not in word and len(pieces) > 1 and all(p and _key(p.lower()) for p in pieces)


def looks_like_keys(text: str) -> bool:
    return bool(combos(text))


def only_modifiers(text: str) -> bool:
    """ "Shift" or "Ctrl/Cmd" on its own: held while clicking or dragging."""
    words = re.split(r"[\s+/]+", text.strip().lower())
    return bool(words) and all(w in _MODIFIERS for w in words if w) and any(words)


def _combo(word: str) -> str | None:
    if word.startswith("+") and word != "+":
        return None  # "+V" is a button's name, not a key
    mods: set[str] = set()
    key = None
    # split on "+" but keep a literal "+" key ("Ctrl++")
    parts = re.findall(r"\+$|[^+]+", word)
    for i, raw in enumerate(parts):
        part = raw.lower()
        # glyph modifiers may be glued to the key: "⇧E", "Alt+⇧m"
        while len(part) > 1 and part[0] in _GLYPHS:
            mods.add(_MODIFIERS[part[0]])
            part = part[1:]
        alternatives = part.split("/")  # "Ctrl/Cmd", "Ctrl/⌘"
        if all(a in _MODIFIERS for a in alternatives):
            mods.update(_MODIFIERS[a] for a in alternatives[:1])
            continue
        if key is not None or i != len(parts) - 1:
            return None  # two keys, or a key before a modifier
        key = _key(part)
        if key is None:
            return None
    if key is None:
        return None
    return "+".join([m for m in _ORDER if m in mods] + [key])


def _key(part: str) -> str | None:
    if part in _NAMED:
        return _NAMED[part]
    if _FUNCTION_KEY.match(part):
        return part
    if len(part) == 1 and not part.isspace():
        return part
    return None
