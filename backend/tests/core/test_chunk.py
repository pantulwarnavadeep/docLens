import re

import pytest

from doclens.core.ingest.chunk import chunk_page

URL = "https://docs.test/en/page"


def count_words(text: str) -> int:
    return len(text.split())


def chunks_of(markdown: str, min_tokens: int = 30, max_tokens: int = 80):
    return chunk_page(
        markdown,
        app="demo",
        version="1.0",
        source_url=URL,
        content_hash="a" * 64,
        count_tokens=count_words,
        min_tokens=min_tokens,
        max_tokens=max_tokens,
    )


def words(count: int, tag: str = "w") -> str:
    return " ".join(f"{tag}{i}" for i in range(count))


def test_chunk_starts_with_breadcrumb_and_url():
    [chunk] = chunks_of("# Guide\n\n## Setup\n\nInstall it.\n")
    assert chunk.text == f"Guide > Setup\n{URL}\n\n# Guide\n\n## Setup\n\nInstall it."
    assert chunk.breadcrumb == ["Guide", "Setup"]
    assert (chunk.app, chunk.version, str(chunk.source_url)) == ("demo", "1.0", URL)


def test_large_sections_are_split_at_headings():
    chunks = chunks_of(f"# G\n\n## A\n\n{words(40, 'a')}\n\n## B\n\n{words(40, 'b')}\n")
    assert [c.breadcrumb for c in chunks] == [["G", "A"], ["G", "B"]]


def test_small_sections_merge_under_their_shared_heading():
    [chunk] = chunks_of("# G\n\n## A\n\n### One\n\nfirst\n\n### Two\n\nsecond\n")
    assert chunk.breadcrumb == ["G", "A"]
    assert "### One" in chunk.text and "### Two" in chunk.text


def test_sibling_heading_replaces_the_previous_one():
    chunks = chunks_of(f"# G\n\n## A\n\n### Deep\n\n{words(40, 'a')}\n\n## B\n\n{words(40, 'b')}\n")
    assert chunks[1].breadcrumb == ["G", "B"]


@pytest.mark.parametrize(
    "code", ["```bash\n# not a heading\n\nrun\n```", "~~~\n# not\n```\n# also not\n~~~"]
)
def test_hash_lines_in_code_are_not_headings(code):
    [chunk] = chunks_of(f"# G\n\n{code}\n\nafter\n")
    assert chunk.breadcrumb == ["G"]
    assert code in chunk.text


def test_longer_fence_is_not_closed_by_a_shorter_one():
    code = "````md\n```\n# inner\n```\n````"
    [chunk] = chunks_of(f"# G\n\n{code}\n\n## Real\n\ntext\n")
    assert code in chunk.text and "## Real" in chunk.text


def test_split_table_repeats_its_header():
    rows = "\n".join(f"| Ctrl+{i} | {words(6)} |" for i in range(20))
    chunks = chunks_of(f"# Keys\n\n| Key | Action |\n| :- | :- |\n{rows}\n")
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.text.count("| Key | Action |\n| :- | :- |") == 1
    found = re.findall(r"Ctrl\+(\d+) ", "\n".join(c.text for c in chunks))
    assert found == [str(i) for i in range(20)]


@pytest.mark.parametrize("before", ["", "Run this:\n"], ids=["own-block", "after-text"])
def test_split_code_keeps_balanced_fences(before):
    code = "\n".join(f"line{i} {words(6)}" for i in range(20))
    chunks = chunks_of(f"# G\n\n{before}```py\n{code}\n```\nafter\n")
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.text.count("```py\n") == 1
        assert chunk.text.count("```") == 2


@pytest.mark.parametrize(
    "body",
    [
        words(500),
        "\n\n".join(words(7, f"p{i}_") for i in range(60)),
        "\n\n".join(f"## H{i}\n\n{words(i * 7 % 90 + 1, f's{i}_')}" for i in range(40)),
        "\n".join(f"- item{i} {words(11)}" for i in range(50)),
    ],
    ids=["one-line", "paragraphs", "mixed-sections", "list"],
)
def test_sizes_stay_in_range_and_nothing_is_lost(body):
    chunks = chunks_of(f"# G\n\n{body}\n")
    assert all(30 <= count_words(c.text) <= 80 for c in chunks)
    kept = [w for c in chunks for w in c.text.split("\n\n", 1)[1].split()]
    assert kept == f"# G {body}".split()


def test_ids_are_stable_and_unique():
    page = f"# G\n\n{words(300)}\n"
    ids = [c.id for c in chunks_of(page)]
    assert ids == [c.id for c in chunks_of(page)]
    assert len(set(ids)) == len(ids)


def test_empty_page_has_no_chunks():
    assert chunks_of("# Only a title\n") == []


def test_source_metadata_and_area_are_attached():
    seen = []

    def classify(breadcrumb, text):
        seen.append(breadcrumb)
        return "export"

    chunks = chunk_page(
        "# Doc\n\n## Export\n\nClick Export.\n",
        app="demo",
        version="1",
        source_url="https://example.com/doc",
        content_hash="a" * 64,
        count_tokens=lambda text: len(text.split()),
        source_path="README.md",
        audience="user",
        classify=classify,
    )
    assert [(c.source_path, c.audience, c.ui_area) for c in chunks] == [
        ("README.md", "user", "export")
    ]
    assert seen == [("Doc", "Export")]


def test_metadata_defaults_to_none():
    [chunk] = chunk_page(
        "# Doc\n\ntext\n",
        app="demo",
        version="1",
        source_url="https://example.com/doc",
        content_hash="a" * 64,
        count_tokens=lambda text: len(text.split()),
    )
    assert (chunk.source_path, chunk.audience, chunk.ui_area) == (None, None, None)
