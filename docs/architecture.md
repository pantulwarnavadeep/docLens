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

Trade-offs are recorded in [DECISIONS.md](../DECISIONS.md).
