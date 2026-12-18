# DocLens Guide

DocLens learns a software product's official documentation, answers questions
while you use that product, and points a guide cursor at the right control.

**Status:** Phase 2 (retrieval). It can find the doc passages that answer a
question, but does not write answers yet.

## Set up

You need Docker and [uv](https://docs.astral.sh/uv/).

```sh
docker compose up -d --wait    # Qdrant on http://127.0.0.1:6333
cd backend
uv sync
uv run pytest
```

To use another port, copy `.env.example` to `.env` and change it there.

## Learn an app's docs

Run these in `backend/`:

```sh
uv run playwright install chromium    # once, for pages that need JavaScript
uv run doclens crawl claude-code      # about 4 minutes, one request per second
uv run doclens chunks claude-code     # chunk the stored pages and report sizes
```

Then index them and search. The `ml` extra adds PyTorch and the local models
(several GB). It uses an NVIDIA GPU when one is available, otherwise the CPU.

```sh
uv sync --extra ml
uv run doclens index claude-code      # embeds every chunk into Qdrant
uv run doclens ask "how do I open settings?"
```

FableCut is read from a local clone of its repository (README, CLAUDE.md, the Studio
guide, the changelog and the shortcuts dialog). Point `FABLECUT_REPO` in `.env` at the
folder holding its `package.json`, or pass `--repo`:

```sh
uv run doclens ingest fablecut        # store one page per docs section
uv run doclens chunks fablecut        # sizes, audience and UI-area counts
uv run doclens index fablecut
uv run doclens ask --app fablecut "how do I export a video?"
```

Crawling, ingesting and indexing again only process pages whose content changed. Crawled docs stay in
`data/` for your own use. Do not redistribute them.

## Checks

CI runs these in `backend/`:

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## Layout

| Folder | Contents |
|---|---|
| `backend/` | Ingestion, retrieval, answers and the API: `core/`, `providers/`, `apps/` (see [architecture](docs/architecture.md#code-layout)) |
| `extension/` | Browser extension (Phase 6) |
| `overlay/` | Desktop overlay (Phase 9) |
| `evals/` | Question sets and reports (Phase 4) |
| `data/` | Local crawls and packs, never committed |

Decisions and their trade-offs are in [DECISIONS.md](DECISIONS.md).
