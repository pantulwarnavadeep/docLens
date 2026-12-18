"""Command line entry point."""

import argparse
import asyncio
import io
import logging
import os
import random
import statistics
import sys
import textwrap
from pathlib import Path

import httpx

from doclens.actions.manifest import (
    build_manifest,
    dedupe,
    latest_version,
    summarize,
    write_outputs,
)
from doclens.actions.run import extract_pages
from doclens.apps import APPS
from doclens.ingest.chunk import CHUNKER_VERSION, MAX_TOKENS, MIN_TOKENS, chunk_page
from doclens.ingest.crawl import CrawlReport, crawl
from doclens.ingest.fetch import FetchError, PoliteClient
from doclens.ingest.render import browser_renderer
from doclens.ingest.tokens import TokenCounter, bge_m3_counter
from doclens.schemas import Chunk
from doclens.storage.actions import ActionStore
from doclens.storage.pages import Page, PageStore

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = REPO_ROOT / "data"
DEFAULT_APP = "claude-code"


def load_env_file(path: Path) -> None:
    """Read KEY=value lines from a git-ignored .env file.

    Variables already set win, and empty values are skipped, so a blank
    ANTHROPIC_API_KEY= line does not hide an `ant auth login` sign-in.
    """
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("\"'")
        if sep and key and value and not key.startswith("#"):
            os.environ.setdefault(key, value)


def main() -> int:
    load_env_file(REPO_ROOT / ".env")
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

    actions_parser = commands.add_parser("actions", help="extract UI action maps with Claude")
    actions_parser.add_argument("app", choices=sorted(APPS))
    actions_parser.add_argument("--sample", type=int, help="extract N random pages only")
    actions_parser.add_argument("--seed", type=int, default=1, help="random seed for --sample")
    actions_parser.add_argument("--redo", action="store_true", help="extract unchanged pages again")
    actions_parser.add_argument("--concurrency", type=int, default=4)
    actions_parser.add_argument("--effort", choices=EFFORTS, default="medium")
    actions_parser.add_argument(
        "--spot-check", type=int, default=10, help="random actions to list for review"
    )

    manifest_parser = commands.add_parser(
        "manifest", help="write manifest.json and the deduplicated ui_actions.json"
    )
    manifest_parser.add_argument("app", choices=sorted(APPS))
    manifest_parser.add_argument("--effort", choices=EFFORTS, default="low")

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
        if args.command == "actions":
            return asyncio.run(_actions(args, store))
        if args.command == "manifest":
            return asyncio.run(_manifest(args, store))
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
    from doclens.retrieval.bge import BgeM3Embedder
    from doclens.retrieval.index import ChunkIndex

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
    from doclens.retrieval.bge import BgeReranker
    from doclens.retrieval.retriever import Retriever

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


EFFORTS = ("low", "medium", "high", "xhigh", "max")


async def _actions(args: argparse.Namespace, store: PageStore) -> int:
    from doclens.llm.claude import ClaudeJson, cost

    all_pages = store.pages(args.app)
    if not all_pages:
        print(f"no pages stored for {args.app}; run: doclens crawl {args.app}", file=sys.stderr)
        return 1
    rng = random.Random(args.seed)
    pages = rng.sample(all_pages, min(args.sample, len(all_pages))) if args.sample else all_pages
    generator = ClaudeJson(effort=args.effort)
    actions_store = ActionStore(args.data_dir / "doclens.sqlite")
    try:
        report = await extract_pages(
            pages,
            actions_store,
            generator,
            all_pages=all_pages,
            concurrency=args.concurrency,
            redo=args.redo,
        )
    finally:
        actions_store.close()

    results = report.results
    valid = [result for result in results if result.valid]
    print(f"extracted  {len(results)} pages ({len(report.unchanged)} unchanged, skipped)")
    if results:
        print(f"valid      {len(valid)}/{len(results)} ({len(valid) / len(results):.0%})")
    print(f"retried    {sum(part.attempts > 1 for r in results for part in r.parts)} parts")
    print(f"actions    {sum(len(result.actions) for result in results)}")
    for result in results:
        if not result.valid:
            print(f"rejected   {result.source_url}")
            for error in result.errors[:3]:
                print(f"           {error}")
    for url, error in report.errored.items():
        print(f"error      {url}: {error}")
    usage = report.usage
    price = cost(generator.model, usage)
    print(
        f"tokens     in {usage.input_tokens}, out {usage.output_tokens}, "
        f"cache write {usage.cache_write_tokens}, cache read {usage.cache_read_tokens}"
    )
    if price is not None:
        print(f"cost       ${price:.2f}")

    extracted = [action for result in results for action in result.actions]
    if extracted and args.spot_check:
        print(f"\nspot check: {min(args.spot_check, len(extracted))} random actions")
        for action in rng.sample(extracted, min(args.spot_check, len(extracted))):
            print(f"\n* {action.task}\n  {action.source_url}")
            for number, step in enumerate(action.steps, 1):
                details = [
                    f"path {' > '.join(step.menu_path)}" if step.menu_path else "",
                    f"keys {step.shortcut}" if step.shortcut else "",
                    step.element_type.value,
                ]
                line = f"{number}. {step.label} [{', '.join(d for d in details if d)}]"
                print(textwrap.indent(textwrap.fill(line, 96), "    "))
    return 1 if report.errored else 0


async def _manifest(args: argparse.Namespace, store: PageStore) -> int:
    from doclens.llm.claude import ClaudeJson

    pages = store.pages(args.app)
    if not pages:
        print(f"no pages stored for {args.app}; run: doclens crawl {args.app}", file=sys.stderr)
        return 1
    actions_store = ActionStore(args.data_dir / "doclens.sqlite")
    try:
        maps = actions_store.maps(args.app)
    finally:
        actions_store.close()
    current = {page.source_url: page.content_hash for page in pages}
    fresh = [m for m in maps.values() if current.get(m.source_url) == m.content_hash]
    actions = dedupe(action for page_map in fresh for action in page_map.actions)
    summary = await summarize(pages, ClaudeJson(effort=args.effort))
    manifest = build_manifest(APPS[args.app], pages, latest_version(pages), summary)
    directory = args.data_dir / "apps" / args.app
    write_outputs(directory, manifest, actions)
    total = sum(len(m.actions) for m in fresh)
    print(f"pages      {len(pages)} ({len(fresh)} with a current action map)")
    print(f"actions    {len(actions)} after removing {total - len(actions)} duplicates")
    print(f"version    {manifest.version}")
    print(f"summary    {manifest.summary}")
    print(f"wrote      {directory / 'manifest.json'}")
    print(f"           {directory / 'ui_actions.json'}")
    return 0
