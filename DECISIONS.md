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
| 43 | D1 | FableCut docs come from a local clone of the tagged release (`FABLECUT_REPO`), never from the website | Needs the clone on disk; the docs match exactly the version that runs locally |
| 44 | D1 | One stored page per README `##`, CLAUDE.md `##`/`###`, studio.md `###`, changelog release and shortcut group (105 for v1.24.0) | Small sections give 28 short chunks, but a change re-indexes only its own section |
| 45 | D1 | Cite fablecut.space/docs pages when build.js publishes the section (anchor only if the id exists in the page), otherwise a GitHub link pinned to the tag | Two link styles; a link never points at an anchor that does not exist |
| 46 | D1 | Tag each chunk `audience` user or agent: README user sections are user, CLAUDE.md and agent README sections are agent | A fixed map per README section; unlisted sections default to user. Ranking uses it from D3 |
| 47 | D1 | Tag each chunk with a `ui_area` from keyword rules (`areas.py`); the chunk's own heading decides before body text | Rules, not a model: cheap and repeatable, but some Studio setup sections land in the wrong area. Checked in D4 evals |
| 48 | D1 | A change to title, source path or audience alone keeps the page's version and fetch time | Only a content change marks a page as new in a release |
| 49 | D1 | Add `source_path` and `audience` to the pages table with an in-place `ALTER TABLE` | No migration tool; existing stores keep working |
| 50 | D1 | Local apps add `areas-<rules version>` to `index_version`; web apps keep the old value | Changing area rules re-embeds FableCut only; Claude Code's index is untouched |
| 51 | D1 | The CLI reads `.env` at the repo root itself; set variables win, empty values are skipped, values are never printed | No python-dotenv dependency, but only plain `KEY=value` lines are supported |
| 52 | D2 | Build the registry from the clone on demand (index.html, app.js menu builders and Inspector templates, the shortcuts dialog); write it to `data/registry/<app>-<version>.json` for later steps | Parsers are tied to FableCut's code style, so a release that restyles app.js needs parser fixes. The tests fail loudly when that happens |
| 53 | D2 | Command search (Ctrl/Cmd+K) gets no parser of its own | It lists the page's own buttons, tabs, settings and shortcuts at run time, all of which the other parsers already read |
| 54 | D2 | Track-header controls, which app.js builds at run time, come from a hand-reviewed `controls.toml`; each entry names text that must stay in app.js | Four entries are written by hand, not parsed; a FableCut release that drops the text fails the build instead of going stale |
| 55 | D2 | `destructive.toml` holds reviewed regex rules over label and tooltip; a `safe` rule wins over a `destructive` one | Errs towards asking (Trim to IN/OUT counts as destructive). Rules, not a model, so the result is repeatable |
| 56 | D2 | Coverage counts list items in the README's user sections. Steps are bold names and `<kbd>` keys; a bold lead-in title, bold runs over five words and mouse gestures are not steps | A heuristic: some unresolved "steps" are option values or emphasis, so the 56% understates what Guide can point at. The unresolved list is in the report for review |
| 57 | D2 | The live check runs FableCut itself (`node server.js` on 127.0.0.1:7787 with `data/fablecut-test`), reads names through Playwright's aria snapshot, and never clicks or types | Entries in menus, the Inspector and shortcuts cannot be checked on an empty project; they wait for the scripted tasks in D5 |
| 58 | D2 | Add `UIEntry` to the schemas and the element types `slider`, `shortcut` and `section` | Field is `element_type`, as on `UIStep`, not the plan's `type` |
| 59 | D3 | Each side of hybrid search fetches 60 candidates; all fused points come back and are cut to 30 by score, ties broken by chunk id | Fixes `ask` results changing between runs (Qdrant returns equal fused scores in no fixed order). The deeper pool also lets a chunk found by both sides count both, so a few Claude Code rankings moved |
| 60 | D3 | Keyword payload indexes on `chunk.version`, `chunk.audience` and `chunk.ui_area`, added to existing collections on the next `index` run | Filters stay fast on the Qdrant server; in-memory Qdrant (tests) ignores indexes |
| 61 | D3 | Final order is the reranker score times an audience weight (agent 0.85, user 1); the raw reranker score is kept for the D4 "not in the docs" threshold | A clearly better agent-manual chunk still wins, as for "how do I export a video?" (agent 0.925 → 0.786 still beats the README's 0.628). D4 evals tune the weight |
| 62 | D3 | The version filter matches the version in which a chunk's content first appeared (decision 14), not "valid in version X" | Answers "what changed in 1.24.0?"; filtering to "everything true in 1.24.0" needs no filter, since the index holds only the current pack |
| 63 | D3 | `ask` defaults to `fablecut`; Claude Code needs `--app claude-code` | FableCut is the primary app now |
