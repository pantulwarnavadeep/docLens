"""Render JavaScript-built pages with Crawl4AI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from doclens.apps.claude_code.crawl import Renderer
from doclens.apps.claude_code.fetch import USER_AGENT, FetchError


@asynccontextmanager
async def browser_renderer() -> AsyncIterator[Renderer]:
    """Yield a renderer. The browser starts on first use, since most sites never need it."""
    crawler = None

    async def render(url: str) -> str:
        nonlocal crawler
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

        if crawler is None:
            crawler = AsyncWebCrawler(
                config=BrowserConfig(headless=True, user_agent=USER_AGENT, verbose=False)
            )
            await crawler.start()
        result = await crawler.arun(
            url=url,
            config=CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS, wait_until="networkidle", verbose=False
            ),
        )
        if not result.success:
            raise FetchError(f"render failed: {url}: {result.error_message}")
        return result.html

    try:
        yield render
    finally:
        if crawler is not None:
            await crawler.close()
