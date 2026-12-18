"""A miniature FableCut repo with the same layout as the real one."""

import json
from pathlib import Path

import pytest

README = """\
<div align="center">
<img src="docs/banner.png">
</div>

**A browser video editor.**

[![Docs](https://img.shields.io/badge/docs-x)](https://fablecut.space/docs/)
**English** · [日本語](docs/i18n/README.ja.md)

FableCut edits video in the browser.

## Why it's interesting

The timeline is one JSON file.

## Features

**Editing**

- Press **S** to split at the playhead.

**Export**

- Click **Export** in the top bar.

## Driving it with an AI agent

Use the MCP server.

## Community

Join the Discord.
"""

MANUAL = """\
# FableCut manual

Read this first.

## Run

Start with `node server.js`.

### On a phone or tablet

Open the LAN address.

## MCP connection (preferred)

Register the server.

### Token-efficient editing (important for agents)

Patch, don't rewrite.

### Missing id section

This heading has no id on the published page.

### Second missing id

Neither does this one.

## project.json schema

The whole edit in one file.

### Color

Grade with lift, gamma and gain.

## Unplaced section

Nothing on the site covers this.
"""

BUILD_JS = """\
const PAGES = [
  {
    slug: "", nav: "Overview", title: "FableCut docs", group: "Start",
    parts: [["Run"]],
  },
  {
    slug: "studio", nav: "Studio", title: "FableCut Studio", group: "Start",
    file: "docs/docs/studio.md",
  },
  {
    slug: "phone", nav: "Phone", title: "On a phone or tablet", group: "Start",
    parts: [["Run", "On a phone or tablet"]],
  },
  {
    slug: "mcp", nav: "MCP tools", title: "MCP tools", group: "Start",
    parts: [["MCP connection", "*"]],
  },
  {
    slug: "project-json", nav: "project.json", title: "project.json", group: "The timeline",
    parts: [["project.json schema"]],
  },
  {
    slug: "color", nav: "Color", title: "Color", group: "Picture and sound",
    parts: [["project.json schema", "Color"]], promote: true,
  },
];
"""

STUDIO = """\
### Open Studio

Go to studio.fablecut.space.

### Exports

Exports are written to the project folder.
"""

CHANGELOG = """\
# Changelog

All notable changes.

## [Unreleased]

## [1.24.0] - 2026-12-12

### Fixed

- Split keeps keyframes.

## [1.23.0] - 2026-12-01

### Fixed

- Export no longer stalls.
"""

INDEX_HTML = """\
<!doctype html>
<html lang="en"><body>
<button id="btnExport">Export</button>
<div class="overlay hidden" id="helpOverlay">
  <div class="dialog help">
    <div class="keys-cols" id="helpKeys">
      <section class="keys-sec">
        <h3>Playback</h3>
        <table class="keys">
          <tr><td><kbd>Space</kbd></td><td>Play / pause</td></tr>
          <tr><td><kbd>J</kbd> <kbd>K</kbd></td><td>Shuttle | reverse</td></tr>
        </table>
      </section>
      <section class="keys-sec">
        <h3>Editing</h3>
        <table class="keys">
          <tr><td><kbd>S</kbd></td><td>Split at playhead</td></tr>
        </table>
      </section>
    </div>
  </div>
</div>
</body></html>
"""

PUBLISHED_IDS = {
    "": ["run"],
    "studio": ["open-studio", "exports"],
    "phone": [],
    "mcp": ["mcp-connection", "token-efficient-editing"],
    "project-json": [],
    "color": [],
}


def write_repo(root: Path, version: str = "1.24.0") -> Path:
    files = {
        "package.json": json.dumps({"name": "fablecut", "version": version}),
        "README.md": README,
        "CLAUDE.md": MANUAL,
        "CHANGELOG.md": CHANGELOG,
        "index.html": INDEX_HTML,
        "docs/docs/build.js": BUILD_JS,
        "docs/docs/studio.md": STUDIO,
    }
    for slug, ids in PUBLISHED_IDS.items():
        heads = "".join(f'<h2 id="{anchor}">x</h2>' for anchor in ids)
        files[f"docs/docs/{slug + '/' if slug else ''}index.html"] = f"<main>{heads}</main>"
    for path, text in files.items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")
    return root


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return write_repo(tmp_path / "FableCut")
