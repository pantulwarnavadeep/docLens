# Architecture

Outline only. It grows with each phase.

```mermaid
flowchart LR
  Docs[Product docs] --> Ingest --> Qdrant[(Qdrant: chunks)]
  Ingest --> Map[UI action map] --> SQLite[(SQLite)]
  User[Extension or overlay] --> API --> Answer[Answer engine]
  Qdrant --> Answer
  SQLite --> Answer
  Answer --> User
```

Guide and Auto mode run one loop: plan, ground, act, verify. Grounding tries the
accessibility tree, then vision, then a text-only instruction.

## Ingestion

1. **Discover** pages from llms.txt, then the sitemap, then nav links.
2. **Fetch** them while obeying robots.txt, a rate limit and a domain allowlist.
3. **Extract** Markdown: the site's own if published, otherwise Trafilatura. If a
   page has no static content, Crawl4AI renders it first.
4. **Store** pages in SQLite, writing only those whose content hash changed.
5. **Chunk** by heading into 300-800 tokens, each starting with breadcrumb and URL.

## Retrieval

Each app has its own Qdrant collection. Every chunk is stored with a dense
vector and a sparse (keyword weight) vector from bge-m3, plus its provenance:
app, version, source URL and breadcrumb.

A question is embedded the same way. Qdrant takes the top 30 from each vector
type and fuses them by reciprocal rank. bge-reranker-v2-m3 then scores each of
the 30 against the question and keeps the best 6.

The embedder and reranker sit behind the `Embedder` and `Reranker` interfaces in
`doclens.interfaces`, so cloud models can replace them.

## UI action maps

Claude reads each page (pages over 60,000 characters in parts split at headings)
and returns JSON in a fixed schema: tasks, each with steps that carry a label,
a menu path, a shortcut and an element type. Structured outputs constrain the
shape; the backend still treats the reply as untrusted:

1. It must parse and validate against the `UIAction` schema.
2. Every menu path label and shortcut must appear in the text Claude was given.
   A null is allowed; an invented label is not.
3. A part that fails is retried once with the errors listed; if it fails again,
   all its actions are dropped and the page is marked invalid.

Maps are stored per page in SQLite with the page's content hash and the model
used, so only changed pages are extracted again. `doclens manifest` merges them,
removes duplicate tasks, and writes `manifest.json` (app, domains, version, crawl
date, summary, nav map) and `ui_actions.json`.

The model sits behind the `JsonGenerator` interface.

Trade-offs are recorded in [DECISIONS.md](../DECISIONS.md).
