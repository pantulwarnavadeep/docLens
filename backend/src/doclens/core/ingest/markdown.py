"""Split Markdown files into heading sections, with GitHub's heading anchors.

Headings inside code fences are ignored. Line numbers are 1-based and
inclusive, so a section can be cited as `#L{start}-L{end}`.
"""

import re
from dataclasses import dataclass

from doclens.core.ingest.chunk import FENCE, HEADING


@dataclass(frozen=True)
class Heading:
    level: int
    title: str
    line: int
    anchor: str
    """The id GitHub gives the heading, unique within the file."""


@dataclass(frozen=True)
class Section:
    heading: Heading | None
    """None for the text before the first split heading."""
    path: tuple[str, ...]
    """Titles of the enclosing split headings, ending with this one."""
    start: int
    end: int
    text: str
    """The section's lines, heading included."""


def headings(markdown: str) -> list[Heading]:
    found: list[Heading] = []
    seen: dict[str, int] = {}
    fence: str | None = None
    for number, line in enumerate(markdown.splitlines(), 1):
        marker = FENCE.match(line)
        if fence is not None:
            if marker and not marker["info"].strip() and marker["marker"].startswith(fence):
                fence = None
            continue
        if marker and not (marker["marker"][0] == "`" and "`" in marker["info"]):
            fence = marker["marker"]
            continue
        match = HEADING.match(line)
        if match:
            base = github_anchor(match[2])
            count = seen.get(base, 0)
            seen[base] = count + 1
            anchor = base if count == 0 else f"{base}-{count}"
            found.append(Heading(len(match[1]), match[2], number, anchor))
    return found


def split_sections(markdown: str, levels: tuple[int, ...] = (2,)) -> list[Section]:
    """Cut before each heading whose level is in `levels`."""
    lines = markdown.splitlines()
    cuts = [h for h in headings(markdown) if h.level in levels]
    sections: list[Section] = []
    stack: list[Heading] = []
    first = cuts[0].line if cuts else len(lines) + 1
    if first > 1 and "\n".join(lines[: first - 1]).strip():
        sections.append(Section(None, (), 1, first - 1, "\n".join(lines[: first - 1])))
    for index, heading in enumerate(cuts):
        end = cuts[index + 1].line - 1 if index + 1 < len(cuts) else len(lines)
        stack = [h for h in stack if h.level < heading.level] + [heading]
        sections.append(
            Section(
                heading,
                tuple(h.title for h in stack),
                heading.line,
                end,
                "\n".join(lines[heading.line - 1 : end]),
            )
        )
    return sections


def github_anchor(title: str) -> str:
    """GitHub's id for a heading: inline markup and punctuation dropped, spaces to hyphens."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", title)  # links and images keep their text
    text = re.sub(r"<[^>]+>", "", text).lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")
