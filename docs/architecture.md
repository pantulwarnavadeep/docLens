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

Trade-offs are recorded in [DECISIONS.md](../DECISIONS.md).
