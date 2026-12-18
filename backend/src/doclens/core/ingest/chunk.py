"""Split a page into heading-aligned chunks of 300-800 tokens.

Blocks (paragraphs, lists, tables, code) are packed in order. A chunk closes at
the first heading after it reaches the minimum, or when the next block would
exceed the maximum. Blocks larger than about `max - min` are split beforehand,
so a chunk below the minimum always has room for the next piece. Split tables
and code blocks repeat their header or fence in each chunk.
"""

import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import groupby, pairwise

from doclens.core.interfaces import TokenCounter
from doclens.core.schemas import Chunk

AreaClassifier = Callable[[tuple[str, ...], str], str | None]
"""Names the part of the product a chunk is about, from its breadcrumb and text."""

CHUNKER_VERSION = "1"
"""Bump when output changes, so pages are re-indexed."""
MIN_TOKENS = 300
MAX_TOKENS = 800
JOIN_SLACK = 10
"""Token counts are not exactly additive when pieces are joined."""

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
# A fence may be indented in a list or nested in a blockquote.
FENCE = re.compile(r"^(?P<indent>[\s>]*)(?P<marker>`{3,}|~{3,})(?P<info>.*)$")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")


@dataclass(frozen=True)
class Piece:
    """A block, or part of one that was too large."""

    block: int
    path: tuple[str, ...]
    text: str
    headings: str = ""
    opener: str = ""
    closer: str = ""


@dataclass
class _Block:
    path: tuple[str, ...]
    lines: list[str] = field(default_factory=list)
    headings: list[str] = field(default_factory=list)


def chunk_page(
    markdown: str,
    *,
    app: str,
    version: str,
    source_url: str,
    content_hash: str,
    count_tokens: TokenCounter,
    min_tokens: int = MIN_TOKENS,
    max_tokens: int = MAX_TOKENS,
    source_path: str | None = None,
    audience: str | None = None,
    classify: AreaClassifier | None = None,
) -> list[Chunk]:
    def render(pieces: list[Piece]) -> str:
        return f"{' > '.join(_breadcrumb(pieces))}\n{source_url}\n\n{_join(pieces)}"

    def size(pieces: list[Piece]) -> int:
        return count_tokens(render(pieces))

    piece_limit = max_tokens - min_tokens - JOIN_SLACK
    pieces = [
        piece
        for index, block in enumerate(_parse(markdown))
        for piece in _split(index, block, count_tokens, piece_limit)
    ]

    groups: list[list[Piece]] = []
    for piece in pieces:
        if not groups:
            groups.append([piece])
            continue
        current = groups[-1]
        ends_section = piece.headings and size(current) >= min_tokens
        if ends_section or size([*current, piece]) > max_tokens:
            groups.append([piece])
        else:
            current.append(piece)
    _rebalance_tail(groups, size, min_tokens, max_tokens)

    return [
        Chunk(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{app}|{source_url}|{index}")),
            app=app,
            version=version,
            source_url=source_url,
            breadcrumb=list(_breadcrumb(group)),
            text=render(group),
            content_hash=content_hash,
            source_path=source_path,
            audience=audience,
            ui_area=classify(_breadcrumb(group), _join(group)) if classify else None,
        )
        for index, group in enumerate(groups)
    ]


def _rebalance_tail(
    groups: list[list[Piece]],
    size: Callable[[list[Piece]], int],
    min_tokens: int,
    max_tokens: int,
) -> None:
    """Fold a short final chunk into its neighbour, or share pieces between the two."""
    if len(groups) < 2 or size(groups[-1]) >= min_tokens:
        return
    tail = groups.pop()
    merged = groups.pop() + tail
    if size(merged) <= max_tokens:
        groups.append(merged)
        return
    splits = [(merged[:i], merged[i:]) for i in range(1, len(merged))]
    valid = [split for split in splits if max(map(size, split)) <= max_tokens]
    groups.extend(max(valid, key=lambda split: min(map(size, split))))


def _breadcrumb(pieces: list[Piece]) -> tuple[str, ...]:
    """The deepest heading path shared by every piece."""
    shared = pieces[0].path
    for piece in pieces[1:]:
        length = 0
        for left, right in zip(shared, piece.path, strict=False):
            if left != right:
                break
            length += 1
        shared = shared[:length]
    return shared


def _join(pieces: list[Piece]) -> str:
    parts = []
    for _, group in groupby(pieces, key=lambda piece: piece.block):
        run = list(group)
        lines = [run[0].opener, *(piece.text for piece in run), run[0].closer]
        body = "\n".join(line for line in lines if line)
        parts.append(f"{run[0].headings}\n\n{body}" if run[0].headings else body)
    return "\n\n".join(parts)


def _parse(markdown: str) -> Iterator[_Block]:
    """Yield blocks with their heading path. `#` lines inside code are not headings."""
    stack: list[tuple[int, str]] = []
    headings: list[str] = []
    block = _Block(())
    fence: str | None = None
    fence_ended = False

    for line in [*markdown.splitlines(), ""]:
        marker = FENCE.match(line)
        if fence is not None:
            block.lines.append(line)
            if marker and not marker["info"].strip() and marker["marker"].startswith(fence):
                fence, fence_ended = None, True
            continue
        heading = HEADING.match(line)
        # Backticks in the info string mean inline code, not a fence.
        opens = bool(marker) and not (marker["marker"][0] == "`" and "`" in marker["info"])
        # Code is always its own block, even with no blank line around it, so that
        # splitting it can repeat the fence.
        if block.lines and (heading or opens or fence_ended or not line.strip()):
            yield block
            block = _Block(())
            headings = []
        fence_ended = False
        if heading:
            level = len(heading[1])
            stack = [entry for entry in stack if entry[0] < level]
            stack.append((level, heading[2]))
            headings.append(line.strip())
        elif line.strip():
            if not block.lines:
                block = _Block(tuple(title for _, title in stack), headings=headings)
            block.lines.append(line)
            if opens:
                fence = marker["marker"]
    if block.lines:  # unclosed code fence
        yield block


def _split(index: int, block: _Block, count_tokens: TokenCounter, limit: int) -> list[Piece]:
    headings = "\n\n".join(block.headings)
    whole = "\n".join(block.lines)
    if count_tokens(f"{headings}\n\n{whole}") <= limit:
        return [Piece(index, block.path, whole, headings=headings)]

    lines, opener, closer = block.lines, "", ""
    if (fence := FENCE.match(lines[0])) and len(lines) > 2:
        opener, closer = lines[0], fence["indent"] + fence["marker"]
        lines = lines[1:-1] if FENCE.match(lines[-1]) else lines[1:]
    elif len(lines) > 2 and "|" in lines[0] and TABLE_RULE.match(lines[1]):
        opener, lines = "\n".join(lines[:2]), lines[2:]

    overhead = count_tokens(f"{headings}\n\n{opener}\n{closer}")
    if overhead > limit // 2:  # too large to repeat in every part
        lines, opener, closer = block.lines, "", ""
        overhead = min(count_tokens(headings), limit // 2)
    room = limit - overhead

    texts: list[str] = []
    for line in lines:
        for part in _split_line(line, count_tokens, room):
            if texts and count_tokens(f"{texts[-1]}\n{part}") <= room:
                texts[-1] += f"\n{part}"
            else:
                texts.append(part)
    return [
        Piece(index, block.path, text, headings if i == 0 else "", opener, closer)
        for i, text in enumerate(texts)
    ]


def _split_line(line: str, count_tokens: TokenCounter, limit: int) -> list[str]:
    """Split an over-long line at sentences, then words, then characters."""
    if count_tokens(line) <= limit or len(line) < 2:
        return [line]
    for pattern in (r"(?<=[.!?])\s+", r"\s+"):
        cuts = [0, *(match.end() for match in re.finditer(pattern, line)), len(line)]
        parts = [line[a:b] for a, b in pairwise(cuts) if a != b]
        if len(parts) > 1:
            break
    else:
        middle = len(line) // 2
        parts = [line[:middle], line[middle:]]

    result: list[str] = []
    for part in parts:
        for small in _split_line(part, count_tokens, limit):
            if result and count_tokens(result[-1] + small) <= limit:
                result[-1] += small
            else:
                result.append(small)
    return result
