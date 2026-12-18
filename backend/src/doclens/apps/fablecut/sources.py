"""Read FableCut's own documentation from a local clone, as page units.

Sources and how they are cut:

| File | Unit | Audience | Link |
|---|---|---|---|
| README.md | each `##` section, plus the intro | `README_AUDIENCE` | GitHub heading anchor |
| CLAUDE.md (agent manual) | each `##` and `###` section | agent | fablecut.space/docs page |
| docs/docs/studio.md | each top-level section | user | fablecut.space/docs/studio |
| CHANGELOG.md | each released version | user | GitHub heading anchor |
| index.html `#helpOverlay` | each shortcut group | user | GitHub line range |

Links are pinned to the release tag of the version in package.json. A section
that cannot be placed on the published site falls back to its GitHub anchor.
Every unit gets a unique URL, which is its key in the page store.
"""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from lxml import html as lxml_html

from doclens.apps.fablecut.site import Site
from doclens.core.ingest.hashing import content_hash
from doclens.core.ingest.markdown import Section, headings, split_sections
from doclens.core.schemas import Audience
from doclens.core.storage.pages import Page

APP = "fablecut"
GITHUB = "https://github.com/ronak-create/FableCut"

README_AUDIENCE: dict[str, Audience | None] = {
    "": Audience.USER,  # the intro before the first heading
    "Why it's interesting": Audience.USER,
    "Features": Audience.USER,
    "Quick start": Audience.USER,
    "Notes": Audience.USER,
    "Driving it with an AI agent": Audience.AGENT,
    "Project layout": Audience.AGENT,
    "Architecture Overview": Audience.AGENT,
    "Authoring animated SVG overlays": Audience.AGENT,
    "Community": None,  # skipped: links and sponsors, nothing about using the editor
    "License": None,
}
"""README sections not listed here are read as user documentation."""

# HTML, badges, images and the language switcher in the README
_NOISE = re.compile(r"^\s*(<|\[!\[|!\[)|\]\(docs/i18n/")
_BOLD_LINE = re.compile(r"^\*\*([^*]+)\*\*\s*$")


class SourceError(ValueError):
    pass


@dataclass(frozen=True)
class Repo:
    root: Path
    version: str

    @property
    def tag(self) -> str:
        return f"v{self.version}"

    def blob(self, path: str, fragment: str = "") -> str:
        plain = "?plain=1" if fragment.startswith("L") and path.endswith(".md") else ""
        return f"{GITHUB}/blob/{self.tag}/{path}{plain}" + (f"#{fragment}" if fragment else "")

    def read(self, path: str) -> str:
        file = self.root / path
        if not file.is_file():
            raise SourceError(f"{file} not found; is FABLECUT_REPO the repo's root folder?")
        return file.read_text(encoding="utf-8").replace("\r\n", "\n")


def open_repo(root: Path) -> Repo:
    package = root / "package.json"
    if not package.is_file():
        raise SourceError(f"no package.json in {root}; is FABLECUT_REPO the repo's root folder?")
    data = json.loads(package.read_text(encoding="utf-8"))
    if data.get("name") != "fablecut" or not data.get("version"):
        raise SourceError(f"{package} is not FableCut's package.json")
    return Repo(root, data["version"])


def load_pages(root: Path, now: datetime | None = None) -> tuple[str, list[Page]]:
    """Every unit of every source, ready for `sync_pages`. Returns (version, pages)."""
    repo = open_repo(root)
    site = Site(root)
    fetched = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    units = [
        *readme_units(repo),
        *manual_units(repo, site),
        *studio_units(repo, site),
        *changelog_units(repo),
        *shortcut_units(repo),
    ]
    pages, seen = [], set()
    for unit in units:
        url = unit.url
        if url in seen:  # two sections would share a link: use the GitHub anchor
            url = unit.fallback_url
        if url in seen:
            raise SourceError(f"two sections share the link {url}")
        seen.add(url)
        pages.append(
            Page(
                app=APP,
                source_url=url,
                title=unit.title,
                markdown=unit.markdown,
                content_hash=content_hash(unit.markdown),
                version=repo.version,
                fetched_at=fetched,
                source_path=unit.path,
                audience=unit.audience.value,
            )
        )
    return repo.version, pages


@dataclass(frozen=True)
class Unit:
    path: str
    title: str
    markdown: str
    """Starts with the document title as `#`, then the section's headings."""
    audience: Audience
    url: str
    fallback_url: str


def readme_units(repo: Repo) -> list[Unit]:
    text = repo.read("README.md")
    units = []
    for section in split_sections(text, levels=(2,)):
        name = section.heading.title if section.heading else ""
        audience = README_AUDIENCE.get(name, Audience.USER)
        if audience is None:
            continue
        lines = [line for line in section.text.splitlines() if not _NOISE.search(line)]
        if name == "Features":  # bold lines there act as sub-headings
            lines = [_BOLD_LINE.sub(r"### \1", line) for line in lines]
        body = "\n".join(lines).strip()
        if section.heading is None:
            body = "## Overview\n\n" + body
        if not _has_text(body):
            continue
        anchor = section.heading.anchor if section.heading else ""
        url = repo.blob("README.md", anchor)
        units.append(
            Unit(
                "README.md",
                name or "Overview",
                f"# FableCut README\n\n{body}\n",
                audience,
                url,
                repo.blob("README.md", f"L{section.start}-L{section.end}"),
            )
        )
    return units


def manual_units(repo: Repo, site: Site) -> list[Unit]:
    text = repo.read("CLAUDE.md")
    units = []
    for section in split_sections(text, levels=(2, 3)):
        if section.heading is None:
            continue  # the title and a line about the manual
        h2 = section.path[0]
        sub = section.path[1] if len(section.path) > 1 else None
        parent = f"## {h2}\n\n" if sub else ""
        if not _has_text(_body(section)):
            continue
        fallback = repo.blob("CLAUDE.md", section.heading.anchor)
        units.append(
            Unit(
                "CLAUDE.md",
                section.path[-1],
                f"# FableCut manual\n\n{parent}{section.text.strip()}\n",
                Audience.AGENT,
                site.manual_url(h2, sub) or fallback,
                fallback,
            )
        )
    return units


def studio_units(repo: Repo, site: Site) -> list[Unit]:
    path = "docs/docs/studio.md"
    text = repo.read(path)
    top = min((heading.level for heading in headings(text)), default=2)  # the file uses ###
    units = []
    for section in split_sections(text, levels=(top,)):
        if not _has_text(_body(section)):
            continue
        title = section.heading.title if section.heading else "FableCut Studio"
        body = section.text.strip()
        if section.heading is None:
            body = re.sub(r"^#\s+.*\n?", "", body).strip()
            body = f"## {title}\n\n{body}"
        fallback = repo.blob(path, section.heading.anchor if section.heading else "")
        units.append(
            Unit(
                path,
                title,
                f"# FableCut Studio\n\n{body}\n",
                Audience.USER,
                site.file_url(path, section.heading.title if section.heading else None) or fallback,
                fallback,
            )
        )
    return units


def changelog_units(repo: Repo) -> list[Unit]:
    text = repo.read("CHANGELOG.md")
    units = []
    for section in split_sections(text, levels=(2,)):
        if section.heading is None or not _has_text(_body(section)):
            continue  # the preamble, and an empty Unreleased section
        title = section.heading.title.replace("[", "").replace("]", "")
        units.append(
            Unit(
                "CHANGELOG.md",
                title,
                f"# FableCut changelog\n\n## {title}\n{_body(section)}\n",
                Audience.USER,
                repo.blob("CHANGELOG.md", section.heading.anchor),
                repo.blob("CHANGELOG.md", f"L{section.start}-L{section.end}"),
            )
        )
    return units


def shortcut_units(repo: Repo) -> list[Unit]:
    """The Keyboard shortcuts dialog. FableCut's own tests keep it in step with the key handlers."""
    tree = lxml_html.fromstring(repo.read("index.html"))
    groups = tree.xpath('//*[@id="helpOverlay"]//section[contains(@class, "keys-sec")]')
    if not groups:
        raise SourceError("no keyboard shortcuts dialog (#helpOverlay) in index.html")
    units = []
    for group in groups:
        title = " ".join(group.findtext("h3", "").split())
        rows = []
        for row in group.xpath(".//tr"):
            cells = row.xpath("./td")
            if len(cells) != 2:
                continue
            keys, action = (_cell(cell) for cell in cells)
            rows.append(f"| {keys} | {action} |")
        if not title or not rows:
            continue
        last = group.xpath(".//tr")[-1]
        lines = f"L{group.sourceline}-L{last.sourceline + 1}"  # through </table>
        table = "\n".join(["| Keys | Action |", "| --- | --- |", *rows])
        url = repo.blob("index.html", lines)
        units.append(
            Unit(
                "index.html",
                title,
                f"# Keyboard shortcuts\n\n## {title}\n\n{table}\n",
                Audience.USER,
                url,
                url,
            )
        )
    return units


def _cell(cell) -> str:
    return " ".join(cell.text_content().split()).replace("|", "\\|")


def _body(section: Section) -> str:
    """The section without its heading line."""
    return section.text.split("\n", 1)[1] if "\n" in section.text else ""


def _has_text(markdown: str) -> bool:
    return any(line.strip() and not line.lstrip().startswith("#") for line in markdown.splitlines())
