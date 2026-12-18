"""Crawl behaviour against an in-memory site. No network."""

import httpx
import pytest

from doclens.apps.claude_code.config import AppConfig
from doclens.apps.claude_code.crawl import crawl
from doclens.apps.claude_code.discover import discover
from doclens.apps.claude_code.fetch import FetchError, NotAllowedError, PoliteClient
from doclens.core.ingest.hashing import content_hash
from doclens.core.storage.pages import PageStore

BASE = "https://docs.test"
CONFIG = AppConfig(
    app="demo",
    domains=("docs.test",),
    root_url=f"{BASE}/en/home",
    url_prefix=f"{BASE}/en/",
    llms_txt_url=f"{BASE}/llms.txt",
    sitemap_url=f"{BASE}/sitemap.xml",
    skip_urls=frozenset({f"{BASE}/en/changelog"}),
    version_url=f"{BASE}/en/changelog.md",
    version_pattern=r"(?m)^\*\*([\d.]+)\*\*$",
)
PROSE = "Enough ordinary prose for the extractor to treat this as the main content. " * 5


class Site:
    """Maps paths to (status, content type, body, headers)."""

    def __init__(self):
        self.routes = {}
        self.requests = []
        self.sleeps = []
        self.markdown("/en/changelog.md", "# Changelog\n\n**2.0.1**\n\n**2.0.0**\n")

    def add(self, path, body, content_type="text/html", status=200, headers=None):
        self.routes[path] = (status, content_type, body, headers or {})

    def markdown(self, path, body):
        self.add(path, body, "text/markdown; charset=utf-8")

    def index(self, *names):
        links = "\n".join(f"- [{n}]({BASE}/en/{n}.md): about {n}" for n in names)
        self.add("/llms.txt", f"# Docs\n\n{links}\n- [Log]({BASE}/en/changelog.md)\n", "text/plain")

    def handle(self, request):
        self.requests.append(request.url.path)
        status, content_type, body, headers = self.routes.get(
            request.url.path, (404, "text/plain", "missing", {})
        )
        return httpx.Response(
            status, headers={"content-type": content_type, **headers}, content=body.encode()
        )

    def client(self, delay=0.0):
        async def sleep(seconds):
            self.sleeps.append(seconds)

        http = httpx.AsyncClient(transport=httpx.MockTransport(self.handle))
        return PoliteClient(http, CONFIG.domains, delay=delay, sleep=sleep)


@pytest.fixture
def site():
    return Site()


@pytest.fixture
def store():
    store = PageStore(":memory:")
    yield store
    store.close()


# Hash diffing


def test_hash_ignores_trailing_whitespace_only():
    assert content_hash("# A\n\ntext  \n\n") == content_hash("# A\n\ntext")
    assert content_hash("# A\n\ntext") != content_hash("# A\n\nText")
    assert content_hash("a\n  b") != content_hash("a\nb")


async def test_recrawl_updates_only_changed_pages(site, store):
    site.index("same", "edited", "gone")
    for name in ("same", "edited", "gone"):
        site.markdown(f"/en/{name}.md", f"# {name}\n\nfirst\n")
    first = await crawl(CONFIG, site.client(), store)
    assert len(first.added) == 3 and first.version == "2.0.1"
    before = {page.source_url: page for page in store.pages("demo")}

    site.index("same", "edited", "new")
    site.markdown("/en/changelog.md", "# Changelog\n\n**2.0.2**\n")
    site.markdown("/en/edited.md", "# edited\n\nsecond\n")
    site.markdown("/en/new.md", "# new\n\nfirst\n")
    second = await crawl(CONFIG, site.client(), store)

    assert second.added == [f"{BASE}/en/new"]
    assert second.changed == [f"{BASE}/en/edited"]
    assert second.unchanged == [f"{BASE}/en/same"]
    assert second.removed == [f"{BASE}/en/gone"]
    after = {page.source_url: page for page in store.pages("demo")}
    assert after[f"{BASE}/en/same"] == before[f"{BASE}/en/same"]
    assert after[f"{BASE}/en/edited"].version == "2.0.2"
    assert f"{BASE}/en/gone" not in after


async def test_failed_page_keeps_its_stored_copy(site, store):
    site.index("a", "b")
    site.markdown("/en/a.md", "# a\n\ntext\n")
    site.markdown("/en/b.md", "# b\n\ntext\n")
    await crawl(CONFIG, site.client(), store)
    site.add("/en/a.md", "oops", status=500)
    report = await crawl(CONFIG, site.client(), store)
    assert list(report.failed) == [f"{BASE}/en/a"]
    assert len(store.pages("demo")) == 2


async def test_page_that_moved_off_site_is_skipped_and_removed(site, store):
    site.index("a", "b", "c")
    for name in "abc":
        site.markdown(f"/en/{name}.md", f"# {name}\n\ntext\n")
    await crawl(CONFIG, site.client(), store)
    site.add("/en/a.md", "", status=302, headers={"location": "https://elsewhere.test/a"})
    report = await crawl(CONFIG, site.client(), store)
    assert list(report.skipped) == report.removed == [f"{BASE}/en/a"]
    assert report.failed == {}


async def test_shrunken_index_does_not_wipe_the_store(site, store):
    site.index("a", "b", "c")
    for name in "abc":
        site.markdown(f"/en/{name}.md", f"# {name}\n\ntext\n")
    await crawl(CONFIG, site.client(), store)
    site.index("a")
    report = await crawl(CONFIG, site.client(), store)
    assert report.removed == [] and report.removal_skipped == 2
    assert len(store.pages("demo")) == 3


async def test_limit_does_not_remove_other_pages(site, store):
    site.index("a", "b")
    site.markdown("/en/a.md", "# a\n\ntext\n")
    site.markdown("/en/b.md", "# b\n\ntext\n")
    await crawl(CONFIG, site.client(), store)
    report = await crawl(CONFIG, site.client(), store, limit=1)
    assert report.removed == [] and len(store.pages("demo")) == 2


async def test_page_without_static_content_is_rendered(site, store):
    site.add("/llms.txt", f"[App]({BASE}/en/app)", "text/plain")
    site.add("/en/app", "<html><title>App</title><body><div id='root'></div></body></html>")
    rendered = []

    async def render(url):
        rendered.append(url)
        return f"<html><body><main><h1>App</h1><p>{PROSE}</p></main></body></html>"

    report = await crawl(CONFIG, site.client(), store, render)
    assert rendered == [f"{BASE}/en/app"] and len(report.added) == 1


# Discovery


async def test_llms_txt_comes_first_and_cites_the_readable_page(site):
    site.index("a")
    method, [page] = await discover(site.client(), CONFIG)
    assert method == "llms.txt"
    assert (page.source_url, page.fetch_url) == (f"{BASE}/en/a", f"{BASE}/en/a.md")


async def test_sitemap_index_is_the_second_choice(site):
    ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    site.add(
        "/sitemap.xml",
        f"<sitemapindex {ns}><sitemap><loc>{BASE}/s1.xml</loc></sitemap></sitemapindex>",
        "text/xml",
    )
    site.add(
        "/s1.xml",
        f"<urlset {ns}><url><loc>{BASE}/en/a</loc></url><url><loc>{BASE}/de/a</loc></url></urlset>",
        "text/xml",
    )
    method, pages = await discover(site.client(), CONFIG)
    assert method == "sitemap"
    assert [page.source_url for page in pages] == [f"{BASE}/en/a"]


async def test_nav_links_are_the_last_resort(site):
    site.add("/en/home", "<a href='a#top'>A</a><a href='https://evil.test/en/x'>X</a>")
    site.add("/en/a", "<a href='/en/home'>Home</a><a href='/en/b'>B</a>")
    site.add("/en/b", "<p>end</p>")
    method, pages = await discover(site.client(), CONFIG)
    assert method == "nav links"
    assert [page.source_url for page in pages] == [f"{BASE}/en/{n}" for n in ("home", "a", "b")]


# Politeness


async def test_robots_txt_is_obeyed(site):
    site.add("/robots.txt", "User-agent: *\nDisallow: /en/private*\n", "text/plain")
    site.markdown("/en/private-page", "# secret\n\ntext")
    with pytest.raises(NotAllowedError):
        await site.client().get(f"{BASE}/en/private-page")
    assert site.requests == ["/robots.txt"]


async def test_unreadable_robots_txt_blocks_the_crawl(site):
    site.add("/robots.txt", "", status=503)
    with pytest.raises(FetchError, match=r"robots\.txt"):
        await site.client().get(f"{BASE}/en/a")


@pytest.mark.parametrize("url", ["https://evil.test/en/a", "http://docs.test/en/a"])
async def test_other_hosts_and_plain_http_are_refused(site, url):
    with pytest.raises(NotAllowedError):
        await site.client().get(url)
    assert site.requests == []


async def test_redirect_off_site_is_refused(site):
    site.add("/en/a", "", status=302, headers={"location": "https://evil.test/"})
    with pytest.raises(NotAllowedError):
        await site.client().get(f"{BASE}/en/a")


async def test_requests_are_spaced_by_the_crawl_delay(site):
    site.add("/robots.txt", "User-agent: *\nCrawl-delay: 5\n", "text/plain")
    site.markdown("/en/a", "# a")
    client = site.client(delay=1.0)
    await client.get(f"{BASE}/en/a")
    await client.get(f"{BASE}/en/a")
    assert len(site.sleeps) == 2
    assert all(4.5 < seconds <= 5 for seconds in site.sleeps)


async def test_retry_waits_as_long_as_the_server_asks(site):
    site.add("/en/a", "slow down", status=429, headers={"retry-after": "7"})
    with pytest.raises(FetchError, match="429"):
        await site.client().get(f"{BASE}/en/a")
    assert site.sleeps == [7.0, 7.0, 7.0]
