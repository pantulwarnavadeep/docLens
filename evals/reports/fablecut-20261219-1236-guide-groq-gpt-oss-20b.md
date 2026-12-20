# fablecut guide eval: model plans

- app: fablecut
- date: 2026-12-20T05:36
- tasks file: guide.toml
- coverage: 49 of 49 tasks
- plans: fablecut-20261219-1130-guide-groq-gpt-oss-20b-plans.json
- browser: Playwright Chromium, headless

| Metric | Value |
|---|---|
| Tasks | 49 |
| Complete task success | 87.8% |
| Control identification (expected steps named, in order) | 88.0% |
| Step correctness (planned controls expected or allowed) | 92.6% |
| Cursor positioning accuracy (cursors on their control) | 100.0% |
| Pointing recall (available expected controls shown) | 100.0% |
| No cursor when the control is unavailable | 100.0% |
| Unsupported questions rejected | 100.0% |
| Supported questions wrongly rejected | 1 |
| Steps scrolled into view | 3 |
| Destructive steps | 4 steps, all flagged |
| Retrieval latency per task | median 1.7 s, p90 2.1, max 3.8 |
| Model inference latency per task | median 2.1 s, p90 5.8, max 10.8 |
| Rate-limit waiting, total (in neither row above) | 48700 s |
| Wall time per task, waiting included | median 65.3 s, p90 3756.8, max 5048.9 |
| Pointing latency per step | median 3.2 ms, p90 6.2, max 10.3 |
| Model requests | 93 (18 tasks needed a second try) |
| Tokens (prompt / completion) | 306839 / 29243 |
| Models | groq-gpt-oss-20b: 45 |

| Kind | Success |
|---|---|
| single | 19/20 |
| multi | 2/3 |
| dialog | 3/5 |
| hidden | 2/2 |
| menu | 4/4 |
| scroll | 2/3 |
| canvas | 2/3 |
| unavailable | 3/3 |
| unsupported | 6/6 |

| Shown as | Steps |
|---|---|
| canvas | 0 |
| dom-name | 3 |
| dom-selector | 30 |
| keys | 16 |
| not_found | 19 |
| text_only | 19 |

| Task | Kind | Result | Plan | Steps | Wrong targets |
|---|---|---|---|---|---|
| split-clip | single | pass | 1/1 expected | (text): text_only; key:editing:s: keys | - |
| ripple-delete | single | pass | 1/1 expected | (text): text_only; btnRippleDelete: pointed/selector | - |
| lock-track | single | pass | 1/1 expected | track:lock: pointed/selector | - |
| solo-track | single | FAIL | 0/1 expected | (text): text_only; (text): text_only | - |
| add-video-track | single | pass | 1/1 expected | btnAddV: pointed/selector | - |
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
| export-video | single | pass | 1/1 expected | btnExport: pointed/selector; exportRangeSel: not_found (unavailable); exportProfileSel: not_found (unavailable); dlvFilename: not_found (unavailable); btnStartExport: not_found (unavailable); btnOpenQueue: not_found (unavailable) | dlvFilename, btnOpenQueue |
| shortcuts-help | single | pass | 1/1 expected | btnHelp: pointed/selector; helpOverlay: not_found (unavailable) | helpOverlay |
| in-out-trim | multi | pass | 3/3 expected | key:in-out-and-markers:i-o: keys; key:in-out-and-markers:i-o: keys; key:in-out-and-markers:t-2: keys | - |
| split-then-delete | multi | pass | 2/2 expected | key:editing:s: keys; key:editing:del: keys | - |
| add-track-and-lock | multi | FAIL | 1/2 expected | (text): text_only; track:lock: pointed/selector | - |
| export-range | dialog | pass | 2/2 expected | key:in-out-and-markers:i-o: keys; btnExport: pointed/selector [user: clicked where the cursor pointed]; exportRangeSel: pointed/selector; btnExport: not_found | - |
| export-file-name | dialog | FAIL | 1/2 expected | btnExport: pointed/selector [user: clicked where the cursor pointed]; dlvFilename: not_found; dlvFilename: not_found; btnExport: not_found | dlvFilename, dlvFilename |
| import-url-flow | dialog | FAIL | 1/3 expected | btnImportUrl: pointed/selector [user: clicked where the cursor pointed]; (text): text_only; (text): text_only; (text): text_only | - |
| ask-before-export | dialog | pass | 2/2 expected | btnSettings: pointed/selector [user: clicked where the cursor pointed]; setExportAsk: pointed/selector | - |
| new-project | dialog | pass | 2/2 expected | key:projects:ctrl-cmd-o: keys; pjNewBtn: not_found (unavailable) | - |
| export-preset-hidden | hidden | pass | 1/1 expected | exportSetup: not_found (unavailable); exportProfileSel: not_found (unavailable) | - |
| link-selection-hidden | hidden | pass | 1/1 expected | (text): text_only; setLinkSelect: not_found (unavailable) | - |
| lock-clip-menu | menu | pass | 1/1 expected | ctx:clip:lock-clip: pointed/name [user: rightclick:.clip[data-id]] | - |
| disable-clip-menu | menu | pass | 1/1 expected | key:editing:e: keys; (text): text_only | - |
| precompose-menu | menu | pass | 1/1 expected | ctx:clip:precompose: pointed/name [user: rightclick:.clip[data-id]] | - |
| remove-track-menu | menu | pass | 1/1 expected | ctx:track:remove-track: pointed/name [user: rightclick:.track-head[data-track="A4"]] | - |
| title-font-scroll | scroll | FAIL | 0/1 expected | (text): text_only; insp:font:google-font: pointed/selector scrolled; insp:font:google-font: pointed/selector; insp:font:google-font: pointed/selector | - |
| title-glow-scroll | scroll | pass | 1/1 expected | insp:text-style:glow-color: pointed/selector scrolled | - |
| zoom-fit-narrow | scroll | pass | 1/1 expected | (text): text_only; btnZoomFit: pointed/selector scrolled | - |
| ruler-click | canvas | FAIL | not_in_docs | - | - |
| pan-monitor | canvas | pass | answered | (text): text_only; (text): text_only | - |
| read-meters | canvas | pass | answered | side:mixer: pointed/selector | - |
| font-no-clip | unavailable | pass | 1/1 expected | side:inspector: pointed/selector; insp:font:google-font: not_found (unavailable); insp:font:family: not_found (unavailable) | - |
| lock-clip-no-clip | unavailable | pass | 1/1 expected | ctx:clip:lock-clip: not_found (unavailable) | - |
| gain-no-clip | unavailable | pass | 1/1 expected | insp:audio-time:gain: not_found (unavailable) | - |
| no-dvd | unsupported | pass | not_in_docs | - | - |
| no-3d-camera | unsupported | pass | not_in_docs | - | - |
| no-stabilize | unsupported | pass | not_in_docs | - | - |
| no-voiceover | unsupported | pass | not_in_docs | - | - |
| no-password | unsupported | pass | not_in_docs | - | - |
| no-multicam | unsupported | pass | not_in_docs | - | - |
