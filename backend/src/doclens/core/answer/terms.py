"""UI terms in an answer, and whether the docs contain them.

An answer must write every UI name and shortcut in bold (or `<kbd>`). Those are
the claims a user acts on, so each must appear in the doc text the answer was
built from. Matching is forgiving about notation (⇧ and Shift, Cmd and Ctrl,
Del and Delete, arrows and their names) but not about the words themselves.
"""

import re

_BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_KBD = re.compile(r"<kbd>(.+?)</kbd>", re.IGNORECASE | re.DOTALL)
_PATH = re.compile("\\s*(?:\u2192|->|\u203a|>)\\s*")
_SYMBOLS = (
    ("⇧", "shift+"),
    ("⌘", "ctrl+"),
    ("⌃", "ctrl+"),
    ("⌥", "alt+"),
    ("←", " left "),
    ("→", " right "),
    ("↑", " up "),
    ("↓", " down "),
    ("…", "..."),
    ("\u2010", "-"),
    ("\u2011", "-"),  # non-breaking hyphen, as in "Right\u2011click"
    ("\u2013", "-"),
    ("\u2014", "-"),
    ("\u2019", "'"),
    ("\u2018", "'"),
    ("\u201c", '"'),
    ("\u201d", '"'),
    ("\uff0b", "+"),
)
_WORDS = (
    (
        re.compile(r"\bctrl\s*/\s*(?:cmd|ctrl)\b|\bcmd\s*/\s*ctrl\b|\bcommand\b|\bcmd\b|\bmeta\b"),
        "ctrl",
    ),
    (re.compile(r"\boption\b|\bopt\b"), "alt"),
    (re.compile(r"\bdel\b"), "delete"),
    (re.compile(r"\b(left|right|up|down)\s+arrow\b"), r"\1"),
    (re.compile(r"\bescape\b"), "esc"),
    (re.compile(r"\breturn\b"), "enter"),
)


def normalise(text: str) -> str:
    text = text.lower()
    for symbol, word in _SYMBOLS:
        text = text.replace(symbol, word)
    for pattern, word in _WORDS:
        text = pattern.sub(word, text)
    text = re.sub(r"[`*_]", "", text)
    text = re.sub(r"\s*\+\s*", "+", text)
    text = re.sub(r"\+{2,}", "+", text)
    text = re.sub(r"(?<=[a-z0-9])-(?=click)", "+", text)  # "Ctrl-click" is "Ctrl+click"
    text = re.sub(r"\s+", " ", text).strip()
    # "Ctrl+left / right" shares the modifier: it means Ctrl+left and Ctrl+right.
    return re.sub(r"\b((?:[a-z]+\+)+)([^\s/+]+) / ([^\s/+]+)", r"\1\2 / \1\3", text)


def ui_terms(answer: str) -> list[str]:
    """Bold and `<kbd>` runs, with menu paths split into their parts, in order."""
    found: list[str] = []
    for match in [*_BOLD.finditer(answer), *_KBD.finditer(answer)]:
        for part in _PATH.split(match.group(1)):
            part = part.strip(" .,:;\"'()")
            if part and part not in found:
                found.append(part)
    return found


def _alternatives(term: str) -> list[str]:
    """`Ctrl+Z / Ctrl+Y` or `V, B or R` stand for several terms; any one may match."""
    pieces = [p for p in re.split(r"\s+/\s+|\s+or\s+|,\s*", term) if p.strip()]
    return pieces if len(pieces) > 1 else [term]


def supported(term: str, docs_text: str) -> bool:
    """The term, or each alternative in it, appears in the (normalised) docs."""
    norm_docs = normalise(docs_text)
    return all(normalise(piece) in norm_docs for piece in _alternatives(term))


def unsupported_terms(answer: str, docs_text: str) -> list[str]:
    return [term for term in ui_terms(answer) if not supported(term, docs_text)]


def mentions(answer: str, fact: str) -> bool:
    """For evals: one of the `|`-separated forms of a fact appears in the answer.

    Short words such as `gap` match as whole words. Other forms of up to three
    characters (keys such as `S` or `+V`) must be a whole bold or `<kbd>` term,
    since such short text appears inside ordinary words.
    """
    terms = {normalise(t) for t in ui_terms(answer)}
    text = normalise(answer)
    for form in fact.split("|"):
        norm = normalise(form)
        if len(norm) in (2, 3) and norm.isalpha():
            if re.search(rf"(?<![a-z0-9]){re.escape(norm)}(?![a-z0-9])", text):
                return True
        elif len(norm) <= 3:
            if norm in terms or any(norm in _key_parts(t) for t in terms):
                return True
        elif norm in text:
            return True
    return False


def _key_parts(term: str) -> set[str]:
    """`s / shift+s` holds the keys `s` and `shift+s`."""
    return {p.strip() for p in re.split(r"\s+/\s+|\s+or\s+|,\s*|\s+", term) if p.strip()}
