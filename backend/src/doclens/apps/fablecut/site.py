"""Where a manual section is published on fablecut.space/docs.

`docs/docs/build.js` builds the site from CLAUDE.md. Its PAGES table says which
`##` section (the text before its first `###`), which `### ` part, or which
whole section (`"*"`) goes on each page; names match the start of a heading.
Heading ids use its `slugify`. Every link made here is checked against the
generated HTML in the repo, and a section that cannot be placed returns None.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

SITE_DOCS = "https://fablecut.space/docs/"


@dataclass(frozen=True)
class SitePage:
    slug: str
    parts: tuple[tuple[str, str | None], ...]
    """(section name, None | "*" | sub-section name)."""
    file: str | None


def read_pages(build_js: str) -> list[SitePage]:
    block = re.search(r"^const PAGES = \[(.*?)^\];", build_js, re.S | re.M)
    if block is None:
        raise ValueError("no PAGES table in build.js")
    pages = []
    for entry in re.split(r"\n\s*\{\s*\n", block.group(1))[1:]:
        slug = re.search(r'\bslug:\s*"([^"]*)"', entry)
        if slug is None:
            continue
        parts = re.search(r"\bparts:\s*(\[\[.*?\]\])\s*[,}]", entry)
        file = re.search(r'\bfile:\s*"([^"]*)"', entry)
        decoded = json.loads(parts.group(1)) if parts else []
        pages.append(
            SitePage(
                slug=slug.group(1),
                parts=tuple((part[0], part[1] if len(part) > 1 else None) for part in decoded),
                file=file.group(1) if file else None,
            )
        )
    return pages


def slugify(title: str) -> str:
    """build.js `slugify`, applied after `heading()` drops a trailing "(note)"."""
    title = re.sub(r"\s*\(([^)]*)\)\s*$", "", title)
    plain = re.sub(r"`([^`]*)`", r"\1", title)
    plain = re.sub(r"\*\*([^*]+)\*\*", r"\1", plain)
    plain = re.sub(r"\*([^*]+)\*", r"\1", plain)
    slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"&[a-z]+;", "", plain.lower())).strip("-")
    return slug or "section"


class Site:
    def __init__(self, repo: Path) -> None:
        self._docs = repo / "docs" / "docs"
        self.pages = read_pages((self._docs / "build.js").read_text(encoding="utf-8"))
        self._ids: dict[str, set[str]] = {}

    def manual_url(self, section: str, sub: str | None) -> str | None:
        """Link for CLAUDE.md `## section` (sub=None: its text before the first `###`)."""
        for page in self.pages:
            for name, which in page.parts:
                if not section.startswith(name):
                    continue
                if sub is None and which in (None, "*"):
                    return self._link(page.slug, None if which is None else slugify(section))
                if sub is not None and which not in (None, "*") and sub.startswith(which):
                    return self._link(page.slug, None)
        for page in self.pages:
            for name, which in page.parts:
                if sub is not None and section.startswith(name) and which == "*":
                    return self._link(page.slug, slugify(sub))
        return None

    def file_url(self, path: str, heading: str | None) -> str | None:
        """Link for a section of a file published whole, such as docs/docs/studio.md."""
        for page in self.pages:
            if page.file == path:
                return self._link(page.slug, slugify(heading) if heading else None)
        return None

    def _link(self, slug: str, anchor: str | None) -> str | None:
        html = self._docs / slug / "index.html" if slug else self._docs / "index.html"
        if not html.is_file():
            return None
        url = SITE_DOCS + (f"{slug}/" if slug else "")
        if anchor is None:
            return url
        if slug not in self._ids:
            self._ids[slug] = set(re.findall(r'\bid="([^"]+)"', html.read_text(encoding="utf-8")))
        # An id that is not on the page would scroll nowhere: link the page instead.
        return f"{url}#{anchor}" if anchor in self._ids[slug] else url
