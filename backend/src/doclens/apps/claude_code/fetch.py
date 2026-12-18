"""HTTP client that obeys robots.txt and a rate limit."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from protego import Protego

USER_AGENT = "DocLens/0.1"
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_RETRY_WAIT = 60.0
MAX_REDIRECTS = 5


class FetchError(Exception):
    """A page could not be fetched."""


class NotAllowedError(FetchError):
    """robots.txt or the domain allowlist forbids the URL."""


@dataclass(frozen=True)
class Response:
    url: str
    content_type: str
    text: str
    content: bytes


class PoliteClient:
    def __init__(
        self,
        client: httpx.AsyncClient,
        domains: tuple[str, ...],
        delay: float = 1.0,
        max_attempts: int = 4,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._domains = domains
        self._delay = delay
        self._max_attempts = max_attempts
        self._sleep = sleep
        self._robots: dict[str, Protego] = {}
        self._last_request = float("-inf")

    async def get(self, url: str) -> Response:
        """Fetch a URL, following redirects that stay allowed. Raises FetchError."""
        for _ in range(MAX_REDIRECTS + 1):
            await self.check_allowed(url)
            response = await self._request(url)
            if not response.has_redirect_location:
                break
            url = str(response.url.join(response.headers["location"]))
        else:
            raise FetchError(f"too many redirects: {url}")
        if response.status_code != 200:
            raise FetchError(f"HTTP {response.status_code}: {url}")
        return Response(
            url=url,
            content_type=response.headers.get("content-type", "").split(";")[0].strip().lower(),
            text=response.text,
            content=response.content,
        )

    async def check_allowed(self, url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in self._domains:
            raise NotAllowedError(f"outside the allowed domains: {url}")
        if parts.netloc not in self._robots:
            self._robots[parts.netloc] = await self._load_robots(parts.netloc)
        if not self._robots[parts.netloc].can_fetch(url, USER_AGENT):
            raise NotAllowedError(f"disallowed by robots.txt: {url}")

    async def wait_turn(self) -> None:
        """Wait until the rate limit allows another request."""
        wait = self._last_request + self._delay - time.monotonic()
        if wait > 0:
            await self._sleep(wait)
        self._last_request = time.monotonic()

    async def _load_robots(self, host: str) -> Protego:
        url = f"https://{host}/robots.txt"
        response = await self._request(url, follow_redirects=True)
        if response.status_code == 200:
            robots = Protego.parse(response.text)
        elif 400 <= response.status_code < 500:
            robots = Protego.parse("")  # RFC 9309: no robots.txt means no restrictions
        else:
            raise FetchError(f"cannot read robots.txt (HTTP {response.status_code}): {url}")
        self._delay = max(self._delay, robots.crawl_delay(USER_AGENT) or 0)
        return robots

    async def _request(self, url: str, follow_redirects: bool = False) -> httpx.Response:
        for attempt in range(1, self._max_attempts + 1):
            await self.wait_turn()
            backoff = 2.0**attempt
            try:
                response = await self._client.get(
                    url, headers={"User-Agent": USER_AGENT}, follow_redirects=follow_redirects
                )
            except httpx.TransportError as error:
                if attempt == self._max_attempts:
                    raise FetchError(f"{type(error).__name__}: {url}") from error
            else:
                if response.status_code not in RETRY_STATUSES or attempt == self._max_attempts:
                    return response
                retry_after = response.headers.get("retry-after", "")
                if retry_after.isdigit():
                    backoff = float(retry_after)
            await self._sleep(min(backoff, MAX_RETRY_WAIT))
        raise AssertionError("unreachable")
