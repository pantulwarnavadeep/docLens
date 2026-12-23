"""What the docs say about each control: the sentences that name it in bold.

The docs name a control in bold ("right-click → **Find silences** listens to a take and
marks every pause"), so a sentence with a control's name in bold is about that control,
while one that only has the word ("speed", "rotation") often is not. These sentences say
what a control is for, which its label and its place in the app do not; the control index
compares them with the question's meaning (decision 179).
"""

import re
from collections.abc import Iterable

from doclens.core.guide.candidates import phrase

SENTENCES = 3
"""At most this many sentences per name."""
MAX_CHARS = 300
"""A sentence is cut to about this length."""

_CODE = re.compile(r"```.*?```", re.S)
_PARAGRAPH = re.compile(r"\n\s*\n")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def bold_mentions(pages: Iterable[str]) -> dict[str, list[str]]:
    """For each name the pages put in bold (as `phrase` gives it), the sentences that do,
    in plain text, in the order of the pages; each sentence once per name."""
    said: dict[str, list[str]] = {}
    for markdown in pages:
        for paragraph in _PARAGRAPH.split(_CODE.sub(" ", markdown)):
            paragraph = re.sub(r"\s*\n\s*", " ", paragraph)
            for sentence in _SENTENCE.split(paragraph):
                names = {phrase(b) for b in _BOLD.findall(sentence)} - {""}
                if not names:
                    continue
                text = plain(sentence)
                for name in names:
                    kept = said.setdefault(name, [])
                    if text not in kept:
                        kept.append(text)
    return said


def plain(sentence: str) -> str:
    """The sentence without markdown marks, cut to about MAX_CHARS at a word."""
    text = _LINK.sub(r"\1", sentence)
    text = re.sub(r"^[#>\-*\s]+", "", text)
    text = re.sub(r"\s+", " ", text.replace("**", "").replace("`", "")).strip()
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS].rsplit(" ", 1)[0] + " …"
