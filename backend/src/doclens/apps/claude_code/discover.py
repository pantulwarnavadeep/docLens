"""Find documentation URLs: llms.txt, then the sitemap, then nav links."""

import logging
import re
from collections import deque
from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin

import lxml.etree
import lxml.html

from doclens.apps.claude_code.config import AppConfig
from doclens.apps.claude_code.fetch import FetchError, PoliteClient

log = logging.getLogger(__name__)

MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")
MAX_NAV_PAGES = 1000


@dataclass(frozen=True)
class PageRef:
    source_url: str
    """The page a reader would open, used for citations."""
    fetch_url: str
    """What to download, which may be the page's Markdown version."""


async def discover(client: PoliteClient, config: AppConfig) -> tuple[str, list[PageRef]]:
    """Return the method that worked and the pages it found."""
    methods = (
        ("llms.txt", config.llms_txt_url, _from_llms_txt),
        ("sitemap", config.sitemap_url, _from_sitemap),
        ("nav links", config.root_url, _from_nav_links),
    )
    for name, url, method in methods:
        if url is None:
            continue
        try:
            urls = await method(client, url, config)
        except FetchError as error:
            log.warning("%s discovery failed: %s", name, error)
            continue
        if pages := _to_pages(urls, config):
            return name, pages
        log.warning("%s discovery found no pages", name)
    raise FetchError(f"no documentation pages found for {config.app}")


def _to_pages(urls: list[str], config: AppConfig) -> list[PageRef]:
    pages: dict[str, PageRef] = {}
    for url in urls:
        url = urldefrag(url).url
        source = url.removesuffix(".md").rstrip("/")
        if url.startswith(config.url_prefix) and source not in config.skip_urls:
            pages.setdefault(source, PageRef(source_url=source, fetch_url=url))
    return list(pages.values())


async def _from_llms_txt(client: PoliteClient, url: str, config: AppConfig) -> list[str]:
    return MARKDOWN_LINK.findall((await client.get(url)).text)


async def _from_sitemap(client: PoliteClient, url: str, config: AppConfig) -> list[str]:
    found: list[str] = []
    queue, seen = deque([url]), {url}
    while queue:
        content = (await client.get(queue.popleft())).content
        # The sitemap is untrusted input: no entity expansion, no network access.
        parser = lxml.etree.XMLParser(resolve_entities=False, no_network=True)
        try:
            root = lxml.etree.fromstring(content, parser)
        except lxml.etree.XMLSyntaxError as error:
            raise FetchError(f"invalid sitemap XML: {url}") from error
        locations = [text.strip() for text in root.xpath("/*/*/*[local-name()='loc']/text()")]
        if lxml.etree.QName(root).localname != "sitemapindex":
            found += locations
            continue
        for location in locations:
            if location not in seen:
                seen.add(location)
                queue.append(location)
    return found


async def _from_nav_links(client: PoliteClient, url: str, config: AppConfig) -> list[str]:
    found: list[str] = []
    queue, seen = deque([url]), {url}
    while queue and len(found) < MAX_NAV_PAGES:
        current = queue.popleft()
        try:
            page = await client.get(current)
        except FetchError as error:
            log.warning("skipping %s", error)
            continue
        if page.content_type != "text/html" or not page.text.strip():
            continue
        found.append(current)
        for href in lxml.html.fromstring(page.content).xpath("//a/@href"):
            link = urldefrag(urljoin(page.url, href)).url.rstrip("/")
            if link.startswith(config.url_prefix) and link not in seen:
                seen.add(link)
                queue.append(link)
    return found
