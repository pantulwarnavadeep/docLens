"""Turn a downloaded page into clean Markdown."""

import re
from dataclasses import dataclass

import lxml.html
import trafilatura

FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
# Notice some docs hosts add to the top of every Markdown page.
INDEX_NOTICE = re.compile(r"\A\s*> ## Documentation Index\n(?:>.*\n)*")
TITLE = re.compile(r"\A\s*# +(.+?)\s*#*\s*$", re.MULTILINE)


class ExtractError(Exception):
    """The page has no usable content."""


@dataclass(frozen=True)
class Document:
    title: str
    markdown: str
    """Starts with the title as a level-1 heading."""


def from_markdown(text: str) -> Document:
    text = text.replace("\r\n", "\n").removeprefix("﻿")
    text = INDEX_NOTICE.sub("", FRONT_MATTER.sub("", text)).strip()
    title = TITLE.match(text)
    if title is None:
        raise ExtractError("Markdown page has no title")
    if not text[title.end() :].strip():
        raise ExtractError("page is empty")
    return Document(title=title.group(1), markdown=text + "\n")


def from_html(html: str, url: str) -> Document:
    if not html.strip():
        raise ExtractError("page is empty")
    tree = lxml.html.fromstring(html.encode(), parser=lxml.html.HTMLParser(encoding="utf-8"))
    title = " ".join("".join(tree.xpath("(//h1)[1]//text()")).split())
    title = title or " ".join((tree.findtext(".//title") or "").split())
    if not title:
        raise ExtractError("HTML page has no title")
    _unwrap_tables(tree)
    body = trafilatura.extract(
        tree,
        url=url,
        output_format="markdown",
        include_formatting=True,
        include_links=True,
        include_tables=True,
        include_comments=False,
    )
    body = TITLE.sub("", body or "", count=1).strip()
    if not body:
        raise ExtractError("no main content found")
    return Document(title=title, markdown=f"# {title}\n\n{body}\n")


def _unwrap_tables(tree: lxml.html.HtmlElement) -> None:
    """Lift tables out of divs that contain nothing else.

    Trafilatura silently drops tables nested in scroll-area wrappers, which is
    where docs sites put their keyboard-shortcut tables.
    """
    for table in tree.xpath("//table[not(ancestor::table)]"):
        outer = table
        while (parent := outer.getparent()) is not None and parent.tag == "div":
            stray_text = (parent.text or "") + (outer.tail or "")
            if len(parent) != 1 or stray_text.strip():
                break
            outer = parent
        if outer is not table:
            table.tail = outer.tail
            outer.getparent().replace(outer, table)
