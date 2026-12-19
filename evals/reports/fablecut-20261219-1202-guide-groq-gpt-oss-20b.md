# fablecut guide eval: model plans

- app: fablecut
- date: 2026-12-19T12:04
- tasks file: guide.toml
- coverage: 28 of 49 tasks (PARTIAL)
- plans: fablecut-20261219-1130-guide-groq-gpt-oss-20b-plans.json
- browser: Playwright Chromium, headless

| Metric | Value |
|---|---|
| Tasks | 28 |
| Complete task success | 71.4% |
| Control identification (expected steps named, in order) | 81.6% |
| Step correctness (planned controls expected or allowed) | 89.6% |
| Cursor positioning accuracy (cursors on their control) | 87.5% |
| Pointing recall (available expected controls shown) | 100.0% |
| No cursor when the control is unavailable | 87.5% |
| Unsupported questions rejected | n/a |
| Supported questions wrongly rejected | 0 |
| Steps scrolled into view | 0 |
| Destructive steps | 3 steps, all flagged |
| Retrieval latency per task | median 1.7 s, p90 1.9, max 2.0 |
| Model inference latency per task | median 1.8 s, p90 2.8, max 10.8 |
| Rate-limit waiting, total (in neither row above) | 2097 s |
| Wall time per task, waiting included | median 62.8 s, p90 122.8, max 130.8 |
| Pointing latency per step | median 6.3 ms, p90 10.2, max 18.1 |
| Model requests | 41 (13 tasks needed a second try) |
| Tokens (prompt / completion) | 196992 / 17614 |
| Models | groq-gpt-oss-20b: 28 |

| Kind | Success |
|---|---|
| single | 16/20 |
| multi | 2/3 |
| dialog | 2/5 |

| Shown as | Steps |
|---|---|
| canvas | 0 |
| dom-selector | 21 |
| keys | 15 |
| not_found | 9 |
| pointed-off-target | 3 |
| text_only | 15 |

| Task | Kind | Result | Plan | Steps | Wrong targets |
|---|---|---|---|---|---|
| split-clip | single | pass | 1/1 expected | (text): text_only; key:editing:s: keys | - |
| ripple-delete | single | pass | 1/1 expected | (text): text_only; btnRippleDelete: pointed/selector | - |
| lock-track | single | pass | 1/1 expected | track:lock: pointed/selector | - |
| solo-track | single | FAIL | 0/1 expected | (text): text_only; (text): text_only | - |
| add-video-track | single | FAIL | 0/1 expected | (text): text_only | - |
| snapping | single | pass | 1/1 expected | key:timeline-view-and-tracks:n: keys; btnSnap: pointed/selector | - |
| find-gap | single | pass | 1/1 expected | key:editing:g: keys; btnNextGap: pointed/selector | - |
| close-gap | single | pass | 1/1 expected | (text): text_only; btnCloseGap: pointed/selector | - |
| ripple-tool | single | pass | 1/1 expected | edit-tool:ripple: pointed/selector; edit-tool:ripple: pointed/selector; (text): text_only | - |
| slip-clip | single | pass | 1/1 expected | edit-tool:slip: pointed/selector; (text): text_only | - |
| mark-in | single | pass | 1/1 expected | key:in-out-and-markers:i-o: keys | - |
| go-to-start | single | pass | 1/1 expected | key:playback:home-end: keys | - |
| open-project | single | pass | 1/1 expected | key:projects:ctrl-cmd-o: keys; key:projects:enter-on-a-card: keys | - |
| search-actions | single | pass | 1/1 expected | key:playback:ctrl-k: keys; (text): text_only; (text): text_only | - |
| color-workspace | single | pass | 1/1 expected | ws:color: pointed/selector | - |
| import-url | single | pass | 1/1 expected | btnImportUrl: pointed/selector; btnDoImportUrl: not_found (unavailable) | - |
| add-title | single | pass | 1/1 expected | btnTitle: pointed/selector | - |
| mixer | single | pass | 1/1 expected | side:mixer: pointed/selector; side:mixer: pointed/selector | - |
| export-video | single | FAIL | 1/1 expected | btnExport: pointed/selector; exportRangeSel: not_found (unavailable); exportProfileSel: not_found (unavailable); dlvFilename: not_found (unavailable); btnStartExport: pointed/name OFF-TARGET (unavailable); btnOpenQueue: not_found (unavailable) | dlvFilename, btnOpenQueue |
| shortcuts-help | single | FAIL | 0/1 expected | (text): text_only; helpOverlay: not_found (unavailable) | helpOverlay |
| in-out-trim | multi | pass | 3/3 expected | key:in-out-and-markers:i-o: keys; key:in-out-and-markers:i-o: keys; key:in-out-and-markers:t-2: keys | - |
| split-then-delete | multi | pass | 2/2 expected | key:editing:s: keys; key:editing:del: keys | - |
| add-track-and-lock | multi | FAIL | 1/2 expected | (text): text_only; track:lock: pointed/selector | - |
| export-range | dialog | FAIL | 2/2 expected | key:in-out-and-markers:i-o: keys; btnExport: pointed/selector [user: clicked where the cursor pointed]; exportRangeSel: pointed/selector; btnExport: pointed/name OFF-TARGET | - |
| export-file-name | dialog | FAIL | 1/2 expected | btnExport: pointed/selector [user: clicked where the cursor pointed]; dlvFilename: not_found; dlvFilename: not_found; btnExport: pointed/name OFF-TARGET | dlvFilename, dlvFilename |
| import-url-flow | dialog | FAIL | 1/3 expected | btnImportUrl: pointed/selector [user: clicked where the cursor pointed]; (text): text_only; (text): text_only; (text): text_only | - |
| ask-before-export | dialog | pass | 2/2 expected | btnSettings: pointed/selector [user: clicked where the cursor pointed]; setExportAsk: pointed/selector | - |
| new-project | dialog | pass | 2/2 expected | key:projects:ctrl-cmd-o: keys; pjNewBtn: not_found (unavailable) | - |
