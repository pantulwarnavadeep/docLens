"""The products DocLens can learn."""

from pydantic import BaseModel, ConfigDict


class AppConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    app: str
    domains: tuple[str, ...]
    """Hosts pages may be fetched from. Redirects elsewhere are rejected."""
    root_url: str
    """Where nav-link discovery starts."""
    url_prefix: str
    """Only pages under this URL are ingested."""
    llms_txt_url: str | None = None
    sitemap_url: str | None = None
    skip_urls: frozenset[str] = frozenset()
    version_url: str | None = None
    version_pattern: str | None = None
    """Regex whose first group is the product version on `version_url`."""


CLAUDE_CODE = AppConfig(
    app="claude-code",
    domains=("code.claude.com",),
    root_url="https://code.claude.com/docs/en/overview",
    url_prefix="https://code.claude.com/docs/en/",
    llms_txt_url="https://code.claude.com/docs/llms.txt",
    sitemap_url="https://code.claude.com/docs/sitemap.xml",
    # 1.7 MB of release notes, much of it describing superseded behaviour.
    skip_urls=frozenset({"https://code.claude.com/docs/en/changelog"}),
    version_url="https://code.claude.com/docs/en/changelog.md",
    version_pattern=r"(?m)^\*\*(\d+\.\d+\.\d+)\*\*\s*$",
)

APPS = {config.app: config for config in (CLAUDE_CODE,)}
