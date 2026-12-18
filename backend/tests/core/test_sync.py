import sqlite3
from dataclasses import replace

import pytest

from doclens.core.ingest.hashing import content_hash
from doclens.core.ingest.sync import sync_pages
from doclens.core.storage.pages import Page, PageStore


def page(slug: str, text: str = "body", version: str = "1.0.0", **kw) -> Page:
    return Page(
        app="demo",
        source_url=f"https://example.com/{slug}",
        title=kw.get("title", slug),
        markdown=f"# {slug}\n\n{text}\n",
        content_hash=content_hash(f"# {slug}\n\n{text}\n"),
        version=version,
        fetched_at=kw.get("fetched_at", "2026-12-01T00:00:00+00:00"),
        source_path=kw.get("source_path", "README.md"),
        audience=kw.get("audience", "user"),
    )


@pytest.fixture
def store():
    pages = PageStore(":memory:")
    yield pages
    pages.close()


def test_first_sync_adds_everything(store):
    report = sync_pages(store, "demo", [page("a"), page("b")])
    assert report.added == ["https://example.com/a", "https://example.com/b"]
    assert store.pages("demo")[0].audience == "user"
    assert store.pages("demo")[0].source_path == "README.md"


def test_changed_text_is_saved_with_the_new_version(store):
    sync_pages(store, "demo", [page("a"), page("b")])
    report = sync_pages(store, "demo", [page("a", "new", "2.0.0"), page("b", version="2.0.0")])
    assert report.changed == ["https://example.com/a"]
    assert report.unchanged == ["https://example.com/b"]
    stored = {p.source_url: p for p in store.pages("demo")}
    assert stored["https://example.com/a"].version == "2.0.0"
    assert stored["https://example.com/b"].version == "1.0.0"  # first seen in 1.0.0


def test_metadata_change_alone_keeps_the_first_seen_version(store):
    sync_pages(store, "demo", [page("a"), page("b")])
    report = sync_pages(
        store, "demo", [page("a", version="2.0.0", audience="agent"), page("b", version="2.0.0")]
    )
    assert report.changed == ["https://example.com/a"]
    stored = {p.source_url: p for p in store.pages("demo")}["https://example.com/a"]
    assert (stored.audience, stored.version) == ("agent", "1.0.0")


def test_vanished_pages_are_removed(store):
    sync_pages(store, "demo", [page("a"), page("b"), page("c")])
    report = sync_pages(store, "demo", [page("a"), page("b")])
    assert report.removed == ["https://example.com/c"]
    assert len(store.pages("demo")) == 2


def test_mass_vanishing_removes_nothing(store):
    sync_pages(store, "demo", [page("a"), page("b"), page("c")])
    report = sync_pages(store, "demo", [page("a")])
    assert report.removal_skipped == 2 and report.removed == []
    assert len(store.pages("demo")) == 3


def test_other_apps_are_untouched(store):
    store.save(replace(page("x"), app="other"))
    sync_pages(store, "demo", [page("a")])
    assert len(store.pages("other")) == 1


@pytest.mark.parametrize(
    ("pages", "message"),
    [
        ([page("a"), page("a")], "share a source URL"),
        ([replace(page("a"), app="other")], "must belong to demo"),
    ],
)
def test_bad_input_is_refused(store, pages, message):
    with pytest.raises(ValueError, match=message):
        sync_pages(store, "demo", pages)


def test_old_database_gains_the_new_columns(tmp_path):
    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.execute(
        """CREATE TABLE pages (app TEXT NOT NULL, source_url TEXT NOT NULL,
        title TEXT NOT NULL, markdown TEXT NOT NULL, content_hash TEXT NOT NULL,
        version TEXT NOT NULL, fetched_at TEXT NOT NULL,
        PRIMARY KEY (app, source_url)) STRICT"""
    )
    db.execute("INSERT INTO pages VALUES ('demo', 'https://e.com/a', 't', 'm', 'h', '1', 'now')")
    db.commit()
    db.close()

    store = PageStore(path)
    [old] = store.pages("demo")
    assert (old.source_path, old.audience) == (None, None)
    store.save(page("b"))
    assert {p.source_path for p in store.pages("demo")} == {None, "README.md"}
    store.close()
