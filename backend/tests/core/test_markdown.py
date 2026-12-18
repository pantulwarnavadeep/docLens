import pytest

from doclens.core.ingest.markdown import github_anchor, headings, split_sections

DOC = """\
intro line

## First

text

```bash
## not a heading
```

### Fixed

a

## Second

### Fixed

b
"""


def test_sections_cut_at_chosen_levels_with_line_ranges():
    sections = split_sections(DOC, levels=(2,))
    assert [s.heading.title if s.heading else None for s in sections] == [None, "First", "Second"]
    preamble, first, second = sections
    assert (preamble.start, preamble.end) == (1, 2)
    assert (first.start, first.end) == (3, 14)  # "## Second" is line 15
    assert first.text.splitlines()[0] == "## First"
    assert "## not a heading" in first.text  # inside a fence, so not a cut
    assert second.end == len(DOC.splitlines())


def test_nested_levels_carry_their_path():
    sections = split_sections(DOC, levels=(2, 3))
    assert [s.path for s in sections if s.heading] == [
        ("First",),
        ("First", "Fixed"),
        ("Second",),
        ("Second", "Fixed"),
    ]


def test_no_preamble_when_the_file_starts_with_a_heading():
    assert split_sections("## A\n\nx\n")[0].heading.title == "A"


def test_repeated_headings_get_numbered_anchors_like_github():
    assert [h.anchor for h in headings(DOC)] == ["first", "fixed", "second", "fixed-1"]


@pytest.mark.parametrize(
    ("title", "anchor"),
    # Anchors GitHub generated for FableCut's README and CHANGELOG at v1.24.0.
    [
        ("Why it's interesting", "why-its-interesting"),
        ("Or install it as a Claude Code plugin", "or-install-it-as-a-claude-code-plugin"),
        ("Architecture Overview", "architecture-overview"),
        ("[1.24.0] - 2026-12-12", "1240---2026-12-12"),
        ("[Unreleased]", "unreleased"),
        ("Use `fablecut_patch_project`", "use-fablecut_patch_project"),
        ("See [the docs](https://x.y)", "see-the-docs"),
    ],
)
def test_github_anchor(title, anchor):
    assert github_anchor(title) == anchor
