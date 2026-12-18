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
| 34 | D0 | FableCut becomes the primary app; Claude Code stays as a second app adapter | Work on the Claude Code action maps is parked on branch `phase3-claude-code-actions` |
| 35 | D0 | Keep third-party repos outside the project (`A:\external\`), with `.gitignore` guards for `/FableCut-main/`, `/external/` and `*.zip` | Paths to the clone are configured, not relative; a zip can never be committed from this repo |
| 36 | D0 | Split the backend into `core` (product- and model-independent), `providers` (model implementations) and `apps` (one adapter per product) | Imports changed everywhere; adding a product or model no longer touches the core |
| 37 | D0 | The web crawler (fetch, discover, extract, render, crawl) lives in `apps/claude_code` for now | Moves to a shared web source when a second web-docs app needs it |
| 38 | D0 | `content_hash` moves from the crawler to `core/ingest/hashing.py`; the bge-m3 tokenizer moves to `providers/local` | Every app hashes the same way; token counting stays tied to the embedder it measures for |
| 39 | Plan | Groq is the primary cloud LLM, OpenRouter (free models) the secondary, Ollama the local option; bge-m3 and the reranker stay local. Replaces the original "Claude API" rule | Free tiers have tight daily limits and weaker structured-output support (strict JSON schema only on some models), so every reply is validated in code |
| 40 | Plan | Cloud, Local and Hybrid modes, Hybrid by default; paid models only with `allow_paid = true`; rate limits come from config, not code | More configuration to keep right; a run can stall on free limits instead of spending money |
| 41 | Plan | Auto mode acts only through synthetic clicks and keys; FableCut's REST API is read-only (`GET /api/project`, `/package.json`) for verification and version detection | Slower and less exact than editing through the API, but Auto does exactly what Guide shows |
| 42 | Plan | DOM first, vision only for canvas areas (monitor, ruler, meters, scopes) | Timeline clips and the playhead are DOM, so most targets need no screenshots |
