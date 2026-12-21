"""Pick the registry controls that a guide step for one question may point at.

An app has hundreds of controls: too many to list in every prompt. The model is
shown, and its JSON schema allows, only the best few dozen for the question.
Scoring is plain word overlap, so it is cheap and predictable:

- words of the question found in a control's label count most, then words found
  in its description or menu path;
- a label with no words in it ("S", "+V", "?") is scored by the start of its
  description instead;
- a control whose label or shortcut appears in the retrieved excerpts gets a
  bonus, so the controls the docs talk about are kept even when the question
  uses other words;
- with `near` (how close each control's meaning is to the question's), the two rankings
  are merged by reciprocal rank, so a control can also be found by other words;
- when a button that opens a small dialog ranks high, the dialog's controls come
  with it, since the next steps happen there.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence

from doclens.core.answer.terms import normalise
from doclens.core.schemas import UIEntry

LIMIT = 40
SMALL_DIALOG = 8
"""A dialog with at most this many controls is offered whole. Larger ones must score."""
RRF_K = 60
"""The usual constant of reciprocal rank fusion."""
OPENERS = 3
"""How many of the best-ranked openers bring their dialog along."""

_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "get",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "so",
        "that",
        "the",
        "then",
        "this",
        "to",
        "up",
        "use",
        "using",
        "want",
        "what",
        "when",
        "where",
        "which",
        "with",
        "without",
        "you",
        "your",
    ]
)
_WORD = re.compile(r"[a-z0-9]+")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_SKIP_PATH = frozenset({"keyboard shortcuts", "inspector"})


def fill(text: str, defaults: Mapping[str, str]) -> str:
    """Replace `{name}` placeholders with the adapter's defaults; unknown names stay."""
    return _PLACEHOLDER.sub(lambda m: defaults.get(m.group(1), m.group(0)), text)


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def words(text: str) -> set[str]:
    """Content words of `text`, lower-case and crudely stemmed; single letters dropped."""
    return {
        _stem(word)
        for word in _WORD.findall(normalise(text))
        if len(word) > 1 and word not in _STOP
    }


def phrase(label: str) -> str:
    """The label's words and digits, without icons or punctuation."""
    return " ".join(_WORD.findall(normalise(label)))


def score(entry: UIEntry, question: set[str], excerpts: str, raw_excerpts: str = "") -> float:
    """`excerpts` is the excerpt text reduced to words; `raw_excerpts` keeps key symbols."""
    label = words(entry.label) or words(re.split(r"[(;:\u2014]", entry.description or "")[0])
    path = [p for p in entry.menu_path or [] if p.lower() not in _SKIP_PATH]
    other = words(" ".join([entry.description or "", *path])) - label
    total = 3.0 * len(label & question) + 1.0 * len(other & question)
    name = phrase(entry.label)
    if len(name) >= 3 and re.search(rf"\b{re.escape(name)}\b", excerpts):
        total += 2.0
    if entry.shortcut and len(entry.shortcut) >= 3 and normalise(entry.shortcut) in raw_excerpts:
        total += 1.0
    if total and entry.expected_selector:
        total += 0.5  # a control the cursor can point at beats a text-only one
    return total


def candidates(
    entries: Sequence[UIEntry],
    question: str,
    excerpt_texts: Iterable[str],
    defaults: Mapping[str, str] | None = None,
    limit: int = LIMIT,
    opener: Callable[[UIEntry], str | None] | None = None,
    near: Mapping[str, float] | None = None,
) -> list[UIEntry]:
    """The best-scoring controls for the question, best first; ties keep registry order.

    `opener` gives the id of the control that opens the dialog an entry is in.
    """
    defaults = defaults or {}
    asked = words(question)
    raw = normalise("\n".join(excerpt_texts))
    excerpts = " ".join(_WORD.findall(raw))
    scored = []
    for position, entry in enumerate(entries):
        filled = entry.model_copy(update={"label": fill(entry.label, defaults)})
        value = score(filled, asked, excerpts, raw)
        if value > 0:
            scored.append((-value, position, entry))
    scored.sort(key=lambda item: (item[0], item[1]))
    best = [entry for _, _, entry in scored]
    if near:
        best = _merged(best, entries, near)
    best = best[:limit]
    return _with_dialogs(best, entries, opener)[:limit] if opener else best


def _merged(
    by_words: Sequence[UIEntry], entries: Sequence[UIEntry], near: Mapping[str, float]
) -> list[UIEntry]:
    by_meaning = sorted(entries, key=lambda e: -near.get(e.ui_id, -1.0))[: 2 * LIMIT]
    total: dict[str, float] = {}
    for ranking in (by_words, by_meaning):
        for rank, entry in enumerate(ranking, 1):
            total[entry.ui_id] = total.get(entry.ui_id, 0.0) + 1 / (RRF_K + rank)
    by_id = {e.ui_id: e for e in entries}
    return [by_id[i] for i in sorted(total, key=lambda i: -total[i])]


def _with_dialogs(
    best: Sequence[UIEntry],
    entries: Sequence[UIEntry],
    opener: Callable[[UIEntry], str | None],
) -> list[UIEntry]:
    inside: dict[str, list[UIEntry]] = {}
    for entry in entries:
        opened_by = opener(entry)
        if opened_by and entry.expected_selector:
            inside.setdefault(opened_by, []).append(entry)
    small = {i: es for i, es in inside.items() if len(es) <= SMALL_DIALOG}
    leading = [e.ui_id for e in best if e.ui_id in small][:OPENERS]
    chosen: dict[str, UIEntry] = {}
    for entry in best:
        chosen.setdefault(entry.ui_id, entry)
        for child in small[entry.ui_id] if entry.ui_id in leading else ():
            chosen.setdefault(child.ui_id, child)
    return list(chosen.values())
