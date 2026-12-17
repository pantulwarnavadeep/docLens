# DocLens Guide

DocLens learns a software product's official documentation, answers questions
while you use that product, and points a guide cursor at the right control.

**Status:** Phase 0 (setup). There is nothing to use yet.

## Set up

You need Docker and [uv](https://docs.astral.sh/uv/).

```sh
docker compose up -d --wait    # Qdrant on http://127.0.0.1:6333
cd backend
uv sync
uv run pytest
```

To use another port, copy `.env.example` to `.env` and change it there.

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
