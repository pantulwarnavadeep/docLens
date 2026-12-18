"""Crawl one app's docs and store only what changed."""

import hashlib
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from doclens.apps import AppConfig
from doclens.ingest import extract
from doclens.ingest.discover import PageRef, discover
from doclens.ingest.fetch import FetchError, NotAllowedError, PoliteClient
from doclens.storage.pages import Page, PageStore

log = logging.getLogger(__name__)

Renderer = Callable[[str], Awaitable[str]]
"""Returns a page's HTML after running its JavaScript."""

MARKDOWN_TYPES = {"text/markdown", "text/x-markdown", "text/plain"}


@dataclass
class CrawlReport:
    method: str
    version: str
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)
    """Listed pages that robots.txt or the domain allowlist rules out."""
    failed: dict[str, str] = field(default_factory=dict)
    removal_skipped: int = 0
    """Pages missing from discovery but kept, because too many vanished at once."""


def content_hash(markdown: str) -> str:
    """Hash cleaned text. Trailing whitespace is not a change."""
    normalised = "\n".join(line.rstrip() for line in markdown.strip().splitlines())
    return hashlib.sha256(normalised.encode()).hexdigest()


async def crawl(
    config: AppConfig,
    client: PoliteClient,
    store: PageStore,
    render: Renderer | None = None,
    limit: int | None = None,
) -> CrawlReport:
    version = await fetch_version(client, config)
    method, refs = await discover(client, config)
    selected = refs[:limit]
    report = CrawlReport(method=method, version=version)
    known = store.hashes(config.app)

    for number, ref in enumerate(selected, 1):
        url = ref.source_url
        try:
            document = await fetch_document(client, ref, render)
        except NotAllowedError as error:
            log.info("[%d/%d] skipped: %s: %s", number, len(selected), url, error)
            report.skipped[url] = str(error)
            continue
        except (FetchError, extract.ExtractError) as error:
            log.warning("[%d/%d] failed: %s: %s", number, len(selected), url, error)
            report.failed[url] = str(error)  # any stored copy is kept
            continue
        digest = content_hash(document.markdown)
        if known.get(url) == digest:
            report.unchanged.append(url)
            continue
        (report.changed if url in known else report.added).append(url)
        store.save(
            Page(
                app=config.app,
                source_url=url,
                title=document.title,
                markdown=document.markdown,
                content_hash=digest,
                version=version,
                fetched_at=datetime.now(UTC).isoformat(timespec="seconds"),
            )
        )
        log.info("[%d/%d] stored %s", number, len(selected), url)

    listed = {ref.source_url for ref in refs} - report.skipped.keys()
    missing = sorted(known.keys() - listed)
    if len(missing) > len(known) / 2:
        report.removal_skipped = len(missing)  # more likely a broken index than a real purge
    else:
        for url in missing:
            store.delete(config.app, url)
        report.removed = missing
    return report


async def fetch_version(client: PoliteClient, config: AppConfig) -> str:
    if config.version_url is None or config.version_pattern is None:
        return "unversioned"
    match = re.search(config.version_pattern, (await client.get(config.version_url)).text)
    if match is None:
        raise FetchError(f"no version found at {config.version_url}")
    return match.group(1)


async def fetch_document(
    client: PoliteClient, ref: PageRef, render: Renderer | None
) -> extract.Document:
    response = await client.get(ref.fetch_url)
    if response.content_type in MARKDOWN_TYPES:
        return extract.from_markdown(response.text)
    if response.content_type != "text/html":
        raise extract.ExtractError(f"unsupported content type {response.content_type!r}")
    try:
        return extract.from_html(response.text, ref.source_url)
    except extract.ExtractError:
        if render is None:
            raise
    # The static HTML had no content, so the page probably builds itself with JavaScript.
    await client.wait_turn()
    return extract.from_html(await render(response.url), ref.source_url)
