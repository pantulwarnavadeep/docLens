"""Command line entry point."""

import argparse
import asyncio
import io
import logging
import os
import statistics
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx

from doclens.apps import APPS, LOCAL_APPS, WEB_APPS
from doclens.apps.claude_code.crawl import CrawlReport, crawl
from doclens.apps.claude_code.fetch import FetchError, PoliteClient
from doclens.apps.claude_code.render import browser_renderer
from doclens.core.ingest.chunk import CHUNKER_VERSION, MAX_TOKENS, MIN_TOKENS, chunk_page
from doclens.core.ingest.sync import SyncReport, sync_pages
from doclens.core.interfaces import TokenCounter
from doclens.core.registry.coverage import coverage
from doclens.core.registry.live import summary, verify_url
from doclens.core.registry.report import render, with_docs_refs, write_json
from doclens.core.schemas import Chunk
from doclens.core.storage.pages import Page, PageStore
from doclens.providers.local.tokens import bge_m3_counter

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = REPO_ROOT / "data"
DEFAULT_APP = "fablecut"
APP_TITLES = {
    "fablecut": "FableCut, a browser video editor",
    "claude-code": "Claude Code, Anthropic's coding assistant",
}
EVALS_DIR = REPO_ROOT / "evals"
RECALL_FLOOR = 0.85
SERVE_PORT = 8765
EXTENSION_BUILD = REPO_ROOT / "extension" / ".output" / "chrome-mv3"
TOKEN_FILE = "serve-token"
QUOTA_WAIT_S = 6 * 3600.0
"""With --wait-quota: the longest single wait a provider may ask for."""
OUTAGE_WAIT_S = 300.0
OUTAGE_TRIES = 36
"""Below this recall@6 the plan says stop and report before tuning answers."""


def load_env_file(path: Path) -> None:
    """Read KEY=value lines from a git-ignored .env file.

    Variables already set win, and empty values are skipped, so a blank
    `KEY=` line does not hide a value set some other way. Values are never logged.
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

    crawl_parser = commands.add_parser("crawl", help="download a web app's docs")
    crawl_parser.add_argument("app", choices=sorted(WEB_APPS))
    crawl_parser.add_argument("--limit", type=int, help="fetch only the first N pages")
    crawl_parser.add_argument("--delay", type=float, default=1.0, help="seconds between requests")

    ingest_parser = commands.add_parser("ingest", help="read an app's docs from a local repo")
    ingest_parser.add_argument("app", choices=sorted(LOCAL_APPS))
    ingest_parser.add_argument("--repo", type=Path, help="the repo's root folder")

    registry_parser = commands.add_parser(
        "registry", help="build the expected-UI registry and its coverage report"
    )
    with_registry = sorted(name for name, app in LOCAL_APPS.items() if app.registry)
    registry_parser.add_argument("app", choices=with_registry)
    registry_parser.add_argument("--repo", type=Path, help="the repo's root folder")
    registry_parser.add_argument(
        "--verify", action="store_true", help="also check the entries in the running app"
    )
    registry_parser.add_argument("--port", type=int, help="port for the app during --verify")

    chunks_parser = commands.add_parser("chunks", help="chunk stored pages and report sizes")
    chunks_parser.add_argument("app", choices=sorted(APPS))

    index_parser = commands.add_parser("index", help="embed stored pages into Qdrant")
    index_parser.add_argument("app", choices=sorted(APPS))

    ask_parser = commands.add_parser("ask", help="show the doc chunks that best answer a question")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--app", choices=sorted(APPS), default=DEFAULT_APP)
    ask_parser.add_argument("--top", type=int, default=6)
    ask_parser.add_argument(
        "--candidates", type=int, help="chunks the reranker scores (default 60)"
    )
    ask_parser.add_argument(
        "--area", action="append", default=[], help="only this UI area (repeat for several)"
    )
    ask_parser.add_argument(
        "--audience",
        action="append",
        default=[],
        choices=["user", "agent"],
        help="only docs written for this audience",
    )
    ask_parser.add_argument(
        "--version",
        action="append",
        default=[],
        dest="versions",
        help="only content that first appeared in this version",
    )
    ask_parser.add_argument(
        "--agent-weight", type=float, help="score weight for agent docs (default 0.85)"
    )

    answer_parser = commands.add_parser("answer", help="answer a question from the docs")
    answer_parser.add_argument("question")
    answer_parser.add_argument("--app", choices=sorted(APPS), default=DEFAULT_APP)
    _model_args(answer_parser)

    guided = sorted(name for name, app in LOCAL_APPS.items() if app.registry)
    guide_parser = commands.add_parser(
        "guide", help="answer a question with steps that point at the app's controls"
    )
    guide_parser.add_argument("question")
    guide_parser.add_argument("--app", choices=guided, default=DEFAULT_APP)
    guide_parser.add_argument(
        "--no-recipes", action="store_true", help="always ask the model, even when a recipe fits"
    )
    _model_args(guide_parser)

    serve_parser = commands.add_parser(
        "serve", help="run the local API for the browser extension (127.0.0.1 only)"
    )
    serve_parser.add_argument("--app", choices=guided, default=DEFAULT_APP)
    serve_parser.add_argument("--port", type=int, default=SERVE_PORT)
    serve_parser.add_argument(
        "--origin",
        action="append",
        default=[],
        help="allowed extension origin, e.g. chrome-extension://<id> (default: any extension)",
    )
    serve_parser.add_argument(
        "--show-token", action="store_true", help="print the API token and exit"
    )
    serve_parser.add_argument(
        "--no-recipes", action="store_true", help="always ask the model, even when a recipe fits"
    )
    _model_args(serve_parser)

    guide_eval_parser = commands.add_parser(
        "guide-eval", help="run the scripted guide tasks in the live app with the extension"
    )
    guide_eval_parser.add_argument("app", choices=guided)
    guide_eval_parser.add_argument("--tasks", type=Path, help="default: evals/<app>/guide.toml")
    guide_eval_parser.add_argument(
        "--plans", type=Path, help="reuse plans saved by an earlier run (no model calls)"
    )
    guide_eval_parser.add_argument(
        "--resume",
        type=Path,
        help="plans file of a run that stopped: plan only the tasks it lacks, then grade all"
        " (needs --model)",
    )
    guide_eval_parser.add_argument(
        "--replan", nargs="+", default=[], help="with --resume: task ids to plan again"
    )
    guide_eval_parser.add_argument(
        "--wait-quota",
        action="store_true",
        help="wait for a spent daily quota or an outage instead of stopping (can take hours)",
    )
    guide_eval_parser.add_argument(
        "--oracle",
        action="store_true",
        help="use each task's expected controls as the plan: tests the extension, no model",
    )
    guide_eval_parser.add_argument("--extension", type=Path, default=EXTENSION_BUILD)
    guide_eval_parser.add_argument("--repo", type=Path, help="the app repo's root folder")
    guide_eval_parser.add_argument("--port", type=int, help="port for the app")
    guide_eval_parser.add_argument("--headed", action="store_true", help="show the browser")
    guide_eval_parser.add_argument(
        "--browser",
        choices=("chromium", "chrome", "msedge"),
        default="chromium",
        help="browser to drive; recent Chrome and Edge may refuse to load the extension",
    )
    guide_eval_parser.add_argument("--only", nargs="+", help="task ids to run")
    guide_eval_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")
    _model_args(guide_eval_parser)

    match_parser = commands.add_parser(
        "match-eval", help="check that documented steps lead to the right controls, live"
    )
    match_parser.add_argument("app", choices=guided)
    match_parser.add_argument("--tasks", type=Path, help="default: evals/<app>/match.toml")
    match_parser.add_argument("--plans", type=Path, help="reuse saved plans (no model calls)")
    match_parser.add_argument(
        "--resume", type=Path, help="plan only the tasks this plans file lacks (needs --model)"
    )
    match_parser.add_argument("--replan", nargs="+", default=[], help="with --resume: plan again")
    match_parser.add_argument(
        "--wait-quota", action="store_true", help="wait for a spent quota instead of stopping"
    )
    match_parser.add_argument(
        "--oracle", action="store_true", help="take the expected controls as the plan: no model"
    )
    match_parser.add_argument("--extension", type=Path, default=EXTENSION_BUILD)
    match_parser.add_argument("--repo", type=Path, help="the app repo's root folder")
    match_parser.add_argument("--port", type=int, help="port for the scratch app")
    match_parser.add_argument("--only", nargs="+", help="task ids to run")
    match_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")
    _model_args(match_parser)

    wording_parser = commands.add_parser(
        "wording-eval",
        help="check that questions find the right control however they are put (no answers)",
    )
    wording_parser.add_argument("app", choices=guided)
    wording_parser.add_argument("--tasks", type=Path, help="default: evals/<app>/match.toml")
    wording_parser.add_argument(
        "--wording", type=Path, help="other ways of asking; default: evals/<app>/wording.toml"
    )
    wording_parser.add_argument(
        "--recording",
        type=Path,
        action="append",
        default=[],
        help="a recording exported from the DevTools panel, with tasks in your words",
    )
    wording_parser.add_argument(
        "--recorded-only", action="store_true", help="only the recordings' ways of asking"
    )
    wording_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")
    _model_args(wording_parser)

    map_parser = commands.add_parser(
        "map-eval", help="check the extension's UI map against Chrome, screen by screen"
    )
    map_parser.add_argument("app", choices=guided)
    map_parser.add_argument("--extension", type=Path, default=EXTENSION_BUILD)
    map_parser.add_argument("--repo", type=Path, help="the app repo's root folder")
    map_parser.add_argument("--port", type=int, help="port for the app")
    map_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")

    locate_parser = commands.add_parser(
        "locate-eval", help="check that saved controls are found again after changes"
    )
    locate_parser.add_argument("app", choices=guided)
    locate_parser.add_argument("--extension", type=Path, default=EXTENSION_BUILD)
    locate_parser.add_argument("--repo", type=Path, help="the app repo's root folder")
    locate_parser.add_argument("--port", type=int, help="port for the app")
    locate_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")

    tag_parser = commands.add_parser(
        "tag-eval", help="tag controls in the DevTools panel and check them after a reload"
    )
    tag_parser.add_argument("app", choices=guided)
    tag_parser.add_argument("--extension", type=Path, default=EXTENSION_BUILD)
    tag_parser.add_argument("--repo", type=Path, help="the app repo's root folder")
    tag_parser.add_argument("--port", type=int, help="port for the app")
    tag_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")

    explore_parser = commands.add_parser(
        "explore", help="open an app's menus, tabs and dialogs on a scratch copy, and map them"
    )
    explore_parser.add_argument("app", choices=guided)
    explore_parser.add_argument("--extension", type=Path, default=EXTENSION_BUILD)
    explore_parser.add_argument("--repo", type=Path, help="the app repo's root folder")
    explore_parser.add_argument("--port", type=int, help="port for the scratch app")
    explore_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")
    explore_parser.add_argument(
        "--add",
        type=Path,
        metavar="RECORDING",
        help="only add a recording exported from the DevTools panel to the graph",
    )

    recipes_parser = commands.add_parser(
        "recipes", help="list an app's recipes and check that their controls exist"
    )
    recipes_parser.add_argument("app", choices=guided)
    recipes_parser.add_argument("--file", type=Path, help="default: <data-dir>/recipes/<app>.toml")

    recipe_match_parser = commands.add_parser(
        "recipe-match", help="measure which recipe each eval question finds (no model)"
    )
    recipe_match_parser.add_argument("app", choices=guided)
    recipe_match_parser.add_argument(
        "--file", type=Path, help="default: <data-dir>/recipes/<app>.toml"
    )
    recipe_match_parser.add_argument("--tasks", type=Path, help="default: evals/<app>/match.toml")
    recipe_match_parser.add_argument(
        "--wording", type=Path, help="default: evals/<app>/wording.toml"
    )
    recipe_match_parser.add_argument("--bar", type=float, help="the finder's bar, to report at")
    recipe_match_parser.add_argument("--margin", type=float, help="the finder's margin")
    recipe_match_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")
    recipe_match_parser.add_argument(
        "--rewrite",
        action="store_true",
        help="when the question alone fits no recipe, try it with its rewrite as well"
        " (one short call per question to the config's rewrite chain; kept for reruns)",
    )
    recipe_match_parser.add_argument("--mode", choices=["cloud", "local", "hybrid"])

    recipe_eval_parser = commands.add_parser(
        "recipe-eval", help="play each recipe on a scratch copy of the app, as the user would"
    )
    recipe_eval_parser.add_argument("app", choices=guided)
    recipe_eval_parser.add_argument(
        "--file", type=Path, help="default: <data-dir>/recipes/<app>.toml"
    )
    recipe_eval_parser.add_argument("--only", nargs="+", help="recipe ids to play")
    recipe_eval_parser.add_argument("--extension", type=Path, default=EXTENSION_BUILD)
    recipe_eval_parser.add_argument("--repo", type=Path, help="the app repo's root folder")
    recipe_eval_parser.add_argument("--port", type=int, help="port for the scratch app")
    recipe_eval_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")

    eval_parser = commands.add_parser("eval", help="grade retrieval and answers on a Q/A set")
    eval_parser.add_argument("app", choices=sorted(APPS))
    eval_parser.add_argument(
        "--cases", type=Path, help="TOML case file (default evals/<app>/qa.toml)"
    )
    eval_parser.add_argument(
        "--retrieval-only", action="store_true", help="grade retrieval only; no model calls"
    )
    eval_parser.add_argument(
        "--only", action="append", default=[], help="run only this case id (repeat for several)"
    )
    eval_parser.add_argument("--report-dir", type=Path, default=EVALS_DIR / "reports")
    _model_args(eval_parser)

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
        if args.command == "ingest":
            return _ingest(args.app, args.repo, store)
        if args.command == "registry":
            return _registry(args, args.data_dir)
        if args.command == "index":
            return _index(args.app, store, args.data_dir)
        if args.command == "ask":
            return _ask(args, args.data_dir)
        if args.command == "answer":
            return _answer(args, args.data_dir)
        if args.command == "guide":
            return _guide(args, args.data_dir)
        if args.command == "map-eval":
            return _map_eval(args, args.data_dir)
        if args.command == "locate-eval":
            return _locate_eval(args)
        if args.command == "tag-eval":
            return _tag_eval(args)
        if args.command == "explore":
            return _explore(args, args.data_dir)
        if args.command == "recipes":
            return _recipes(args, args.data_dir)
        if args.command == "recipe-eval":
            return _recipe_eval(args, args.data_dir)
        if args.command == "recipe-match":
            return _recipe_match(args, args.data_dir)
        if args.command == "guide-eval":
            return _guide_eval(args, args.data_dir)
        if args.command == "match-eval":
            return _match_eval(args, args.data_dir)
        if args.command == "wording-eval":
            return _wording_eval(args, args.data_dir)
        if args.command == "serve":
            return _serve(args, args.data_dir)
        if args.command == "eval":
            return _eval(args, args.data_dir)
        return _chunks(args.app, store, args.data_dir)
    except FetchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        store.close()


async def _crawl(app: str, store: PageStore, limit: int | None, delay: float) -> CrawlReport:
    config = WEB_APPS[app]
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
        print(f"no pages stored for {app}; run: {_load_command(app)}", file=sys.stderr)
        return 1
    count_tokens = bge_m3_counter(data_dir / "models")
    sizes: list[int] = []
    short_pages = 0
    audiences: Counter[str] = Counter()
    areas: Counter[str] = Counter()
    for page in pages:
        chunks = _chunk(page, count_tokens)
        page_sizes = [count_tokens(chunk.text) for chunk in chunks]
        short_pages += len(page_sizes) == 1 and page_sizes[0] < MIN_TOKENS
        sizes += page_sizes
        audiences.update(str(chunk.audience) for chunk in chunks if chunk.audience)
        areas.update(chunk.ui_area for chunk in chunks if chunk.ui_area)
    print(f"pages      {len(pages)}")
    print(f"chunks     {len(sizes)}")
    print(f"tokens     min {min(sizes)}, median {statistics.median(sizes):.0f}, max {max(sizes)}")
    print(f"under {MIN_TOKENS}  {sum(s < MIN_TOKENS for s in sizes)} ({short_pages} whole pages)")
    print(f"over {MAX_TOKENS}   {sum(s > MAX_TOKENS for s in sizes)}")
    if audiences:
        print("audience   " + ", ".join(f"{k} {v}" for k, v in audiences.most_common()))
    if areas:
        print("ui areas   " + ", ".join(f"{k} {v}" for k, v in areas.most_common()))
    return 0


def _load_command(app: str) -> str:
    return f"doclens ingest {app}" if app in LOCAL_APPS else f"doclens crawl {app}"


def _repo_root(app: str, repo: Path | None) -> Path | None:
    config = LOCAL_APPS[app]
    root = repo or (Path(os.environ[config.repo_env]) if os.environ.get(config.repo_env) else None)
    if root is None:
        print(f"set {config.repo_env} in .env, or pass --repo", file=sys.stderr)
    return root


def _ingest(app: str, repo: Path | None, store: PageStore) -> int:
    config = LOCAL_APPS[app]
    root = _repo_root(app, repo)
    if root is None:
        return 1
    try:
        version, pages = config.load_pages(root, None)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    report = sync_pages(store, app, pages)
    _print_sync(version, len(pages), report)
    return 0


def _registry(args: argparse.Namespace, data_dir: Path) -> int:
    source = LOCAL_APPS[args.app].registry
    assert source is not None
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    try:
        registry = source.build(root)
        note, docs = source.docs(root)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    result = coverage(registry.entries, docs)
    registry = with_docs_refs(registry, result)
    checks = None
    if args.verify:
        port = args.port or source.default_port
        test_data = data_dir / f"{args.app}-test"
        try:
            with source.serve(root, test_data, port) as url:
                print(f"checking   {url} (data in {test_data})")
                checks = verify_url(
                    url, source.ready_selector, registry.entries, source.defaults(), source.skip
                )
        except Exception as error:  # the server or the browser failed: report, do not trace
            print(f"error: live check failed: {error}", file=sys.stderr)
            return 1
    out = data_dir / "registry"
    stem = f"{args.app}-{registry.version}"
    write_json(registry, out / f"{stem}.json")
    (out / f"{stem}-report.md").write_text(render(registry, result, note, checks), encoding="utf-8")
    print(f"version    {registry.version}")
    print(f"entries    {len(registry.entries)}")
    print(f"destructive {sum(e.destructive for e in registry.entries)}")
    print(f"coverage   {result.covered}/{result.tasks} documented tasks ({result.ratio:.0%})")
    print(f"steps      {result.resolved_refs}/{result.refs} resolved, {result.gestures} gestures")
    if checks is not None:
        for status, count in sorted(summary(checks).items()):
            print(f"  {status:<15} {count}")
    print(f"wrote      {out / (stem + '.json')}")
    print(f"           {out / (stem + '-report.md')}")
    return 0


def _print_sync(version: str, total: int, report: SyncReport) -> None:
    print(f"version    {version}")
    print(f"sections   {total}")
    for name in ("added", "changed", "unchanged", "removed"):
        print(f"{name:<10} {len(getattr(report, name))}")
    if report.removal_skipped:
        print(f"kept {report.removal_skipped} sections that vanished all at once")


def _chunk(page: Page, count_tokens: TokenCounter) -> list[Chunk]:
    local = LOCAL_APPS.get(page.app)
    return chunk_page(
        page.markdown,
        app=page.app,
        version=page.version,
        source_url=page.source_url,
        content_hash=page.content_hash,
        count_tokens=count_tokens,
        source_path=page.source_path,
        audience=page.audience,
        classify=local.classify if local else None,
    )


def _qdrant():
    from qdrant_client import QdrantClient

    return QdrantClient(url=os.environ.get("QDRANT_URL", "http://127.0.0.1:6333"))


def _chunk_index(data_dir: Path, app: str):
    from doclens.core.retrieval.index import ChunkIndex
    from doclens.providers.local.bge import BgeM3Embedder

    embedder = BgeM3Embedder(data_dir / "models")
    version = f"{embedder.name}|chunker-{CHUNKER_VERSION}"
    if app in LOCAL_APPS:  # Claude Code keeps its original index version
        version += f"|{LOCAL_APPS[app].rules_version}"
    return ChunkIndex(_qdrant(), embedder, version)


def _index(app: str, store: PageStore, data_dir: Path) -> int:
    pages = store.pages(app)
    if not pages:
        print(f"no pages stored for {app}; run: {_load_command(app)}", file=sys.stderr)
        return 1
    count_tokens = bge_m3_counter(data_dir / "models")
    report = _chunk_index(data_dir, app).sync(app, pages, lambda page: _chunk(page, count_tokens))
    for name in ("added", "updated", "unchanged", "removed"):
        print(f"{name:<10} {len(getattr(report, name))}")
    print(f"chunks     {report.chunks_written} embedded")
    return 0


def _model_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--mode", choices=["cloud", "local", "hybrid"], help="default: config")
    parser.add_argument("--model", help="use only this model from the config, with no fallback")
    parser.add_argument("--top", type=int, default=6, help="excerpts given to the model")
    parser.add_argument("--min-score", type=float, help="below this best score: not in docs")
    parser.add_argument("--agent-weight", type=float, help="score weight for agent docs")
    parser.add_argument(
        "--no-rewrite",
        action="store_true",
        help="search with the question's own words only, without first asking a model to"
        " put it in the docs' words",
    )


def _retriever(app: str, data_dir: Path, agent_weight: float | None):
    from doclens.core.retrieval.retriever import AUDIENCE_WEIGHTS, Retriever
    from doclens.providers.local.bge import BgeReranker

    weights = dict(AUDIENCE_WEIGHTS)
    if agent_weight is not None:
        weights["agent"] = agent_weight
    return Retriever(_chunk_index(data_dir, app), BgeReranker(data_dir / "models"), weights)


def _engine(
    args: argparse.Namespace, data_dir: Path, retriever, guide: bool = False, recipes: bool = False
):
    """The answer engine, or with `guide` the guide engine; plus the model chain's names.
    With `recipes`, the guide engine tries the app's working recipes before the model."""
    from doclens.core.answer.engine import MIN_SCORE, AnswerEngine
    from doclens.core.guide.plan import GuideEngine
    from doclens.core.llm.ledger import UsageLedger
    from doclens.providers.config import build_router, load_config

    router, notes = build_router(
        load_config(),
        "answer",
        UsageLedger(data_dir / "llm_usage.sqlite"),
        mode=args.mode,
        only=args.model,
        max_wait=QUOTA_WAIT_S if getattr(args, "wait_quota", False) else None,
    )
    for note in notes:
        print(f"model skipped: {note}", file=sys.stderr)
    min_score = MIN_SCORE if args.min_score is None else args.min_score
    title = APP_TITLES.get(args.app, args.app)
    options = {
        "top_k": args.top,
        "min_score": min_score,
        "rewriter": _rewriter(args, data_dir, title),
    }
    if guide:
        entries, defaults = _registry_for_guide(args.app, data_dir)
        hints = LOCAL_APPS[args.app].registry.hints
        catalog = _catalog(args.app, data_dir, entries, defaults, retriever)
        private = all(m.capabilities.local for m in router.chain)
        engine = GuideEngine(
            retriever,
            router,
            title,
            entries,
            defaults,
            hints=hints,
            catalog=catalog,
            private=private,
            recipes=_working_recipes(args.app, data_dir, entries[0].version, retriever)
            if recipes
            else None,
            **options,
        )
    else:
        engine = AnswerEngine(retriever, router, title, **options)
    return engine, [m.name for m in router.chain]


class MissingRegistry(Exception):
    pass


class PlanningStopped(Exception):
    """Quota or network trouble ended planning early; finished plans are saved."""


def _registry_for_guide(app: str, data_dir: Path):
    """The newest registry built for `app`, and its placeholder defaults."""
    from doclens.core.registry.report import read_json

    found = sorted((data_dir / "registry").glob(f"{app}-*.json"), key=lambda p: p.stat().st_mtime)
    if not found:
        raise MissingRegistry(f"no registry for {app}; run: doclens registry {app}")
    source = LOCAL_APPS[app].registry
    assert source is not None
    return read_json(found[-1]).entries, source.defaults()


def _rewriter(args: argparse.Namespace, data_dir: Path, title: str):
    """Puts questions in the docs' words before searching, with the "rewrite" chain of the
    config; None with --no-rewrite or when no model of that chain is usable. `--model`
    does not apply: it names the model that answers."""
    from doclens.core.answer.rewrite import Rewriter
    from doclens.core.llm.ledger import UsageLedger
    from doclens.providers.config import ConfigError, build_router, load_config

    if getattr(args, "no_rewrite", False):
        return None
    ledger = UsageLedger(data_dir / "llm_usage.sqlite")
    try:
        router, _ = build_router(load_config(), "rewrite", ledger, mode=args.mode)
    except ConfigError as error:
        print(f"questions are searched as asked: {error}", file=sys.stderr)
        return None
    print(f"rewrite    {', '.join(m.name for m in router.chain)}", file=sys.stderr)
    return Rewriter(router, title, words=_vocabulary(args.app, data_dir))


def _vocabulary(app: str, data_dir: Path) -> list[str]:
    """The app's own words: section titles of the user docs, then of the rest, then the
    names of the controls the docs describe and the panels they are in."""
    import re

    from doclens.core.answer.rewrite import vocabulary

    pages = PageStore(data_dir / "doclens.sqlite").pages(app)
    pages = sorted(pages, key=lambda p: str(p.audience) != "user")
    titles = [h for p in pages for h in re.findall(r"^#{1,4}\s+(.+)$", p.markdown, re.M)]
    try:
        entries, _ = _registry_for_guide(app, data_dir)
    except MissingRegistry:
        entries = []
    controls = [e.label for e in entries if e.element_type != "shortcut" and "{" not in e.label]
    areas = [e.area for e in entries]
    return vocabulary([*titles, *controls, *areas])


def _catalog(app: str, data_dir: Path, entries, defaults, retriever=None):
    """The docs' controls joined with the UI graph of the same version, if there is one.

    Without a retriever, controls are ranked by words alone."""
    from doclens.core.guide.catalog import Catalog
    from doclens.core.uigraph.model import graph_file, read

    path = graph_file(data_dir, app, entries[0].version) if entries else None
    if path is None or not path.is_file():
        print(f"no UI graph for this version; run: doclens explore {app}", file=sys.stderr)
        return Catalog(entries, defaults)
    embed = retriever and (
        lambda texts: [e.dense for e in retriever.embedder.embed_documents(texts)]
    )
    source = LOCAL_APPS[app].registry if app in LOCAL_APPS else None
    describe = source.describe if source else None
    return Catalog(entries, defaults, read(path), embed, describe, _said(app, data_dir))


def _said(app: str, data_dir: Path) -> dict[str, list[str]]:
    """What the app's docs say about each name they put in bold, user docs first."""
    from doclens.core.guide.said import bold_mentions

    pages = PageStore(data_dir / "doclens.sqlite").pages(app)
    pages = sorted(pages, key=lambda p: str(p.audience) != "user")
    return bold_mentions(p.markdown for p in pages)


def _guide(args: argparse.Namespace, data_dir: Path) -> int:
    from doclens.core.llm.router import AllModelsFailed
    from doclens.providers.config import ConfigError

    try:
        retriever = _retriever(args.app, data_dir, args.agent_weight)
        engine, _ = _engine(args, data_dir, retriever, guide=True, recipes=not args.no_recipes)
        guide = engine.guide(args.app, args.question)
    except (ConfigError, MissingRegistry, AllModelsFailed) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if not guide.sources:
        print(f"nothing indexed for {args.app}; run: doclens index {args.app}", file=sys.stderr)
        return 1
    if guide.rewrite:
        print(f"(searched also as: {guide.rewrite.goal})")
    if guide.recipe:
        print(f"(recipe {guide.recipe}: {guide.reason})")
    print(guide.text or "(no answer)")
    if guide.steps:
        print()
    for n, step in enumerate(guide.steps, 1):
        print(f"{n}. {step.instruction}")
        if step.ui_id is None:
            print("   -> no control (text only)")
            continue
        where = step.selector or (
            f"keys {step.shortcut}" if step.element_type == "shortcut" else None
        )
        where = where or (" > ".join(step.menu_path) if step.menu_path else "not on screen")
        warning = "  [destructive]" if step.destructive else ""
        warning += "  [found by its name, not tied to it by the docs]" * (step.origin == "page")
        print(f"   -> {step.ui_id} ({step.label}): {where}{warning}")
    print()
    for n in guide.citations:
        chunk = guide.sources[n - 1].chunk
        print(f"[{n}] {' > '.join(chunk.breadcrumb)}")
        print(f"    {chunk.source_url}")
    if guide.unsupported or guide.miscited:
        print(f"\nwarning: ungrounded terms: {', '.join(guide.unsupported + guide.miscited)}")
    detail = f"{guide.status}; {guide.reason}" if guide.reason else guide.status
    print(
        f"\n({detail}; {len(guide.candidates)} candidate controls; "
        f"model {guide.model or 'none'}; tries {guide.tries})",
        file=sys.stderr,
    )
    return 0 if guide.status != "failed" else 1


def _plan_tasks(args: argparse.Namespace, data_dir: Path, tasks, out: Path) -> dict:
    """Plan every task not yet in `out`, timed, saving after each one.

    Quota, network and server trouble says nothing about the model, so it is never
    recorded as a failed plan: the run stops (or with --wait-quota, waits and tries
    again) and the task stays unplanned for `--resume`."""
    import dataclasses
    import time

    from doclens.core.evals.guide import Plan, load_plans, save_plans
    from doclens.core.llm.router import AllModelsFailed

    retriever = _retriever(args.app, data_dir, args.agent_weight)
    engine, chain = _engine(args, data_dir, retriever, guide=True)
    print(f"models     {', '.join(chain)}")
    plans = load_plans(out, args.model) if out.is_file() else {}
    replan = set(args.replan)
    outages = 0

    def plan_task(task, n: int) -> Plan | None:
        """One task's plan, or None on trouble that is not the model's."""
        started = time.perf_counter()
        try:
            ranked, rewrite = engine.search(args.app, task.question)
        except AllModelsFailed as error:  # only a router of the rewrite raises here
            print(f"[{n}/{len(tasks)}] {task.id}: {error}", file=sys.stderr, flush=True)
            return None
        retrieved = time.perf_counter()
        try:
            guide = engine.guide_from(task.question, ranked, rewrite=rewrite)
            plan = Plan(
                status=guide.status,
                model=guide.model,
                tries=guide.tries,
                requests=guide.requests,
                prompt_tokens=guide.prompt_tokens,
                completion_tokens=guide.completion_tokens,
                waited_s=round(guide.waited, 1),
                inference_s=round(guide.inference, 2),
                reason=guide.reason,
                steps=[dataclasses.asdict(step) for step in guide.steps],
                candidates=guide.candidates,
                rewrite=list(rewrite.texts) if rewrite else [],
            )
        except AllModelsFailed as error:
            print(f"[{n}/{len(tasks)}] {task.id}: {error}", file=sys.stderr, flush=True)
            if error.transient:
                return None
            sent = sum(not a.outcome.startswith("skipped") for a in error.attempts)
            plan = Plan(
                "failed",
                model=args.model,
                requests=sent,
                waited_s=round(error.waited, 1),
                inference_s=round(error.inference, 2),
                reason=str(error),
            )
        plan.retrieve_s = round(retrieved - started, 2)
        plan.plan_s = round(time.perf_counter() - started, 2)
        return plan

    for n, task in enumerate(tasks, 1):
        if task.id in plans and task.id not in replan:
            continue
        while (plan := plan_task(task, n)) is None and args.wait_quota and outages < OUTAGE_TRIES:
            outages += 1
            print(f"trying again in {OUTAGE_WAIT_S:.0f} s", file=sys.stderr, flush=True)
            time.sleep(OUTAGE_WAIT_S)
        if plan is None:
            left = [t.id for t in tasks if t.id not in plans or t.id in replan]
            print(
                f"stopped: {len(plans)} plans saved; still to plan: {', '.join(left)}",
                file=sys.stderr,
            )
            raise PlanningStopped
        outages = 0
        plans[task.id] = plan
        replan.discard(task.id)
        targets = [s["ui_id"] or "-" for s in plan.steps]
        print(
            f"[{n}/{len(tasks)}] {task.id}: {plan.status} {targets} "
            f"({plan.model}, {plan.plan_s:.0f} s: {plan.retrieve_s:.1f} retrieval, "
            f"{plan.inference_s or 0:.1f} model, {plan.waited_s:.0f} waiting)",
            flush=True,
        )
        save_plans(plans, out)
    return plans


def _guide_eval(args: argparse.Namespace, data_dir: Path) -> int:
    from datetime import datetime

    from doclens.core.evals.guide import (
        TaskResult,
        load_plans,
        load_tasks,
        oracle_plans,
        render,
        summarise,
    )
    from doclens.core.evals.guide import write_json as write_guide_json
    from doclens.core.evals.guide_live import (
        extension_browser,
        fresh_app,
        run_task,
        start_task,
    )
    from doclens.providers.config import ConfigError

    if args.resume and not args.model:
        print("error: --resume needs --model, so one file never mixes models", file=sys.stderr)
        return 1
    if args.resume and not args.resume.is_file():
        print(f"error: no plans file at {args.resume}", file=sys.stderr)
        return 1
    if args.replan and not args.resume:
        print("error: --replan works with --resume", file=sys.stderr)
        return 1
    source = LOCAL_APPS[args.app].registry
    assert source is not None
    tasks_file = args.tasks or EVALS_DIR / args.app / "guide.toml"
    tasks = load_tasks(tasks_file)
    total = len(tasks)
    if args.only:
        tasks = [t for t in tasks if t.id in set(args.only)]
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    mode = "oracle" if args.oracle else "model"
    stem = f"{args.app}-{stamp}-guide-{args.model or mode}"
    if args.oracle:
        try:
            entries, defaults = _registry_for_guide(args.app, data_dir)
            plans = oracle_plans(tasks, entries, defaults)
        except (MissingRegistry, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        plans_note = "oracle: the first control of each expected step"
    elif args.plans:
        plans = load_plans(args.plans, args.model)
        plans_note = str(args.plans)
    else:
        out = args.resume or data_dir / "evals" / f"{stem}-plans.json"
        try:
            plans = _plan_tasks(args, data_dir, tasks, out)
        except PlanningStopped:
            print(f"continue later with --resume {out}", file=sys.stderr)
            return 1
        except (ConfigError, MissingRegistry, ValueError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        plans_note = str(out)
        print(f"plans      {out}")
    missing = [t.id for t in tasks if t.id not in plans]
    if missing:
        print(f"error: no plan for {len(missing)} tasks: {', '.join(missing)}", file=sys.stderr)
        return 1
    port = args.port or source.default_port
    shots = data_dir / "evals" / f"{stem}-shots"
    results = []
    try:
        with extension_browser(
            args.extension, headless=not args.headed, channel=args.browser
        ) as browser:
            for task in tasks:
                plan = plans[task.id]
                serve = lambda folder: source.serve(root, folder, port)  # noqa: E731
                with fresh_app(browser, serve, source.ready_selector, task) as url:
                    start = start_task(browser, url, task, plan.steps, shots)
                    outcomes = run_task(browser, url, task, plan.steps, shots)
                result = TaskResult(task, plan, outcomes, start)
                results.append(result)
                verdict = "pass" if result.success else "FAIL"
                seen = start.status if start else "-"
                print(f"{task.id}: {verdict} {seen} {[o.status for o in outcomes]}", flush=True)
    except Exception as error:  # the server, the browser or the extension failed
        print(f"error: live run failed: {error}", file=sys.stderr)
        return 1
    meta = {
        "app": args.app,
        "date": datetime.now().isoformat(timespec="minutes"),
        "tasks file": tasks_file.name,
        "coverage": f"{len(tasks)} of {total} tasks"
        + ("" if len(tasks) == total else " (PARTIAL)"),
        "plans": Path(plans_note).name if not args.oracle else plans_note,
        "browser": args.browser + ("" if args.headed else ", headless"),
    }
    report = args.report_dir / f"{stem}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render(results, meta, mode), encoding="utf-8")
    write_guide_json(results, meta, mode, data_dir / "evals" / f"{stem}.json")
    summary = summarise(results, mode)
    for name in (
        "success",
        "identification",
        "step_correctness",
        "cursor_at_start",
        "cursor_ever",
        "cursor_accuracy",
        "pointing_recall",
        "honesty",
        "rejection",
    ):
        value = getattr(summary, name)
        print(f"{name:<18} {'n/a' if value is None else f'{value:.1%}'}")
    print(f"by kind            {summary.success_by_kind}")
    print(f"shown as           {summary.shown_as}")
    print(f"requests           {summary.requests} ({summary.models})")
    print(f"report             {report}")
    print(f"screenshots        {shots}")
    return 0


@contextmanager
def _scratch_app(
    source: Any, root: Path, args: argparse.Namespace, *, devtools: bool = False
) -> Iterator[tuple]:
    """(browser, url, media): the app on an empty project, in a new browser with the extension."""
    import shutil
    import tempfile

    from doclens.core.evals.guide_live import VIEWPORT, extension_browser

    folder = Path(tempfile.mkdtemp(prefix="doclens-scratch-"))
    try:
        media = source.make_media(folder / "media")
        with (
            extension_browser(args.extension, devtools=devtools) as browser,
            source.serve(root, folder / "project", args.port or source.default_port) as url,
        ):
            page = browser.page
            page.set_viewport_size({"width": VIEWPORT[0], "height": VIEWPORT[1]})
            page.goto(url)
            page.wait_for_selector(source.ready_selector)
            page.wait_for_timeout(1200)  # scripts finish building panels and tracks
            yield browser, url, media
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _map_eval(args: argparse.Namespace, data_dir: Path) -> int:
    """Every screen of a scratch project: the UI map, and Chrome's own view of the page."""
    import json
    from datetime import datetime

    from doclens.core.evals import uimap
    from doclens.core.evals.uimap_live import places_of, read_truth

    source = LOCAL_APPS[args.app].registry
    assert source is not None
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    stem = f"{args.app}-{datetime.now():%Y%m%d-%H%M}-ui-map"
    maps = data_dir / "evals" / stem
    maps.mkdir(parents=True, exist_ok=True)
    results, leaks, short = [], [], []
    try:
        with _scratch_app(source, root, args) as (browser, url, media):
            page = browser.page
            for n, state in enumerate(source.screens(page, media), 1):
                reply = browser.send(url, {"kind": "doclens:map", "maxChars": 12000})
                if "map" not in reply:
                    raise RuntimeError(f"no map for {state!r}: {reply}")
                truth = read_truth(page)
                ui_map = reply["map"]
                layout = page.evaluate("document.documentElement.dataset.layout || ''")
                places = places_of(page, ui_map["elements"])
                result = uimap.compare(state, layout, ui_map, places, truth)
                results.append(result)
                short.append(reply["compact"])
                text = json.dumps(reply, ensure_ascii=False, indent=1)
                if source.secret in text:
                    leaks.append(state)
                (maps / f"{n:02}.json").write_text(text, encoding="utf-8")
                page.screenshot(path=str(maps / f"{n:02}.png"))
                print(
                    f"{state:<24} {result.captured:>3}/{result.truth:<3} extra {result.extra:<3} "
                    f"unnamed {result.unnamed:<2} {result.ms} ms",
                    flush=True,
                )
    except Exception as error:  # the server, the browser or the extension failed
        print(f"error: stopped after {len(results)} screens: {error}", file=sys.stderr)
        return 1
    meta = {
        "app": args.app,
        "date": datetime.now().isoformat(timespec="minutes"),
        "checked against": "Chrome's accessibility tree, DOM snapshot and event listeners",
        "user text found in a map": f"{len(leaks)} of {len(results)} screens"
        + (f" ({', '.join(leaks)})" if leaks else ""),
        "short form, 12,000 characters": "every control that can be used right away fits in "
        f"{sum(s['usableLeft'] == 0 for s in short)} of {len(short)} screens",
    }
    report = args.report_dir / f"{stem}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(uimap.render(results, meta), encoding="utf-8")
    for key, value in uimap.totals(results).items():
        print(f"{key:<18} {f'{value:.1%}' if isinstance(value, float) and value <= 1 else value}")
    print(f"leaks              {leaks or 'none'}")
    print(f"report             {report}")
    return 1 if leaks else 0


def _locate_eval(args: argparse.Namespace) -> int:
    """Save every screen's controls, then look for them in changed and reloaded pages."""
    from datetime import datetime

    from doclens.core.evals import locators_live as live
    from doclens.core.evals.guide_live import VIEWPORT
    from doclens.core.evals.locators import Tally, render, share

    source = LOCAL_APPS[args.app].registry
    assert source is not None
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    reload, again = Tally("Page reloaded"), Tally("New session, new project")
    changed = {name: Tally(name) for name in live.SCENARIOS}
    reworded = Tally("The reworded ones themselves")
    kept: dict[str, live.Kept] = {}
    state = "start"
    try:
        with _scratch_app(source, root, args) as (browser, url, media):
            page, send = browser.page, lambda message: browser.send(url, message)
            for state in source.screens(page, media):
                kept[state] = live.keep(page, send)
                for name, changes in live.SCENARIOS.items():
                    answers = live.check_changed(
                        page, send, kept[state], changes, source.kept_marks
                    )
                    changed[name].add(state, (a for a, _ in answers))
                    if "reworded" in changes:
                        reworded.add(state, (a for a, touched in answers if touched))
                print(f"saved   {state:<24} {len(kept[state].saved):>3} elements", flush=True)
            page.set_viewport_size({"width": VIEWPORT[0], "height": VIEWPORT[1]})
            page.wait_for_timeout(700)
            before = live.keep(page, send)
            page.reload()
            page.wait_for_selector(source.ready_selector)
            page.wait_for_timeout(2500)  # the project loads, with its clips and media
            reload.add("Whole project", (a for a, _ in live.check_again(page, send, before)))
        with _scratch_app(source, root, args) as (browser, url, media):
            page, send = browser.page, lambda message: browser.send(url, message)
            for state in source.screens(page, media):
                answers = live.check_again(page, send, kept[state])
                again.add(state, (a for a, _ in answers))
                print(f"checked {state}", flush=True)
    except Exception as error:  # the server, the browser or the extension failed
        print(f"error: stopped at {state!r}: {error}", file=sys.stderr)
        return 1
    tallies = [reload, again]
    for name, tally in changed.items():
        tallies += [tally, reworded] if "reworded" in live.SCENARIOS[name] else [tally]
    stamp = datetime.now()
    meta = {
        "app": args.app,
        "date": stamp.isoformat(timespec="minutes"),
        "saved": f"{sum(len(k.saved) for k in kept.values())} visible controls and canvases, "
        f"in {len(kept)} states",
    }
    report = args.report_dir / f"{args.app}-{stamp:%Y%m%d-%H%M}-locators.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render(tallies, meta), encoding="utf-8", newline="\n")
    for t in tallies:
        print(
            f"{t.change:<36} found {share(t.right, t.here):>6}  wrong {t.wrong:<3} "
            f"unsure {t.unsure:<3} lost {t.lost:<4} css alone {share(t.css_right, t.here)}"
        )
    print(f"report             {report}")
    return 0


def _tag_eval(args: argparse.Namespace) -> int:
    """Tag controls in the panel of the real DevTools, reload, export, remove and import."""
    import json
    from datetime import datetime

    from doclens.core.evals import tags_live as live
    from doclens.core.evals.devtools import open_panel

    source = LOCAL_APPS[args.app].registry
    assert source is not None
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    results: list[live.Result] = []
    try:
        with _scratch_app(source, root, args, devtools=True) as (browser, url, media):
            page, send = browser.page, lambda message: browser.send(url, message)
            for state in source.screens(page, media):
                if state == source.tag_state:
                    break
            with open_panel(browser) as panel:
                results = live.tag_all(panel, source.tag_targets)
                print(f"tagged {len(results)} controls in the panel", flush=True)
                panel.reload_page()
                live.check(panel, send, results, "after a reload")
                file = send({"kind": "doclens:tag-export"})["file"]
                leaked = source.secret in json.dumps(file)
                live.remove_all(panel, results)
                panel.import_file(json.dumps(file))
                live.check(panel, send, results, "exported, removed, imported")
    except Exception as error:  # the server, the browser or the extension failed
        print(f"error: stopped: {error}", file=sys.stderr)
        for r in results:
            print(f"  {r.target.label}: {r.after}", file=sys.stderr)
        return 1
    stamp = datetime.now()
    meta = {
        "app": f"{args.app} {file['version']} (the version the tags were stored under)",
        "date": stamp.isoformat(timespec="minutes"),
        "user text found in the exported tags": "yes" if leaked else "none",
    }
    report = args.report_dir / f"{args.app}-{stamp:%Y%m%d-%H%M}-tags.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(live.render(results, meta), encoding="utf-8", newline="\n")
    for r in results:
        marks = ", ".join(
            f"{c}: {r.after[c]}, {'right' if r.right[c] else 'WRONG'}" for c in r.after
        )
        print(f"{r.target.label:<22} {marks}; the app got {r.seen} events")
    good = sum(r.ok() for r in results)
    print(
        f"{good} of {len(results)} tags right every time; version {file['version']}; leak: {leaked}"
    )
    print(f"report             {report}")
    return 0 if good == len(results) and not leaked else 1


def _add_recording(app: str, file: Path, data_dir: Path) -> int:
    import json

    from doclens.core.uigraph import model

    try:
        recorded = model.from_recording(json.loads(file.read_text(encoding="utf-8")))
        if recorded.app != app:
            raise ValueError(f"the recording is of {recorded.app}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"error: cannot use {file}: {error}", file=sys.stderr)
        return 1
    path = model.graph_file(data_dir, app, recorded.version)
    graph = model.read(path) if path.exists() else recorded
    before = len(graph.screens), len(graph.steps)
    graph.add(recorded)
    model.write(graph, path)
    print(
        f"{path}: {before[0]} screens and {before[1]} steps before, "
        f"{len(graph.screens)} and {len(graph.steps)} now"
    )
    return 0


def _wording_eval(args: argparse.Namespace, data_dir: Path) -> int:
    """Do the ways of asking find the right control and clear the bar? No answers are
    written; with the rewrite on, each question costs one short model call."""
    import json
    from datetime import datetime

    from doclens.core.evals import wording
    from doclens.core.evals.match import load_tasks
    from doclens.providers.config import ConfigError

    cases = []
    if not args.recorded_only:
        tasks = load_tasks(args.tasks or EVALS_DIR / args.app / "match.toml")
        cases += wording.cases_from_file(
            args.wording or EVALS_DIR / args.app / "wording.toml", tasks
        )
    for path in args.recording:
        try:
            recorded = wording.cases_from_recording(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError) as error:
            print(f"error: {path.name}: {error}", file=sys.stderr)
            return 1
        print(f"{path.name}: {len(recorded)} ways of asking", file=sys.stderr)
        cases += recorded
    if not cases:
        print("error: nothing to ask; record tasks in the DevTools panel first", file=sys.stderr)
        return 1
    try:
        retriever = _retriever(args.app, data_dir, args.agent_weight)
        engine, _ = _engine(args, data_dir, retriever, guide=True)
    except (ConfigError, MissingRegistry) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    probes, stopped = [], ""
    for n, case in enumerate(cases, 1):
        (found,) = wording.probe([case], engine, args.app)
        if engine.rewriter and engine.rewriter.failed and "every model" in engine.rewriter.failed:
            # Measuring on without the rewrite would mix two set-ups in one report.
            stopped = f"stopped at {n} of {len(cases)}: {engine.rewriter.failed}"
            print(stopped, file=sys.stderr)
            break
        at = "-" if not case.want else (found.rank or "not offered")
        print(f"[{n}/{len(cases)}] {case.task} ({case.kind}): {at}", flush=True)
        probes.append(found)
    version = engine.entries[0].version if engine.entries else "?"
    rewrite = "off" if engine.rewriter is None else "on"
    meta = {
        "app": args.app,
        "version": version,
        "date": datetime.now().isoformat(timespec="minutes"),
        "rewrite": rewrite,
        "rewritten": f"{sum(bool(p.rewrite) for p in probes)} of {len(probes)}",
        "recordings": ", ".join(p.name for p in args.recording) or "none",
    }
    if stopped:
        meta["stopped"] = stopped
    for kind, t in wording.totals(probes).items():
        print(f"{kind}: {t}")
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    report = args.report_dir / f"{args.app}-{stamp}-wording-rewrite-{rewrite}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(wording.render(probes, meta), encoding="utf-8")
    print(f"report: {report}")
    return 0


def _match_eval(args: argparse.Namespace, data_dir: Path) -> int:
    """Plan each task (a model, saved plans or the oracle), then follow it in the live app."""
    import shutil
    import tempfile
    from datetime import datetime

    from doclens.core.evals import match as grading
    from doclens.core.evals.guide import load_plans
    from doclens.core.evals.guide_live import extension_browser, fresh_app
    from doclens.core.evals.match_live import follow, misplaced
    from doclens.core.guide.candidates import fill
    from doclens.core.guide.plan import GuideEngine
    from doclens.providers.config import ConfigError

    if (args.resume or args.replan) and not (args.resume and args.model):
        print("error: --resume needs --model, and --replan needs both", file=sys.stderr)
        return 1
    source = LOCAL_APPS[args.app].registry
    assert source is not None and source.exploring is not None
    prepared = source.exploring.prepared
    tasks_file = args.tasks or EVALS_DIR / args.app / "match.toml"
    tasks = grading.load_tasks(tasks_file)
    total = len(tasks)
    if args.only:
        tasks = [t for t in tasks if t.id in set(args.only)]
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    stem = f"{args.app}-{datetime.now():%Y%m%d-%H%M}-match-"
    stem += "oracle" if args.oracle else args.model or "model"
    try:
        entries, defaults = _registry_for_guide(args.app, data_dir)
        engine = GuideEngine(
            None,  # type: ignore[arg-type]  # only matches here; planning has an engine of its own
            None,  # type: ignore[arg-type]
            APP_TITLES.get(args.app, args.app),
            entries,
            defaults,
            hints=source.hints,
            catalog=_catalog(args.app, data_dir, entries, defaults),
        )
        if args.oracle:
            plans, note = grading.oracle_plans(tasks, engine), "the expected controls (no model)"
        elif args.plans:
            plans, note = load_plans(args.plans, args.model), args.plans.name
        else:
            out = args.resume or data_dir / "evals" / f"{stem}-plans.json"
            plans, note = _plan_tasks(args, data_dir, tasks, out), out.name
            print(f"plans      {out}")
    except PlanningStopped:
        print(f"continue later with --resume {out}", file=sys.stderr)
        return 1
    except (ConfigError, MissingRegistry, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    missing = [t.id for t in tasks if t.id not in plans]
    if missing:
        print(f"error: no plan for {len(missing)} tasks: {', '.join(missing)}", file=sys.stderr)
        return 1
    known = {
        e.ui_id: (
            fill(e.expected_selector, defaults) if e.expected_selector else None,
            fill(e.label, defaults),
        )
        for e in entries
    }
    serve = lambda folder: source.serve(root, folder, args.port or source.default_port)  # noqa: E731
    results = []
    shots = data_dir / "evals" / f"{stem}-shots"
    with tempfile.TemporaryDirectory(prefix="doclens-seed-") as temporary:
        seed = Path(temporary) / "project"
        try:
            if any(t.clips for t in tasks):
                with _scratch_app(source, root, args) as (browser, _, media):
                    for state in source.screens(browser.page, media):
                        if state == prepared:
                            break
                    browser.page.wait_for_timeout(1500)  # the app saves the project
                    shutil.copytree(media[0].parent.parent / "project", seed)
            with extension_browser(args.extension) as browser:
                for n, task in enumerate(tasks, 1):
                    plan, start = plans[task.id], seed if task.clips else None
                    with fresh_app(browser, serve, source.ready_selector, task, start) as url:
                        result = follow(
                            browser, url, task, plan, engine.place, known, source.secret, shots
                        )
                    result.ranks = [
                        grading.best_rank(g, plan.candidates, engine.catalog, task.names)
                        for g in task.want
                    ]
                    results.append(result)
                    ends = [f"{'>'.join([*s.clicked, s.status])}{s.landed}" for s in result.steps]
                    verdict = "right" if result.success else "WRONG"
                    print(
                        f"[{n}/{len(tasks)}] {task.id} ({task.where}): {verdict} {ends}", flush=True
                    )
        except Exception as error:  # the server, the browser or the extension failed
            print(f"error: stopped: {type(error).__name__}: {error}", file=sys.stderr)
            return 1
    meta = {
        "app": f"{args.app} {entries[0].version}, a scratch copy with made-up media",
        "date": datetime.now().isoformat(timespec="minutes"),
        "tasks": f"{len(tasks)} of {total} in {tasks_file.name}",
        "plans": note,
        "models": ", ".join(sorted({p.model or "none" for p in plans.values()})),
        "tasks that say something else of the page than the page itself": ", ".join(
            misplaced(results)
        )
        or "none",
    }
    report = args.report_dir / f"{stem}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(grading.render(results, meta), encoding="utf-8", newline="\n")
    for key, value in {**meta, **grading.totals(results)}.items():
        print(f"{key}: {value}")
    print(f"report: {report}")
    return 1 if any(r.leaked for r in results) else 0


def _recipe_book(args: argparse.Namespace, data_dir: Path) -> tuple | None:
    """(path, book, registry entries, defaults, catalog, problems), or None after saying why
    there is nothing to play."""
    from pydantic import ValidationError

    from doclens.core.recipes.model import load, problems, recipe_file

    path = args.file or recipe_file(data_dir, args.app)
    if not path.is_file():
        print(f"no recipes: {path} does not exist", file=sys.stderr)
        return None
    try:
        book = load(path)
    except ValidationError as error:
        print(f"{path} is not a valid recipe file:\n{error}", file=sys.stderr)
        return None
    if book.app != args.app:
        print(f"{path} holds recipes for {book.app}, not {args.app}", file=sys.stderr)
        return None
    try:
        entries, defaults = _registry_for_guide(args.app, data_dir)
    except MissingRegistry as error:
        print(f"error: {error}", file=sys.stderr)
        return None
    catalog = _catalog(args.app, data_dir, entries, defaults)
    wrong = problems(book, {e.ui_id for e in catalog.entries})
    return path, book, entries, defaults, catalog, wrong


def _recipes(args: argparse.Namespace, data_dir: Path) -> int:
    """Each recipe of the app, whether it worked when last played, and any control it names
    that the app's catalog (the registry and the UI graph) lacks."""
    from doclens.core.recipes.checked import checked_file, read_checked

    found = _recipe_book(args, data_dir)
    if found is None:
        return 1
    path, book, entries, _, _, wrong = found
    played = read_checked(checked_file(data_dir, args.app))
    version = entries[0].version
    print(f"{len(book.recipes)} recipes for {book.app} {book.version} in {path}")
    for recipe in book.recipes:
        result = played.results.get(recipe.id) if played else None
        if played is None or result is None:
            state = "not played yet"
        elif played.version != version:
            state = f"played on {played.version}, not on {version}"
        else:
            state = "works" if result.passed else "FAILED when played"
        mark = "BROKEN" if recipe.id in wrong else "ok"
        size = f"{len(recipe.steps)} steps, {len(recipe.asks)} ways to ask"
        print(f"  {mark:6} {recipe.id}: {size}, {state}")
        for problem in wrong.get(recipe.id, []):
            print(f"         {problem}")
    return 1 if wrong else 0


def _recipe_eval(args: argparse.Namespace, data_dir: Path) -> int:
    """Play each recipe on a scratch copy of the app; write which work, and a report."""
    import shutil
    import tempfile
    from datetime import datetime
    from types import SimpleNamespace

    from doclens.core.evals.guide_live import extension_browser, fresh_app
    from doclens.core.evals.recipes_live import graph_selector, play
    from doclens.core.guide.candidates import fill
    from doclens.core.guide.plan import GuideEngine
    from doclens.core.recipes.checked import Checked, checked_file, read_checked, write_checked

    found = _recipe_book(args, data_dir)
    if found is None:
        return 1
    _, book, entries, defaults, catalog, wrong = found
    if wrong:
        print(f"error: fix the broken recipes first: {', '.join(wrong)}", file=sys.stderr)
        return 1
    source = LOCAL_APPS[args.app].registry
    assert source is not None and source.exploring is not None
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    recipes = [r for r in book.recipes if not args.only or r.id in set(args.only)]
    engine = GuideEngine(
        None,  # type: ignore[arg-type]  # a recipe asks no model
        None,  # type: ignore[arg-type]
        APP_TITLES.get(args.app, args.app),
        entries,
        defaults,
        hints=source.hints,
        catalog=catalog,
    )
    known = {
        e.ui_id: (
            fill(e.expected_selector, defaults)
            if e.expected_selector
            else graph_selector(catalog, e.ui_id),
            fill(e.label, defaults),
        )
        for e in catalog.entries
    }
    pressed = {s.control for s in catalog.graph.steps} if catalog.graph else set()
    explored = {i for i, keys in catalog.keys.items() if pressed & set(keys)}
    version = entries[0].version
    out = checked_file(data_dir, args.app)
    before = read_checked(out)
    checked = Checked(
        app=args.app, version=version, date=datetime.now().isoformat(timespec="minutes")
    )
    if before and before.version == version:
        checked.results.update(before.results)  # a run with --only keeps the others
    serve = lambda folder: source.serve(root, folder, args.port or source.default_port)  # noqa: E731
    with tempfile.TemporaryDirectory(prefix="doclens-seed-") as temporary:
        seed = Path(temporary) / "project"
        try:
            if any(r.start == "clips" for r in recipes):
                with _scratch_app(source, root, args) as (browser, _, media):
                    for state in source.screens(browser.page, media):
                        if state == source.exploring.prepared:
                            break
                    browser.page.wait_for_timeout(1500)  # the app saves the project
                    shutil.copytree(media[0].parent.parent / "project", seed)
            with extension_browser(args.extension) as browser:
                for n, recipe in enumerate(recipes, 1):
                    task = SimpleNamespace(id=recipe.id, viewport=None, setup=recipe.setup)
                    start = seed if recipe.start == "clips" else None
                    with fresh_app(browser, serve, source.ready_selector, task, start) as url:
                        result = play(browser, url, recipe, engine, known, explored)
                    checked.results[recipe.id] = result
                    ends = [f"{s.status}:{'ok' if s.worked else 'NO'}" for s in result.steps]
                    verdict = "works" if result.passed else "FAILED"
                    print(f"[{n}/{len(recipes)}] {recipe.id}: {verdict} {ends}", flush=True)
        except Exception as error:  # the server, the browser or the extension failed
            print(f"error: stopped: {type(error).__name__}: {error}", file=sys.stderr)
            write_checked(checked, out)  # what was played stays
            return 1
    write_checked(checked, out)
    report = _recipe_report(args, checked, recipes)
    works = sum(checked.results[r.id].passed for r in recipes)
    print(f"{works} of {len(recipes)} recipes work; results: {out}")
    print(f"report: {report}")
    return 0 if works == len(recipes) else 1


def _working_recipes(app: str, data_dir: Path, version: str, retriever):
    """A finder over the app's working recipes, or None (and why, on stderr)."""
    from pydantic import ValidationError

    from doclens.core.recipes.model import load, recipe_file

    path = recipe_file(data_dir, app)
    if not path.is_file():
        return None
    try:
        book = load(path)
    except (ValidationError, ValueError) as error:
        print(f"recipes not used: {path} is not valid: {error}", file=sys.stderr)
        return None
    finder = _recipe_finder(app, data_dir, book, version, retriever)
    print(
        f"recipes    {len(finder.recipes)} of {len(book.recipes)} worked when played",
        file=sys.stderr,
    )
    return finder


def _recipe_finder(app: str, data_dir: Path, book, version: str, retriever, **tuning):
    """A finder over the recipes that worked on this version, reading with the retriever's
    own reranker and embedder."""
    from doclens.core.recipes.checked import checked_file, read_checked, working
    from doclens.core.recipes.find import RecipeFinder

    recipes = working(book.recipes, read_checked(checked_file(data_dir, app)), version)
    embed = lambda texts: [e.dense for e in retriever.embedder.embed_documents(texts)]  # noqa: E731
    return RecipeFinder(recipes, retriever.reranker, embed, **tuning)


def _recipe_match(args: argparse.Namespace, data_dir: Path) -> int:
    """Which recipe each eval question finds, if any; scored once, graded at many bars."""
    import json
    import time
    from datetime import datetime

    from doclens.core.evals import recipe_match, wording
    from doclens.core.evals.match import load_tasks
    from doclens.core.recipes.find import BAR, MARGIN

    found = _recipe_book(args, data_dir)
    if found is None:
        return 1
    _, book, entries, *_ = found
    version = entries[0].version
    tasks = load_tasks(args.tasks or EVALS_DIR / args.app / "match.toml")
    cases = wording.cases_from_file(args.wording or EVALS_DIR / args.app / "wording.toml", tasks)
    retriever = _retriever(args.app, data_dir, None)
    finder = _recipe_finder(args.app, data_dir, book, version, retriever)
    if not finder.recipes:
        print(
            f"error: no recipe has worked on {version}; run: doclens recipe-eval", file=sys.stderr
        )
        return 1
    ids = {r.id for r in finder.recipes}
    bar = BAR if args.bar is None else args.bar
    margin = MARGIN if args.margin is None else args.margin
    rewriter = (
        _rewriter(args, data_dir, APP_TITLES.get(args.app, args.app)) if args.rewrite else None
    )
    kept = data_dir / "evals" / f"{args.app}-recipe-match-rewrites.json"
    rewrites = json.loads(kept.read_text(encoding="utf-8")) if kept.is_file() else {}
    finder.find(cases[0].question)  # the recipes' vectors are made once, outside the timing
    outcomes = []
    for n, case in enumerate(cases, 1):
        began = time.perf_counter()
        result = finder.find(case.question)
        seconds = time.perf_counter() - began
        rewritten = None
        if rewriter is not None and not recipe_match._clear(result, bar, margin):
            if case.question not in rewrites:
                made = rewriter.rewrite(case.question)
                if made is None and rewriter.failed and "every model" in rewriter.failed:
                    print(
                        f"error: stopped at {n} of {len(cases)}: {rewriter.failed}", file=sys.stderr
                    )
                    return 1  # the rewrites made so far are kept
                rewrites[case.question] = list(made.texts) if made else []
                kept.parent.mkdir(parents=True, exist_ok=True)
                kept.write_text(
                    json.dumps(rewrites, indent=1, ensure_ascii=False), encoding="utf-8"
                )
            rewritten = finder.find(case.question, rewrites[case.question])
        want = case.task if case.task in ids else None
        outcome = recipe_match.Outcome(case, want, result, seconds, rewritten)
        outcomes.append(outcome)
        print(
            f"[{n}/{len(cases)}] {case.task} ({case.kind}): {outcome.grade(bar, margin)}",
            flush=True,
        )
    meta = {
        "app": f"{args.app} {version}",
        "date": datetime.now().isoformat(timespec="minutes"),
        "recipes": f"{len(finder.recipes)} that worked when played",
        "finder": f"{finder.shortlist} nearest by meaning (bge-m3), read by the reranker",
        "rewrite": "on, when the question alone fits no recipe" if rewriter else "off",
    }
    report = args.report_dir / f"{args.app}-{datetime.now():%Y%m%d-%H%M}-recipe-match.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    text = recipe_match.render(outcomes, bar, margin, meta)
    report.write_text(text, encoding="utf-8", newline="\n")
    for kind, some in recipe_match.by_kind(outcomes).items():
        print(f"{kind:12} {len(some):3}  {recipe_match.tally(some, bar, margin)}")
    print(f"report: {report}")
    return 0


def _recipe_report(args: argparse.Namespace, checked: Any, recipes: list) -> Path:
    """A Markdown table of each recipe played, step by step: control ids, no doc text."""
    from datetime import datetime

    def cell(step: Any) -> str:
        notes = []
        if step.landed is False:
            notes.append("ring not on it")
        if step.held:
            notes.append(f"not pressed: {step.held}")
        if step.check is False:
            notes.append("check did not come true")
        way = " > ".join([*step.opened, step.status])
        extra = f" ({'; '.join(notes)})" if notes else ""
        return f"{'ok' if step.worked else 'NO'} `{step.control or 'keys'}`: {way}{extra}"

    works = sum(checked.results[r.id].passed for r in recipes)
    lines = [
        "# Recipes played on the app",
        "",
        f"- app: {args.app} {checked.version}, a scratch copy with made-up media",
        f"- date: {checked.date}",
        f"- recipes: {len(recipes)}; work: {works}",
        "",
        "| Recipe | Start | Result | Time | Steps |",
        "|---|---|---|---|---|",
    ]
    for recipe in recipes:
        result = checked.results[recipe.id]
        steps = "<br>".join(cell(s) for s in result.steps) or (result.error or "")
        verdict = "works" if result.passed else "FAILED"
        lines.append(
            f"| {recipe.id} | {recipe.start} | {verdict} | {result.seconds:.1f} s | {steps} |"
        )
    args.report_dir.mkdir(parents=True, exist_ok=True)
    path = args.report_dir / f"{args.app}-{datetime.now():%Y%m%d-%H%M}-recipes.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def _explore(args: argparse.Namespace, data_dir: Path) -> int:
    """Explore a scratch copy of the app, then walk the graph again in another one."""
    from datetime import datetime

    from doclens.core.uigraph import model
    from doclens.core.uigraph.explore import Explorer, Guard, Walker, replay
    from doclens.core.uigraph.report import render, totals

    if args.add:
        return _add_recording(args.app, args.add, data_dir)
    source = LOCAL_APPS[args.app].registry
    assert source is not None and source.exploring is not None
    how = source.exploring
    root = _repo_root(args.app, args.repo)
    if root is None:
        return 1
    registry = source.build(root)
    version = registry.version
    entries = [e for e in registry.entries if e.expected_selector]
    defaults = source.defaults()
    marks = {e.ui_id: e.expected_selector.format_map(defaults) for e in entries}

    def files(folder: Path) -> dict[str, int]:
        """The scratch folder's files. The server's log and the open project may be written."""
        return {
            str(p.relative_to(folder)): p.stat().st_size
            for p in folder.rglob("*")
            if p.is_file() and p.name != "server.log"
        }

    def prepare(browser, url: str, media: list[Path]) -> Walker:
        for state in source.screens(browser.page, media):
            if state == how.prepared:
                break
        browser.page.wait_for_timeout(1500)  # the app saves the project
        send = lambda message: browser.send(url, message)  # noqa: E731
        return Walker(browser.page, send, url, source.ready_selector)

    def say(line: str) -> None:
        print(line, flush=True)

    began = datetime.now()
    try:
        with _scratch_app(source, root, args) as (browser, url, media):
            walker, folder = prepare(browser, url, media), media[0].parent.parent
            before = files(folder)
            with Guard(browser.page, url, how.policy) as guard:
                found = Explorer(
                    walker,
                    guard,
                    how.policy,
                    lambda: how.project(url),
                    lambda start: model.UiGraph.model_construct(
                        app=args.app, version=version, start=start
                    ),
                    areas=how.areas,
                    marks=list(marks.values()),
                    private=source.secret,
                    say=say,
                ).run()
            after = files(folder)
        graph = model.UiGraph.model_validate(found.graph.model_dump())
        graph.known = {
            ui_id: tuple(sorted(found.marks[css]))
            for ui_id, css in marks.items()
            if css in found.marks
        }
        took = datetime.now() - began
        if found.stopped:
            print(f"STOPPED: {found.stopped}", flush=True)
        with _scratch_app(source, root, args) as (browser, url, media):
            walker = prepare(browser, url, media)
            with Guard(browser.page, url, how.policy):
                again = replay(walker, graph, say)
    except Exception as error:  # the server, the browser or the extension failed
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    path = model.graph_file(data_dir, args.app, version)
    leaked = sorted(str(c) for c in graph.controls.values() if source.secret in c.model_dump_json())
    missing = sorted(before.keys() - after.keys())
    if not found.stopped and not leaked:
        model.write(graph, path)
    meta = {
        "app": f"{args.app} {version}, a scratch copy with made-up media",
        "date": began.isoformat(timespec="minutes"),
        "time": f"{took.seconds // 60} min {took.seconds % 60} s",
        "ended early": found.stopped or "no",
        "files of the scratch project that went missing": ", ".join(missing) or "none",
        "new files in it": ", ".join(sorted(after.keys() - before.keys())) or "none",
        "user text found in the graph": f"in {', '.join(leaked)}" if leaked else "none",
    }
    report = args.report_dir / f"{args.app}-{began:%Y%m%d-%H%M}-explore.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    named = {e.ui_id: (marks[e.ui_id], e.label, e.area) for e in entries}
    report.write_text(render(found, again, named, how.areas, meta), encoding="utf-8", newline="\n")
    for key, value in {**meta, **totals(found, again, named)}.items():
        print(f"{key}: {value}")
    print(f"graph: {path if path.exists() else 'not written'}")
    print(f"report: {report}")
    return 1 if found.stopped or leaked or missing else 0


def _serve(args: argparse.Namespace, data_dir: Path) -> int:
    from doclens.core.serve.api import build_api
    from doclens.core.serve.http import load_or_create_token, make_server
    from doclens.providers.config import ConfigError

    token_path = data_dir / TOKEN_FILE
    token = load_or_create_token(token_path)
    if args.show_token:
        print(token)
        return 0
    try:
        retriever = _retriever(args.app, data_dir, args.agent_weight)
        # One engine, so both routes share one router and its per-minute pacing.
        guides, chain = _engine(args, data_dir, retriever, guide=True, recipes=not args.no_recipes)
    except (ConfigError, MissingRegistry) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    guide = lambda app, question, page: guides.guide(app, question, page=page)  # noqa: E731
    api = build_api({args.app}, guides.answer, guide, {"models": chain})
    try:
        server = make_server(api, token, args.port, origins=args.origin)
    except OSError as error:
        print(f"error: cannot listen on 127.0.0.1:{args.port}: {error.strerror}", file=sys.stderr)
        return 1
    print(f"DocLens API on http://127.0.0.1:{args.port} for {args.app}; models: {', '.join(chain)}")
    print(f"token file: {token_path} (print it with: doclens serve --show-token)")
    print("Ctrl+C stops it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _answer(args: argparse.Namespace, data_dir: Path) -> int:
    from doclens.core.llm.router import AllModelsFailed
    from doclens.providers.config import ConfigError

    try:
        engine, _ = _engine(args, data_dir, _retriever(args.app, data_dir, args.agent_weight))
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    try:
        answer = engine.answer(args.app, args.question)
    except AllModelsFailed as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if not answer.sources:
        print(f"nothing indexed for {args.app}; run: doclens index {args.app}", file=sys.stderr)
        return 1
    print(answer.text or "(no answer)")
    print()
    for n in answer.citations:
        chunk = answer.sources[n - 1].chunk
        print(f"[{n}] {' > '.join(chunk.breadcrumb)}")
        print(f"    {chunk.source_url}")
    if answer.unsupported:
        print(f"\nwarning: not found in the docs: {', '.join(answer.unsupported)}")
    if answer.miscited:
        print(f"\nwarning: found only in uncited excerpts: {', '.join(answer.miscited)}")
    detail = f"{answer.status}; {answer.reason}" if answer.reason else answer.status
    print(f"\n({detail}; model {answer.model or 'none'}; tries {answer.tries})", file=sys.stderr)
    return 0 if answer.status != "failed" else 1


def _eval(args: argparse.Namespace, data_dir: Path) -> int:
    from datetime import datetime

    from doclens.core.evals import qa
    from doclens.core.llm.router import AllModelsFailed
    from doclens.core.retrieval.retriever import CANDIDATES
    from doclens.providers.config import ConfigError

    cases_file = args.cases or EVALS_DIR / args.app / "qa.toml"
    app, cases = qa.load_cases(cases_file)
    if app != args.app:
        print(f"error: {cases_file} is for {app}, not {args.app}", file=sys.stderr)
        return 1
    if args.only:
        cases = [c for c in cases if c.id in args.only]
    retriever = _retriever(args.app, data_dir, args.agent_weight)

    def retrieve(question: str):
        return retriever.retrieve(args.app, question, CANDIDATES, args.top)

    answer = None
    chain: list[str] = []
    if not args.retrieval_only:
        try:
            engine, chain = _engine(args, data_dir, retriever)
        except ConfigError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        answer = engine.answer_from

    def progress(n: int, result) -> None:
        rank = "n/a" if not result.answerable else (result.gold_rank or "miss")
        status = f" {result.status}" if result.status else ""
        print(f"[{n}/{len(cases)}] {result.id}: gold rank {rank}{status}", file=sys.stderr)

    try:
        results = qa.run(cases, retrieve, answer, progress)
    except AllModelsFailed as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    summary = qa.summarise(results, args.top)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    kind = "retrieval" if args.retrieval_only else "answers"
    meta = {
        "date": datetime.now().isoformat(timespec="minutes"),
        "cases file": str(cases_file.relative_to(REPO_ROOT))
        if cases_file.is_relative_to(REPO_ROOT)
        else str(cases_file),
        "graded": kind,
        "model chain (fallback order)": ", ".join(chain) or "none",
        "agent weight": str(args.agent_weight if args.agent_weight is not None else 0.85),
    }
    report = qa.render(args.app, summary, results, meta)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.report_dir / f"{args.app}-{stamp}-{kind}.md"
    report_path.write_text(report, encoding="utf-8")
    qa.write_json(data_dir / "evals" / f"{args.app}-{stamp}-{kind}.json", summary, results, meta)
    print(report)
    print(f"report: {report_path}", file=sys.stderr)
    if summary.recall_at_k < RECALL_FLOOR:
        print(
            f"STOP: recall@{args.top} is {summary.recall_at_k:.1%}, below {RECALL_FLOOR:.0%}",
            file=sys.stderr,
        )
        return 2
    return 0


def _ask(args: argparse.Namespace, data_dir: Path) -> int:
    from doclens.core.retrieval.index import SearchFilter
    from doclens.core.retrieval.retriever import AUDIENCE_WEIGHTS, CANDIDATES, Retriever
    from doclens.providers.local.bge import BgeReranker

    weights = dict(AUDIENCE_WEIGHTS)
    if args.agent_weight is not None:
        weights["agent"] = args.agent_weight
    where = SearchFilter(tuple(args.versions), tuple(args.audience), tuple(args.area))
    retriever = Retriever(
        _chunk_index(data_dir, args.app), BgeReranker(data_dir / "models"), weights
    )
    pool = args.candidates or CANDIDATES
    ranked = retriever.retrieve(args.app, args.question, pool, args.top, where)
    if not ranked:
        filtered = " matching the filters" if where.to_qdrant() else ""
        print(
            f"nothing indexed for {args.app}{filtered}; run: doclens index {args.app}",
            file=sys.stderr,
        )
        return 1
    for position, item in enumerate(ranked, 1):
        chunk = item.chunk
        body = chunk.text.split("\n\n", 1)[-1]
        preview = " ".join(body.split())[:160]
        tags = " · ".join(t for t in (chunk.audience, chunk.ui_area) if t)
        weighted = f" -> {item.score:.3f}" if item.score != item.rerank_score else ""
        print(
            f"{position}. score {item.rerank_score:.3f}{weighted}  "
            f"(hybrid rank {item.hybrid_rank}){'  ' + tags if tags else ''}"
        )
        print(f"   {' > '.join(chunk.breadcrumb)}")
        print(f"   {chunk.source_url}")
        print(f"   {preview}")
    return 0
