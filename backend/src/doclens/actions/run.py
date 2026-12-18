"""Extract UI action maps for many pages, skipping those already done."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from doclens.actions.extract import EXTRACTOR_VERSION, PageResult, extract_page
from doclens.interfaces import JsonGenerator, Usage
from doclens.storage.actions import ActionStore, PageMap
from doclens.storage.pages import Page

log = logging.getLogger(__name__)


@dataclass
class ExtractReport:
    results: list[PageResult] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    errored: dict[str, str] = field(default_factory=dict)
    """Pages whose request failed outright (network, auth). Their old map is kept."""
    removed: list[str] = field(default_factory=list)

    @property
    def usage(self) -> Usage:
        total = Usage()
        for result in self.results:
            total += result.usage
        return total


def extractor_name(generator: JsonGenerator) -> str:
    return f"{generator.name}|extractor-{EXTRACTOR_VERSION}"


async def extract_pages(
    pages: Sequence[Page],
    store: ActionStore,
    generator: JsonGenerator,
    *,
    all_pages: Sequence[Page] | None = None,
    concurrency: int = 4,
    redo: bool = False,
) -> ExtractReport:
    """Extract `pages`. Maps for pages missing from `all_pages` are deleted."""
    report = ExtractReport()
    extractor = extractor_name(generator)
    app = pages[0].app if pages else None
    known = store.maps(app) if app else {}
    if all_pages is not None and app:
        current = {page.source_url for page in all_pages}
        for url in sorted(set(known) - current):
            store.delete(app, url)
            report.removed.append(url)

    todo = []
    for page in pages:
        old = known.get(page.source_url)
        if (
            not redo
            and old is not None
            and old.content_hash == page.content_hash
            and old.extractor == extractor
        ):
            report.unchanged.append(page.source_url)
        else:
            todo.append(page)

    gate = asyncio.Semaphore(concurrency)

    async def run(page: Page) -> None:
        async with gate:
            try:
                result = await extract_page(page, generator)
            except Exception as error:
                log.warning("failed %s: %s", page.source_url, error)
                report.errored[page.source_url] = f"{type(error).__name__}: {error}"
                return
        report.results.append(result)
        store.save(
            PageMap(
                app=page.app,
                source_url=page.source_url,
                content_hash=page.content_hash,
                extractor=extractor,
                valid=result.valid,
                actions=result.actions,
                errors=result.errors,
                extracted_at=datetime.now(UTC).isoformat(timespec="seconds"),
            )
        )
        status = "ok" if result.valid else f"REJECTED {len(result.errors)} errors"
        log.info("%s %s (%d actions)", status, page.source_url, len(result.actions))

    await asyncio.gather(*(run(page) for page in todo))
    report.results.sort(key=lambda result: result.source_url)
    return report
