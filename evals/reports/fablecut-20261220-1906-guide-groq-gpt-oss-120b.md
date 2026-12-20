# fablecut guide eval: model plans

- app: fablecut
- date: 2026-12-20T19:10
- tasks file: guide.toml
- coverage: 49 of 49 tasks
- plans: replay-120b.json
- browser: msedge, headless

| Metric | Value |
|---|---|
| Tasks | 49 |
| Complete task success | 89.8% |
| Control identification (expected steps named, in order) | 90.0% |
| Step correctness (planned controls expected or allowed) | 97.3% |
| **Cursor shown as soon as the question is answered** | 88.4% |
| **Cursor shown at any step** | 88.4% |
| Cursor accuracy, when one is drawn | 100.0% |
| Pointing recall (available expected controls shown) | 100.0% |
| No cursor when the control is unavailable | 100.0% |
| Unsupported questions rejected | 100.0% |
| Supported questions wrongly rejected | 1 |
| Steps scrolled into view | 2 |
| Destructive steps | 3 steps, all flagged |
| Retrieval latency per task | median 1.7 s, p90 2.1, max 6.6 |
| Model inference latency per task | median 2.0 s, p90 4.6, max 8.5 |
| Rate-limit waiting, total (in neither row above) | 40153 s |
| Wall time per task, waiting included | median 121.7 s, p90 2319.9, max 5183.3 |
| Pointing latency per step | median 4.7 ms, p90 8.4, max 15.1 |
| Model requests | 89 (18 tasks needed a second try) |
| Tokens (prompt / completion) | 306952 / 37757 |
| Models | groq-gpt-oss-120b: 45 |

| Kind | Success |
|---|---|
| single | 19/20 |
| multi | 3/3 |
| dialog | 3/5 |
| hidden | 2/2 |
| menu | 4/4 |
| scroll | 3/3 |
| canvas | 2/3 |
| unavailable | 2/3 |
| unsupported | 6/6 |

| Shown as | Steps |
|---|---|
| canvas | 0 |
| dom-name | 3 |
| dom-selector | 48 |
| keys | 4 |
| not_found | 13 |
| opener | 5 |
| text_only | 14 |

| Task | Kind | Result | Plan | On asking | Steps | Wrong targets |
|---|---|---|---|---|---|---|
| split-clip | single | pass | 1/1 expected | btnSplit: pointed/selector | timeline:playhead: not_found; btnSplit: pointed/selector | - |
| ripple-delete | single | pass | 1/1 expected | btnRippleDelete: pointed/selector | timeline:clip: not_found (unavailable); btnRippleDelete: pointed/selector | - |
| lock-track | single | pass | 1/1 expected | track:lock: pointed/selector | track:lock: pointed/selector | - |
| solo-track | single | FAIL | 0/1 expected | (text): text_only | (text): text_only | - |
| add-video-track | single | pass | 1/1 expected | btnAddV: pointed/selector | btnAddV: pointed/selector | - |
| snapping | single | pass | 1/1 expected | btnSnap: pointed/selector | btnSnap: pointed/selector | - |
| find-gap | single | pass | 1/1 expected | btnNextGap: pointed/selector | btnNextGap: pointed/selector | - |
| close-gap | single | pass | 1/1 expected | btnCloseGap: pointed/selector | btnCloseGap: pointed/selector | - |
| ripple-tool | single | pass | 1/1 expected | edit-tool:ripple: pointed/selector | edit-tool:ripple: pointed/selector; (text): text_only; timeline:clip: not_found (unavailable); (text): text_only | - |
| slip-clip | single | pass | 1/1 expected | edit-tool:slip: pointed/selector | edit-tool:slip: pointed/selector; timeline:clip: not_found (unavailable) | - |
| mark-in | single | pass | 1/1 expected | btnMarkIn: pointed/selector | btnMarkIn: pointed/selector | - |
| go-to-start | single | pass | 1/1 expected | btnHome: pointed/selector | btnHome: pointed/selector | - |
| open-project | single | pass | 1/1 expected | btnProjectsDash: pointed/selector | btnProjectsDash: pointed/selector; (text): text_only; key:projects:enter-on-a-card: keys | - |
| search-actions | single | pass | 1/1 expected | btnSearch: pointed/selector | btnSearch: pointed/selector; (text): text_only; (text): text_only | - |
| color-workspace | single | pass | 1/1 expected | ws:color: pointed/selector | ws:color: pointed/selector | - |
| import-url | single | pass | 1/1 expected | btnImportUrl: pointed/selector | btnImportUrl: pointed/selector; importUrlInput: opener (unavailable); btnDoImportUrl: opener (unavailable) | - |
| add-title | single | pass | 1/1 expected | btnTitle: pointed/selector | btnTitle: pointed/selector | - |
| mixer | single | pass | 1/1 expected | side:mixer: pointed/selector | side:mixer: pointed/selector | - |
| export-video | single | pass | 1/1 expected | btnExport: pointed/selector | btnExport: pointed/selector; exportRangeSel: not_found (unavailable) | - |
| shortcuts-help | single | pass | 1/1 expected | btnHelp: pointed/selector | btnHelp: pointed/selector; helpFilter: opener (unavailable) | helpFilter |
| in-out-trim | multi | pass | 3/3 expected | btnMarkIn: pointed/selector | btnMarkIn: pointed/selector; btnMarkOut: pointed/selector; btnTrimIO: keys (unavailable) | - |
| split-then-delete | multi | pass | 2/2 expected | btnSplit: pointed/selector | timeline:playhead: not_found; btnSplit: pointed/selector; btnDelete: pointed/selector | - |
| add-track-and-lock | multi | pass | 2/2 expected | btnAddV: pointed/selector | btnAddV: pointed/selector; track:lock: pointed/selector | - |
| export-range | dialog | pass | 2/2 expected | btnMarkIn: pointed/selector | btnMarkIn: pointed/selector; btnMarkOut: pointed/selector; btnExport: pointed/selector [user: clicked where the cursor pointed]; exportRangeSel: pointed/selector; (text): text_only; btnStartExport: pointed/selector | - |
| export-file-name | dialog | pass | 2/2 expected | btnExport: pointed/selector | btnExport: pointed/selector [user: clicked where the cursor pointed]; exportName: pointed/selector; btnStartExport: pointed/selector | - |
| import-url-flow | dialog | FAIL | 1/3 expected | btnImportUrl: pointed/selector | btnImportUrl: pointed/selector [user: clicked where the cursor pointed]; (text): text_only | - |
| ask-before-export | dialog | pass | 2/2 expected | btnSettings: pointed/selector | btnSettings: pointed/selector [user: clicked where the cursor pointed]; setExportAsk: pointed/selector | - |
| new-project | dialog | FAIL | 1/2 expected | pjNewBtn: opener | (text): text_only; pjNewBtn: opener (unavailable); (text): text_only; (text): text_only | - |
| export-preset-hidden | hidden | pass | 1/1 expected | btnExport: pointed/selector | btnExport: pointed/selector; exportProfileSel: not_found (unavailable) | - |
| link-selection-hidden | hidden | pass | 1/1 expected | setLinkSelect: opener | setLinkSelect: opener (unavailable) | - |
| lock-clip-menu | menu | pass | 1/1 expected | ctx:clip:lock-clip: opener | ctx:clip:lock-clip: pointed/name [user: rightclick:.clip[data-id]] | - |
| disable-clip-menu | menu | pass | 1/1 expected | timeline:clip: pointed/selector | timeline:clip: pointed/selector; key:editing:e: keys | - |
| precompose-menu | menu | pass | 1/1 expected | ctx:clip:precompose: opener | key:selection:ctrl-click-clip: keys; ctx:clip:precompose: pointed/name [user: rightclick:.clip[data-id]] | key:selection:ctrl-click-clip |
| remove-track-menu | menu | pass | 1/1 expected | ctx:track:remove-track: opener | ctx:track:remove-track: pointed/name [user: rightclick:.track-head[data-track="A4"]] | - |
| title-font-scroll | scroll | pass | 1/1 expected | timeline:clip: pointed/selector | timeline:clip: pointed/selector; side:inspector: pointed/selector; insp:font:google-font: pointed/selector scrolled; insp:font:family: pointed/selector | - |
| title-glow-scroll | scroll | pass | 1/1 expected | timeline:clip: pointed/selector | timeline:clip: pointed/selector; insp:text-style:glow-color: pointed/selector scrolled; insp:text-style:glow-color: pointed/selector | - |
| zoom-fit-narrow | scroll | pass | 1/1 expected | btnZoomFit: pointed/selector | btnZoomFit: pointed/selector | - |
| ruler-click | canvas | FAIL | not_in_docs | - | - | - |
| pan-monitor | canvas | pass | answered | (text): text_only | (text): text_only; (text): text_only; (text): text_only | - |
| read-meters | canvas | pass | answered | side:mixer: pointed/selector | side:mixer: pointed/selector | - |
| font-no-clip | unavailable | FAIL | 0/1 expected | side:inspector: pointed/selector | timeline:clip: not_found (unavailable); side:inspector: pointed/selector; insp:font:google-font: not_found (unavailable); insp:font:google-font: not_found (unavailable) | - |
| lock-clip-no-clip | unavailable | pass | 1/1 expected | ctx:clip:lock-clip: not_found | ctx:clip:lock-clip: not_found (unavailable) | - |
| gain-no-clip | unavailable | pass | 1/1 expected | timeline:clip: not_found | timeline:clip: not_found (unavailable); insp:audio-time:gain: not_found (unavailable) | - |
| no-dvd | unsupported | pass | not_in_docs | - | - | - |
| no-3d-camera | unsupported | pass | not_in_docs | - | - | - |
| no-stabilize | unsupported | pass | not_in_docs | - | - | - |
| no-voiceover | unsupported | pass | not_in_docs | - | - | - |
| no-password | unsupported | pass | not_in_docs | - | - | - |
| no-multicam | unsupported | pass | not_in_docs | - | - | - |
