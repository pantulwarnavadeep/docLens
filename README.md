# DocLens Guide

DocLens learns a software product's official documentation, answers questions
while you use that product, and points a guide cursor at the right control.

**Status:** Phase 3 (UI action maps). It can find the doc passages that answer
a question and list what to click or type for each documented task, but does
not write answers yet.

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

To extract UI action maps, Claude needs credentials on this machine: run
`ant auth login`, or set `ANTHROPIC_API_KEY` in the environment. The key is used
only by the backend.

```sh
uv run doclens actions claude-code --sample 20   # try 20 random pages first
uv run doclens actions claude-code               # then the rest
uv run doclens manifest claude-code              # writes data/apps/claude-code/
```

`actions` prints the share of pages whose map passed validation, the token use
and cost, and ten random actions to spot-check against their pages.

Crawling, indexing and extraction again only process pages whose content changed. Crawled docs stay in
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
| `backend/` | Ingestion, retrieval, answers and the API |
| `extension/` | Browser extension (Phase 6) |
| `overlay/` | Desktop overlay (Phase 9) |
| `evals/` | Question sets and reports (Phase 4) |
| `data/` | Local crawls and packs, never committed |

Decisions and their trade-offs are in [DECISIONS.md](DECISIONS.md).
