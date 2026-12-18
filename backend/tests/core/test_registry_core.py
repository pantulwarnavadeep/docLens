import json

import pytest

from doclens.core.registry import Registry
from doclens.core.registry.coverage import Ref, Resolver, coverage, doc_tasks, normalise
from doclens.core.registry.keys import combos, looks_like_keys, only_modifiers
from doclens.core.registry.live import Status, check_entries, label_matches
from doclens.core.registry.report import render, with_docs_refs, write_json
from doclens.core.schemas import ElementType, UIEntry

DOC = "https://example.com/readme#features"


def entry(ui_id: str, label: str, **fields) -> UIEntry:
    return UIEntry(
        app="demo",
        version="1.0.0",
        source_url="https://example.com/index.html#L1",
        ui_id=ui_id,
        label=label,
        element_type=fields.pop("element_type", ElementType.BUTTON),
        area="general",
        confidence=0.9,
        source="test",
        **fields,
    )


# --- keys ---


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("⇧E", "Shift+E"),
        ("shift + e", "Shift+E"),
        ("Ctrl/Cmd+K", "Ctrl+K"),
        ("Ctrl/⌘+K", "Ctrl+K"),
        ("Alt+⇧m", "Shift+Alt+M"),
        ("Del", "Delete"),
        ("←", "Left"),
    ],
)
def test_key_spellings_compare_equal(a, b):
    assert combos(a) == combos(b) != frozenset()


def test_key_lists_and_alternatives():
    assert combos("J K L") == {"j", "k", "l"}
    assert combos("J/L") == {"j", "l"}
    assert combos("[ / ]") == {"[", "]"}
    assert combos("Ctrl+Z / Ctrl+⇧+Z") == {"ctrl+z", "ctrl+shift+z"}
    assert combos("Ctrl++") == {"ctrl++"}


@pytest.mark.parametrize("text", ["+V", "Selection tool", "Ctrl/Cmd", "Fit", "Ctrl+K+J", ""])
def test_not_keys(text):
    assert not looks_like_keys(text)


def test_only_modifiers():
    assert only_modifiers("Shift") and only_modifiers("Ctrl/Cmd")
    assert not only_modifiers("Shift+E") and not only_modifiers("Lock")


# --- coverage ---

MARKDOWN = """\
# README

- **Track lock** — the padlock. Press **Lock** to pin it,
  then <kbd>Ctrl</kbd>+<kbd>L</kbd> to unlink.
- Plain item without names
- **Mixer** shows **every fader the project has ever had** and **Missing thing**
  - Nested: <kbd>Shift+click</kbd> adds, hold **Shift**

```
- **Not a task** inside a fence
```
"""


def test_doc_tasks_join_lines_and_skip_fences():
    tasks = doc_tasks(MARKDOWN, DOC)
    assert len(tasks) == 4
    assert tasks[0].text.endswith("to unlink.")
    first = {(r.text, r.keys) for r in tasks[0].refs}
    # the lead-in "Track lock" names the feature, not a control
    assert first == {("Lock", False), ("Ctrl+L", True)}
    assert tasks[1].refs == ()
    # more than five words is emphasis
    assert {r.text for r in tasks[2].refs} == {"Mixer", "Missing thing"}
    assert all(r.gesture for r in tasks[3].refs)


def test_resolver():
    resolver = Resolver(
        [
            entry("lock", "Lock clip"),
            entry("del", "🗑", description="Delete selected (Del)", shortcut="Del"),
            entry("mixer", "Mixer"),
            entry("long", "Lock everything on all of the tracks"),
        ]
    )
    names = lambda ref: [e.ui_id for e in resolver.resolve(ref)]  # noqa: E731
    assert names(Ref("Lock", keys=False)) == ["lock"]  # a few more words are fine
    assert names(Ref("Delete selected", keys=False)) == ["del"]  # the tooltip's name
    assert names(Ref("Delete", keys=True)) == ["del"]
    assert names(Ref("mixer", keys=False)) == ["mixer"]
    assert names(Ref("Nothing", keys=False)) == []


def test_coverage_counts():
    entries = [entry("lock", "Lock clip"), entry("unlink", "Unlink", shortcut="Ctrl/Cmd+L")]
    entries.append(entry("mixer", "Mixer"))
    result = coverage(entries, [(DOC, MARKDOWN)])
    assert (result.tasks, result.covered) == (2, 1)  # the plain and gesture-only items are not
    assert (result.refs, result.resolved_refs, result.gestures) == (4, 3, 2)
    assert [ref.text for _, ref in result.unresolved] == ["Missing thing"]
    assert result.docs_refs == {"lock": DOC, "unlink": DOC, "mixer": DOC}
    assert result.ratio == 0.5


def test_normalise():
    assert normalise("⬇ Export…") == "export"
    assert normalise("Title &amp; caption") == "title caption"


# --- live checks, against a stand-in page ---


class FakeElement:
    def __init__(self, visible: bool, snapshot: str = "", dom: str = ""):
        self.visible, self.snapshot, self.dom = visible, snapshot, dom

    def is_visible(self):
        return self.visible

    def aria_snapshot(self):
        return self.snapshot

    def evaluate(self, script):
        return self.dom


class FakeLocator:
    def __init__(self, elements):
        self.elements = elements

    def count(self):
        return len(self.elements)

    @property
    def first(self):
        return self.elements[0]


class FakePage:
    def __init__(self, elements):
        self.elements = elements
        self.asked: list[str] = []

    def locator(self, selector):
        self.asked.append(selector)
        return FakeLocator(self.elements.get(selector, []))


def test_check_entries_statuses():
    page = FakePage(
        {
            "#play": [FakeElement(True, '- button "▶ Play (Space)"')],
            "#dialog": [FakeElement(False, dom="Export settings")],
            "#wrong": [FakeElement(True, '- button "Something else"')],
            "#twice": [FakeElement(True), FakeElement(True)],
            '.track[data-track="V1"] .solo': [FakeElement(True, '- button "S" [pressed]')],
        }
    )
    entries = [
        entry("play", "Play", expected_selector="#play"),
        entry("dialog", "Export", expected_selector="#dialog"),
        entry("wrong", "Split", expected_selector="#wrong"),
        entry("twice", "Twice", expected_selector="#twice"),
        entry("gone", "Gone", expected_selector="#gone"),
        entry("solo", "S", expected_selector='.track[data-track="{track}"] .solo'),
        entry("menu", "Lock clip"),
        entry("row", "Gain", expected_selector="#row"),
    ]
    skip = lambda e: "needs a clip" if e.ui_id == "row" else None  # noqa: E731
    checks = {c.ui_id: c for c in check_entries(page, entries, {"track": "V1"}, skip)}
    assert checks["play"].status == Status.OK and checks["play"].how == "aria"
    assert checks["dialog"].status == Status.HIDDEN and checks["dialog"].how == "dom"
    assert checks["wrong"].status == Status.LABEL_MISMATCH
    assert checks["wrong"].name == "Something else"
    assert checks["twice"].status == Status.AMBIGUOUS
    assert checks["gone"].status == Status.MISSING
    assert checks["solo"].status == Status.OK
    assert checks["menu"].status == Status.NOT_CHECKED and checks["menu"].reason == "no selector"
    assert checks["row"].reason == "needs a clip"
    assert "#row" not in page.asked  # skipped entries are not looked up


def test_label_matches():
    assert label_matches("Split", "✂ Split")
    assert label_matches("▶", "▶")
    assert not label_matches("▶", "◀")
    assert not label_matches("Lock", "Unlock clip")
    assert label_matches("Link selection", "Link selection Selecting a clip highlights")


# --- report ---


def test_report_and_json(tmp_path):
    registry = Registry(
        "demo",
        "1.0.0",
        [entry("lock", "Lock clip"), entry("del", "Delete", destructive=True)],
        ["2 things skipped"],
    )
    result = coverage(registry.entries, [(DOC, MARKDOWN)])
    registry = with_docs_refs(registry, result)
    assert str(registry.entries[0].docs_ref) == DOC
    assert registry.entries[1].docs_ref is None

    path = tmp_path / "out" / "demo.json"
    write_json(registry, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["version"] == "1.0.0" and len(data["entries"]) == 2
    UIEntry.model_validate(data["entries"][0])

    text = render(registry, result, "Docs: the test README.", None)
    assert "2 entries, 1 destructive." in text
    assert "- `del`: Delete" in text
    assert "`Missing thing`" in text
    assert "Not run." in text
    assert "2 things skipped" in text
