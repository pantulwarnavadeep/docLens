"""Store a full set of pages for an app, writing only what changed.

Used by apps whose sources are read whole, such as a local repo. A page whose
text is unchanged keeps the version it was first seen in; a change to its
title, source path or audience alone is saved without bumping that version.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from doclens.core.storage.pages import Page, PageStore


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    removal_skipped: int = 0
    """Pages kept because more than half the known pages vanished at once."""


def sync_pages(store: PageStore, app: str, pages: Sequence[Page]) -> SyncReport:
    urls = [page.source_url for page in pages]
    if len(set(urls)) != len(urls):
        duplicates = sorted({url for url in urls if urls.count(url) > 1})
        raise ValueError(f"two pages share a source URL: {duplicates}")
    if any(page.app != app for page in pages):
        raise ValueError(f"every page must belong to {app}")

    report = SyncReport()
    known = {page.source_url: page for page in store.pages(app)}
    for page in pages:
        old = known.get(page.source_url)
        if old is None:
            store.save(page)
            report.added.append(page.source_url)
        elif old.content_hash != page.content_hash:
            store.save(page)
            report.changed.append(page.source_url)
        elif (old.title, old.source_path, old.audience) != (
            page.title,
            page.source_path,
            page.audience,
        ):
            store.save(replace(page, version=old.version, fetched_at=old.fetched_at))
            report.changed.append(page.source_url)
        else:
            report.unchanged.append(page.source_url)

    missing = sorted(known.keys() - set(urls))
    if len(missing) > len(known) / 2:
        report.removal_skipped = len(missing)
    else:
        for url in missing:
            store.delete(app, url)
        report.removed = missing
    return report
