"""Command line entry point."""

import argparse
import asyncio
import io
import logging
import os
import statistics
import sys
from pathlib import Path

import httpx

from doclens.apps import APPS
from doclens.apps.claude_code.crawl import CrawlReport, crawl
from doclens.apps.claude_code.fetch import FetchError, PoliteClient
from doclens.apps.claude_code.render import browser_renderer
from doclens.core.ingest.chunk import CHUNKER_VERSION, MAX_TOKENS, MIN_TOKENS, chunk_page
from doclens.core.interfaces import TokenCounter
from doclens.core.schemas import Chunk
from doclens.core.storage.pages import Page, PageStore
from doclens.providers.local.tokens import bge_m3_counter

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
DEFAULT_APP = "claude-code"


def main() -> int:
    parser = argparse.ArgumentParser(prog="doclens")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    commands = parser.add_subparsers(dest="command", required=True)

    crawl_parser = commands.add_parser("crawl", help="download an app's docs")
    crawl_parser.add_argument("app", choices=sorted(APPS))
    crawl_parser.add_argument("--limit", type=int, help="fetch only the first N pages")
    crawl_parser.add_argument("--delay", type=float, default=1.0, help="seconds between requests")

    chunks_parser = commands.add_parser("chunks", help="chunk stored pages and report sizes")
    chunks_parser.add_argument("app", choices=sorted(APPS))

    index_parser = commands.add_parser("index", help="embed stored pages into Qdrant")
    index_parser.add_argument("app", choices=sorted(APPS))

    ask_parser = commands.add_parser("ask", help="show the doc chunks that best answer a question")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--app", choices=sorted(APPS), default=DEFAULT_APP)
    ask_parser.add_argument("--top", type=int, default=6)
    ask_parser.add_argument("--candidates", type=int, default=30)

    args = parser.parse_args()
    # Docs contain characters such as "→" that a Windows code page cannot encode.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(message)s", stream=sys.stderr)
    logging.getLogger("doclens").setLevel(logging.INFO)

    store = PageStore(args.data_dir / "doclens.sqlite")
    try:
        if args.command == "crawl":
            report = asyncio.run(_crawl(args.app, store, args.limit, args.delay))
            _print_report(report)
            return 1 if report.failed else 0
        if args.command == "index":
            return _index(args.app, store, args.data_dir)
        if args.command == "ask":
            return _ask(args, args.data_dir)
        return _chunks(args.app, store, args.data_dir)
    except FetchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        store.close()


async def _crawl(app: str, store: PageStore, limit: int | None, delay: float) -> CrawlReport:
    config = APPS[app]
    async with httpx.AsyncClient(timeout=30) as http, browser_renderer() as render:
        return await crawl(config, PoliteClient(http, config.domains, delay), store, render, limit)


def _print_report(report: CrawlReport) -> None:
    print(f"found via  {report.method}")
    print(f"version    {report.version}")
    for name in ("added", "changed", "unchanged", "removed", "skipped", "failed"):
        print(f"{name:<10} {len(getattr(report, name))}")
    for url, reason in (report.skipped | report.failed).items():
        print(f"  {url}: {reason}")
    if report.removal_skipped:
        print(f"kept {report.removal_skipped} pages that vanished from the index all at once")


def _chunks(app: str, store: PageStore, data_dir: Path) -> int:
    pages = store.pages(app)
    if not pages:
        print(f"no pages stored for {app}; run: doclens crawl {app}", file=sys.stderr)
        return 1
    count_tokens = bge_m3_counter(data_dir / "models")
    sizes: list[int] = []
    short_pages = 0
    for page in pages:
        chunks = _chunk(page, count_tokens)
        page_sizes = [count_tokens(chunk.text) for chunk in chunks]
        short_pages += len(page_sizes) == 1 and page_sizes[0] < MIN_TOKENS
        sizes += page_sizes
    print(f"pages      {len(pages)}")
    print(f"chunks     {len(sizes)}")
    print(f"tokens     min {min(sizes)}, median {statistics.median(sizes):.0f}, max {max(sizes)}")
    print(f"under {MIN_TOKENS}  {sum(s < MIN_TOKENS for s in sizes)} ({short_pages} whole pages)")
    print(f"over {MAX_TOKENS}   {sum(s > MAX_TOKENS for s in sizes)}")
    return 0


def _chunk(page: Page, count_tokens: TokenCounter) -> list[Chunk]:
    return chunk_page(
        page.markdown,
        app=page.app,
        version=page.version,
        source_url=page.source_url,
        content_hash=page.content_hash,
        count_tokens=count_tokens,
    )


def _qdrant():
    from qdrant_client import QdrantClient

    return QdrantClient(url=os.environ.get("QDRANT_URL", "http://127.0.0.1:6333"))


def _chunk_index(data_dir: Path):
    from doclens.core.retrieval.index import ChunkIndex
    from doclens.providers.local.bge import BgeM3Embedder

    embedder = BgeM3Embedder(data_dir / "models")
    return ChunkIndex(_qdrant(), embedder, f"{embedder.name}|chunker-{CHUNKER_VERSION}")


def _index(app: str, store: PageStore, data_dir: Path) -> int:
    pages = store.pages(app)
    if not pages:
        print(f"no pages stored for {app}; run: doclens crawl {app}", file=sys.stderr)
        return 1
    count_tokens = bge_m3_counter(data_dir / "models")
    report = _chunk_index(data_dir).sync(app, pages, lambda page: _chunk(page, count_tokens))
    for name in ("added", "updated", "unchanged", "removed"):
        print(f"{name:<10} {len(getattr(report, name))}")
    print(f"chunks     {report.chunks_written} embedded")
    return 0


def _ask(args: argparse.Namespace, data_dir: Path) -> int:
    from doclens.core.retrieval.retriever import Retriever
    from doclens.providers.local.bge import BgeReranker

    retriever = Retriever(_chunk_index(data_dir), BgeReranker(data_dir / "models"))
    ranked = retriever.retrieve(args.app, args.question, args.candidates, args.top)
    if not ranked:
        print(f"nothing indexed for {args.app}; run: doclens index {args.app}", file=sys.stderr)
        return 1
    for position, item in enumerate(ranked, 1):
        chunk = item.chunk
        body = chunk.text.split("\n\n", 1)[-1]
        preview = " ".join(body.split())[:160]
        print(f"{position}. score {item.rerank_score:.3f}  (hybrid rank {item.hybrid_rank})")
        print(f"   {' > '.join(chunk.breadcrumb)}")
        print(f"   {chunk.source_url}")
        print(f"   {preview}")
    return 0
