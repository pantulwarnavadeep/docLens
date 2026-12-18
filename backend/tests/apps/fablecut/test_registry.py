import os
from pathlib import Path

import pytest

from doclens.apps.fablecut.registry import (
    CONTROLS_FILE,
    DestructiveRules,
    build_registry,
    coverage_docs,
    live_skip,
    load_destructive_rules,
    selector_defaults,
)
from doclens.apps.fablecut.sources import SourceError, open_repo
from doclens.core.schemas import ElementType

BLOB = "https://github.com/ronak-create/FableCut/blob/v1.24.0"


@pytest.fixture
def registry(repo: Path):
    return build_registry(open_repo(repo))


@pytest.fixture
def entries(registry):
    return {entry.ui_id: entry for entry in registry.entries}


def test_control_with_an_id(entries):
    search = entries["btnSearch"]
    assert search.label == "Search"
    assert search.expected_selector == "#btnSearch"
    assert search.confidence == 0.9
    assert search.shortcut == "Ctrl/Cmd+K"
    assert search.description == "Search everything (Ctrl/Cmd+K)"
    assert search.area == "search"
    assert str(search.source_url).startswith(f"{BLOB}/index.html#L")


def test_icon_button_named_by_its_tooltip(entries):
    ripple = entries["edit-tool:ripple"]
    assert ripple.label == "Ripple edit"  # the tooltip's name part, without "(B)"
    assert ripple.shortcut == "B"
    assert ripple.expected_selector == '#timelinePanel button[data-edit-tool="ripple"]'
    assert ripple.confidence == 0.8
    assert ripple.area == "timeline"


def test_selector_uses_a_data_attribute_only_when_unique(entries):
    music = entries["tab:music"]  # data-group is shared, data-tab is not
    assert music.expected_selector == '#timelinePanel button[data-tab="music"]'
    audio = entries["timelinePanel:audio"]  # nothing unique: by position
    assert audio.expected_selector.startswith("#timelinePanel > div:nth-of-type(1) > button:")
    assert audio.confidence == 0.6


def test_unnamed_controls_are_skipped_and_noted(registry):
    assert any("1 controls in index.html have no name" in note for note in registry.notes)


def test_settings_rows_and_labels(entries):
    link = entries["setLink"]
    assert link.label == "Link selection"  # not the hint after it
    assert link.element_type == ElementType.CHECKBOX
    assert link.menu_path == ["Settings", "Link selection"]
    assert link.area == "settings"
    layout = entries["setLayout"]
    assert layout.label == "Layout"  # from <label for>
    assert layout.element_type == ElementType.DROPDOWN


def test_dialogs(entries):
    dialog = entries["settingsOverlay"]
    assert dialog.element_type == ElementType.DIALOG
    assert dialog.label == "Settings"
    assert "helpOverlay" not in entries  # no heading in the fixture


def test_shortcuts(entries):
    split = entries["key:editing:s"]
    assert split.label == "Split at playhead"
    assert split.shortcut == "S"
    assert split.element_type == ElementType.SHORTCUT
    assert split.menu_path == ["Keyboard shortcuts", "Editing"]
    assert entries["key:playback:j-k"].shortcut == "J K"


def test_menu_items(registry, entries):
    remove = entries["ctx:track:remove-track"]
    assert remove.menu_path == ["Right-click an empty track header", "Remove track"]
    assert remove.element_type == ElementType.MENU_ITEM
    assert remove.destructive
    assert entries["ctx:clip:disable-clip"].shortcut == "Shift+E"
    assert entries["ctx:clip:enable-clip"].shortcut == "Shift+E"
    assert entries["ctx:clip:find-timeline-instances"].label == "Find timeline instances"
    labels = {e.label for e in registry.entries}
    assert not any("<" in label or "${" in label for label in labels)
    assert any("showPopover" in note for note in registry.notes)


def test_inspector_sections_and_rows(entries):
    section = entries["insp:audio-gain"]
    assert section.label == "Audio & gain"
    assert section.element_type == ElementType.SECTION
    gain = entries["insp:audio-gain:gain"]
    assert gain.menu_path == ["Inspector", "Audio & gain", "Gain"]
    assert gain.expected_selector == '#inspector [data-k="gain"]'
    assert entries["insp:audio-gain:pan"].expected_selector is None
    assert live_skip(gain) == "shown only for a selected clip"
    assert live_skip(entries["btnSearch"]) is None


def test_controls_file(entries):
    solo = entries["track:solo"]
    assert solo.label == "S"
    assert solo.expected_selector == '.track-head[data-track="{track}"] .track-solo'
    assert str(solo.source_url).startswith(f"{BLOB}/app.js#L")
    assert selector_defaults() == {"track": "V1"}


def test_controls_file_anchor_must_exist(repo: Path):
    script = repo / "app.js"
    script.write_text(script.read_text(encoding="utf-8").replace("track-solo", "x"), "utf-8")
    with pytest.raises(SourceError, match=r"no longer in app\.js"):
        build_registry(open_repo(repo))


def test_destructive(entries):
    assert entries["btnDelete"].destructive  # named by its tooltip "Delete selected"
    assert not entries["btnSearch"].destructive
    assert not entries["key:editing:s"].destructive


def test_destructive_rules_file_compiles_and_safe_wins(entries):
    rules = load_destructive_rules()
    assert isinstance(rules, DestructiveRules) and rules.destructive and rules.safe
    entry = entries["btnSearch"]
    favorites = entry.model_copy(update={"label": "Remove from favorites"})
    track = entry.model_copy(update={"label": "Remove track"})
    assert not rules.matches(favorites)
    assert rules.matches(track)


def test_coverage_docs_are_user_readme_sections(repo: Path):
    note, docs = coverage_docs(repo)
    assert docs and all(url.startswith(f"{BLOB}/README.md") for url, _ in docs)
    assert "README.md" in note


def test_controls_file_is_valid_toml():
    assert "[[control]]" in CONTROLS_FILE.read_text(encoding="utf-8")


@pytest.mark.skipif(not os.environ.get("FABLECUT_REPO"), reason="needs a FableCut clone")
def test_real_repo():
    registry = build_registry(open_repo(Path(os.environ["FABLECUT_REPO"])))
    entries = {e.ui_id: e for e in registry.entries}
    assert len(entries) == len(registry.entries) > 250
    assert entries["btnExport"].expected_selector == "#btnExport"
    assert entries["btnRippleDelete"].destructive
    assert not entries["btnPlay"].destructive
    assert entries["btnSplit"].shortcut == "S"
    assert not any("<" in e.label for e in registry.entries)


def test_registry_command_writes_registry_and_report(repo: Path, tmp_path, monkeypatch, capsys):
    from doclens import cli

    data = tmp_path / "data"
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)  # no .env from the real project
    argv = ["doclens", "--data-dir", str(data), "registry", "fablecut", "--repo", str(repo)]
    monkeypatch.setattr("sys.argv", argv)
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert "version    1.24.0" in out and "coverage" in out
    assert (data / "registry" / "fablecut-1.24.0.json").is_file()
    report = (data / "registry" / "fablecut-1.24.0-report.md").read_text(encoding="utf-8")
    assert "## Docs coverage" in report and "Not run." in report
