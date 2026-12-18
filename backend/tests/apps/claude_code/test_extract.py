import pytest

from doclens.apps.claude_code.extract import ExtractError, from_html, from_markdown

URL = "https://docs.test/en/keys"
FILLER = "This paragraph explains the feature in enough words to count as main content. " * 4


def test_markdown_boilerplate_is_removed():
    document = from_markdown(
        "---\nagent:\n  endpoint: https://x.test\n---\n\n"
        "> ## Documentation Index\n> Fetch the index at: https://x.test\n> Use it.\n\n"
        "# Keys\r\n\r\n> Reference.\n\nBody\n"
    )
    assert document.title == "Keys"
    assert document.markdown == "# Keys\n\n> Reference.\n\nBody\n"


@pytest.mark.parametrize("text", ["", "no title here", "# Title only\n"])
def test_unusable_markdown_is_rejected(text):
    with pytest.raises(ExtractError):
        from_markdown(text)


def test_html_keeps_headings_and_drops_navigation():
    document = from_html(
        f"""<html><head><title>Keys | Docs</title></head><body>
        <nav><a href="/a">Nav link</a></nav>
        <main><h1>Keys</h1><p>{FILLER}</p><h2>General</h2><p>{FILLER}</p></main>
        </body></html>""",
        URL,
    )
    assert document.title == "Keys"
    assert document.markdown.startswith("# Keys\n\n")
    assert "## General" in document.markdown
    assert "Nav link" not in document.markdown


def test_tables_in_scroll_wrappers_are_kept():
    """Regression: Trafilatura dropped every shortcut table on the real docs site."""
    table = """<table><thead><tr><th>Key</th><th>Action</th></tr></thead>
        <tbody><tr><td>Ctrl+O</td><td>Open</td></tr></tbody></table>"""
    document = from_html(
        f"""<html><body><main><h1>Keys</h1><p>{FILLER}</p><h2>General</h2>
        <div role="presentation"><div role="region"><div role="presentation"><div>{table}</div>
        </div></div></div><p>{FILLER}</p></main></body></html>""",
        URL,
    )
    rows = [line for line in document.markdown.splitlines() if line.startswith("|")]
    assert any("Ctrl+O" in row and "Open" in row for row in rows)


@pytest.mark.parametrize(
    "html", ["", "<html><head><title>App</title></head><body><div id='root'></div></body></html>"]
)
def test_html_without_content_is_rejected(html):
    with pytest.raises(ExtractError):
        from_html(html, URL)
