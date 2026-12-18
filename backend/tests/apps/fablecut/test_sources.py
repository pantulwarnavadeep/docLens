import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from doclens.apps.fablecut.site import Site, read_pages, slugify
from doclens.apps.fablecut.sources import GITHUB, SourceError, load_pages
from doclens.core.ingest.sync import sync_pages
from doclens.core.storage.pages import PageStore

BLOB = f"{GITHUB}/blob/v1.24.0"
NOW = datetime(2026, 12, 18, tzinfo=UTC)


def by_title(pages, path):
    return {page.title: page for page in pages if page.source_path == path}


def test_version_comes_from_package_json_and_pins_links(repo):
    version, pages = load_pages(repo, NOW)
    assert version == "1.24.0"
    assert all(page.version == "1.24.0" and page.app == "fablecut" for page in pages)
    github = [page.source_url for page in pages if "github.com" in page.source_url]
    assert github and all(url.startswith(BLOB + "/") for url in github)


def test_every_unit_has_a_unique_url(repo):
    _, pages = load_pages(repo, NOW)
    urls = [page.source_url for page in pages]
    assert len(urls) == len(set(urls))


def test_readme_drops_noise_and_skips_community(repo):
    readme = by_title(load_pages(repo, NOW)[1], "README.md")
    assert set(readme) == {
        "Overview",
        "Why it's interesting",
        "Features",
        "Driving it with an AI agent",
    }
    overview = readme["Overview"].markdown
    assert "FableCut edits video in the browser." in overview
    for noise in ("<div", "<img", "[![", "docs/i18n"):
        assert noise not in overview


def test_readme_audience_and_feature_subheadings(repo):
    readme = by_title(load_pages(repo, NOW)[1], "README.md")
    assert readme["Features"].audience == "user"
    assert readme["Driving it with an AI agent"].audience == "agent"
    features = readme["Features"].markdown
    assert "### Editing" in features and "### Export" in features
    assert "Press **S**" in features  # bold inside a line is left alone
    assert readme["Why it's interesting"].source_url == f"{BLOB}/README.md#why-its-interesting"


def test_manual_sections_link_to_their_published_page(repo):
    manual = by_title(load_pages(repo, NOW)[1], "CLAUDE.md")
    site = "https://fablecut.space/docs/"
    assert manual["Run"].source_url == site  # [["Run"]]: the text before its first ###
    assert manual["On a phone or tablet"].source_url == site + "phone/"
    assert manual["MCP connection (preferred)"].source_url == site + "mcp/#mcp-connection"
    assert (
        manual["Token-efficient editing (important for agents)"].source_url
        == site + "mcp/#token-efficient-editing"
    )
    assert manual["Color"].source_url == site + "color/"
    assert manual["project.json schema"].source_url == site + "project-json/"
    assert all(page.audience == "agent" for page in manual.values())


def test_anchor_missing_on_the_page_links_the_page_then_github(repo):
    manual = by_title(load_pages(repo, NOW)[1], "CLAUDE.md")
    # No id on the page: link the page. A second such section would share that
    # link, so it gets its GitHub anchor instead.
    assert manual["Missing id section"].source_url == "https://fablecut.space/docs/mcp/"
    assert manual["Second missing id"].source_url == f"{BLOB}/CLAUDE.md#second-missing-id"


def test_unplaced_manual_section_links_to_github(repo):
    manual = by_title(load_pages(repo, NOW)[1], "CLAUDE.md")
    assert manual["Unplaced section"].source_url == f"{BLOB}/CLAUDE.md#unplaced-section"


def test_manual_sub_sections_carry_their_parent_heading(repo):
    manual = by_title(load_pages(repo, NOW)[1], "CLAUDE.md")
    assert manual["Color"].markdown.startswith(
        "# FableCut manual\n\n## project.json schema\n\n### Color\n"
    )


def test_studio_is_split_at_its_own_top_level(repo):
    studio = by_title(load_pages(repo, NOW)[1], "docs/docs/studio.md")
    assert set(studio) == {"Open Studio", "Exports"}
    assert studio["Exports"].source_url == "https://fablecut.space/docs/studio/#exports"
    assert studio["Exports"].audience == "user"


def test_changelog_has_one_unit_per_release(repo):
    changelog = by_title(load_pages(repo, NOW)[1], "CHANGELOG.md")
    assert set(changelog) == {
        "1.24.0 - 2026-12-12",
        "1.23.0 - 2026-12-01",
    }  # empty Unreleased skipped
    assert changelog["1.23.0 - 2026-12-01"].source_url == f"{BLOB}/CHANGELOG.md#1230---2026-12-01"
    assert "Export no longer stalls." in changelog["1.23.0 - 2026-12-01"].markdown


def test_shortcut_groups_become_tables_with_line_links(repo):
    shortcuts = by_title(load_pages(repo, NOW)[1], "index.html")
    assert set(shortcuts) == {"Playback", "Editing"}
    playback = shortcuts["Playback"]
    assert "| Space | Play / pause |" in playback.markdown
    assert "| J K | Shuttle \\| reverse |" in playback.markdown  # a | in a cell is escaped
    lines = (repo / "index.html").read_text(encoding="utf-8").splitlines()
    start, end = (int(n) for n in playback.source_url.split("#L")[1].split("-L"))
    assert lines[start - 1].strip() == '<section class="keys-sec">'
    assert lines[end - 1].strip() == "</table>"


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"package.json": None}, "no package.json"),
        ({"package.json": json.dumps({"name": "other", "version": "1"})}, "not FableCut"),
        ({"CHANGELOG.md": None}, "CHANGELOG.md not found"),
        ({"index.html": "<html><body></body></html>"}, "no keyboard shortcuts dialog"),
    ],
)
def test_broken_repo_is_reported(repo, files, message):
    for path, text in files.items():
        if text is None:
            (repo / path).unlink()
        else:
            (repo / path).write_text(text, encoding="utf-8")
    with pytest.raises(SourceError, match=message):
        load_pages(repo, NOW)


def test_reingest_touches_only_changed_sections(repo):
    store = PageStore(":memory:")
    _, pages = load_pages(repo, NOW)
    first = sync_pages(store, "fablecut", pages)
    assert len(first.added) == len(pages)

    _, again = load_pages(repo, NOW)
    assert sync_pages(store, "fablecut", again).unchanged == [p.source_url for p in again]

    readme = repo / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace("one JSON file", "one JSON document"),
        encoding="utf-8",
    )
    changelog = repo / "CHANGELOG.md"
    text = changelog.read_text(encoding="utf-8")
    changelog.write_text(text[: text.index("## [1.23.0]")], encoding="utf-8")
    report = sync_pages(store, "fablecut", load_pages(repo, NOW)[1])
    assert report.changed == [f"{BLOB}/README.md#why-its-interesting"]
    assert report.removed == [f"{BLOB}/CHANGELOG.md#1230---2026-12-01"]
    assert report.added == []


def test_build_js_pages_are_read():
    pages = read_pages(
        'const PAGES = [\n  {\n    slug: "", parts: [["Run"], ["How it works", "*"]],\n  },\n'
        '  {\n    slug: "studio", file: "docs/docs/studio.md",\n  },\n];\n'
    )
    assert [(p.slug, p.parts, p.file) for p in pages] == [
        ("", (("Run", None), ("How it works", "*")), None),
        ("studio", (), "docs/docs/studio.md"),
    ]


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("Token-efficient editing (important for agents)", "token-efficient-editing"),
        ("Timeline edit ops (`fablecut_patch_project`)", "timeline-edit-ops"),
        (
            "The asset library (`./library/`) — default media",
            "the-asset-library-library-default-media",
        ),
        ("**Bold** and *em* & more", "bold-and-em-more"),
        ("!!!", "section"),
    ],
)
def test_slugify_matches_build_js(title, slug):
    assert slugify(title) == slug


def test_site_without_published_page_returns_none(repo):
    (repo / "docs/docs/phone/index.html").unlink()
    assert Site(repo).manual_url("Run", "On a phone or tablet") is None


@pytest.mark.skipif(not os.environ.get("FABLECUT_REPO"), reason="needs a FableCut clone")
def test_real_repo_loads():
    version, pages = load_pages(Path(os.environ["FABLECUT_REPO"]), NOW)
    paths = {page.source_path for page in pages}
    assert paths == {"README.md", "CLAUDE.md", "docs/docs/studio.md", "CHANGELOG.md", "index.html"}
    manual = [page for page in pages if page.source_path == "CLAUDE.md"]
    assert all(page.source_url.startswith("https://fablecut.space/docs/") for page in manual)
    assert version
