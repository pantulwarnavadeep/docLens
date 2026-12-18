# Decisions

Newest last. Each entry records the choice and what it costs.

| # | Phase | Decision | Trade-off |
|---|---|---|---|
| 1 | 0 | Claude Code docs for Phases 1-6; add a web app (draw.io proposed) before Phase 7 | Claude Code is mostly not a web UI, so the cursor needs a second pack. draw.io's docs and robots.txt are still to be checked |
| 2 | 0 | Compute roles and labels from the DOM in Ask and Guide; attach `chrome.debugger` only in Auto | Avoids Chrome's warning bar, but is less faithful than Chrome's own accessibility tree |
| 3 | 0 | Privacy toggle off: verify steps in the browser, no vision fallback. On: also use screenshots | Verification is weaker with the toggle off |
| 4 | 0 | Use a docs site's own Markdown when published; Crawl4AI + Trafilatura as the HTML fallback | The HTML path needs its own tests, since the first app does not exercise it |
| 5 | 0 | Self-host Langfuse as an optional Compose profile, added in Phase 4 | Traces stay local, at the cost of several extra services |
| 6 | 0 | Use `app`, `version`, `source_url` on both Chunk and UIAction | Differs from the original field names `url` and `app_version` |
| 7 | 0 | `menu_path` and `shortcut` are nullable; add a `command` element type | Consumers must handle nulls, but the model is never pushed to invent a path |
| 8 | 0 | promptfoo for evals, not Ragas | Ragas 0.4.4 installs LangChain, which is ruled out. promptfoo adds Node to the eval tooling |
| 9 | 0 | Pin exact versions and add each dependency in the phase that first uses it | Upgrades are manual |
| 10 | 0 | Publish Qdrant on 127.0.0.1 only | Other machines cannot reach it, which is intended because it has no authentication |
| 11 | 0 | Reject unknown fields in every schema | Adding a field means updating the schema first |
| 12 | 1 | Skip the Claude Code changelog, and read only the product version from it | "When was X added?" cannot be answered. Indexing 1.7 MB of release notes would crowd out current instructions |
| 13 | 1 | Store cleaned pages in SQLite and derive chunks on demand | Chunks are recomputed (under 30 s for 228 pages), but chunking can change without a new crawl |
| 14 | 1 | A page's `version` is the product version when its current content was first seen | Unchanged pages keep an older version, so a product release does not force a full re-index |
| 15 | 1 | Count chunk sizes with the bge-m3 tokenizer, including the breadcrumb and URL | Sizes match the embedder, but must be rechecked if it is swapped |
| 16 | 1 | Split oversized tables and code, repeating the table header or code fence | Slight duplication, but every chunk stands alone |
| 17 | 1 | Unwrap tables from layout divs before running Trafilatura | Works around Trafilatura 2.4.0 silently dropping them, including shortcut tables |
| 18 | 1 | If more than half the known pages vanish from the index, delete nothing | A real mass removal needs manual cleanup, but a broken index cannot wipe the store |
| 19 | 1 | Pages that redirect off the allowed domains are skipped | `claude-tag` moved to claude.com and is not covered |
| 20 | 1 | Pin tokenizers 0.23.3, not 1.0.0 | transformers 5.27.1 requires `<0.24` |
| 21 | 2 | Put PyTorch, FlagEmbedding and transformers in an optional `ml` extra | CI stays fast and GPU-free; retrieval tests use stand-in models, so CI never runs the real ones |
| 22 | 2 | PyTorch 2.16.0 from the CUDA 13.2 index on Windows, the CPU index elsewhere | The only CUDA build published for this version; Linux and Docker run on CPU until changed |
| 23 | 2 | Fuse dense and sparse candidates with reciprocal rank fusion, 30 each | Needs no score calibration between the two, but ignores how confident each side is |
| 24 | 2 | Skip re-embedding unless a page's hash or the `index_version` (embedder + chunker) changed | Qdrant's own payload is the record of what is indexed, so it cannot drift from a separate table |
| 25 | 2 | Reranker scores normalised to 0-1 with a sigmoid | Gives Phase 4 a threshold for "not in the docs" |
| 26 | 2 | Download only the PyTorch weights of bge-m3, not its ONNX copy | Saves 2.3 GB |
| 27 | 3 | Claude Opus 5.5 at medium effort extracts action maps, with the server-side refusal fallback on | Highest quality at a few cents a page; `--effort` trades cost against care |
| 28 | 3 | Structured outputs for the shape, then Pydantic validation in code | The API's schema cannot express min lengths, so the code enforces them |
| 29 | 3 | Reject any action whose menu label or shortcut is not in the page text | Paraphrased labels are lost, but invented ones never reach the cursor |
| 30 | 3 | If one action in a part fails after the retry, drop the whole part | Loses the good actions in that part, but never ships output that failed validation |
| 31 | 3 | Split pages over 60,000 characters at H2, H3, blank lines, then lines | Keeps replies small; a table split by lines loses its header in later parts (two pages) |
| 32 | 3 | Do not cache pages during extraction (optional `cache_document`) | A cache write costs 1.25x, so it only pays if over ~25% of parts need the retry; the system prompt alone is below the cacheable minimum. Phase 4 answers, which reuse a large prefix, will cache |
| 33 | 3 | Deduplicate actions by task and steps, keeping the one from the first URL | Two pages describing the same task differently both stay |
