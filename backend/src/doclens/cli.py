"""Command line entry point."""

import argparse
import asyncio
import io
import logging
import os
import statistics
import sys
from collections import Counter
from pathlib import Path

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
    ask_parser.add_argument("--candidates", type=int, default=30)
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
    parser.add_argument("--top", type=int, default=6, help="excerpts given to the model")
    parser.add_argument("--min-score", type=float, help="below this best score: not in docs")
    parser.add_argument("--agent-weight", type=float, help="score weight for agent docs")


def _retriever(app: str, data_dir: Path, agent_weight: float | None):
    from doclens.core.retrieval.retriever import AUDIENCE_WEIGHTS, Retriever
    from doclens.providers.local.bge import BgeReranker

    weights = dict(AUDIENCE_WEIGHTS)
    if agent_weight is not None:
        weights["agent"] = agent_weight
    return Retriever(_chunk_index(data_dir, app), BgeReranker(data_dir / "models"), weights)


def _engine(args: argparse.Namespace, data_dir: Path, retriever):
    from doclens.core.answer.engine import MIN_SCORE, AnswerEngine
    from doclens.core.llm.ledger import UsageLedger
    from doclens.providers.config import build_router, load_config

    router, notes = build_router(
        load_config(), "answer", UsageLedger(data_dir / "llm_usage.sqlite"), mode=args.mode
    )
    for note in notes:
        print(f"model skipped: {note}", file=sys.stderr)
    min_score = MIN_SCORE if args.min_score is None else args.min_score
    engine = AnswerEngine(
        retriever, router, APP_TITLES.get(args.app, args.app), top_k=args.top, min_score=min_score
    )
    return engine, [m.name for m in router.chain]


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
        return retriever.retrieve(args.app, question, 30, args.top)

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
        "models": ", ".join(chain) or "none",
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
    from doclens.core.retrieval.retriever import AUDIENCE_WEIGHTS, Retriever
    from doclens.providers.local.bge import BgeReranker

    weights = dict(AUDIENCE_WEIGHTS)
    if args.agent_weight is not None:
        weights["agent"] = args.agent_weight
    where = SearchFilter(tuple(args.versions), tuple(args.audience), tuple(args.area))
    retriever = Retriever(
        _chunk_index(data_dir, args.app), BgeReranker(data_dir / "models"), weights
    )
    ranked = retriever.retrieve(args.app, args.question, args.candidates, args.top, where)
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
