# fablecut guide eval: oracle plans (extension only)

- app: fablecut
- date: 2026-12-20T19:10
- tasks file: guide.toml
- coverage: 49 of 49 tasks
- plans: oracle: the first control of each expected step
- browser: chromium, headless

| Metric | Value |
|---|---|
| Tasks | 49 |
| Complete task success | 100.0% |
| Control identification (expected steps named, in order) | n/a |
| Step correctness (planned controls expected or allowed) | n/a |
| **Cursor shown as soon as the question is answered** | 72.1% |
| **Cursor shown at any step** | 81.4% |
| Cursor accuracy, when one is drawn | 100.0% |
| Pointing recall (available expected controls shown) | 100.0% |
| No cursor when the control is unavailable | 100.0% |
| Unsupported questions rejected | n/a |
| Supported questions wrongly rejected | n/a |
| Steps scrolled into view | 0 |
| Destructive steps | 3 steps, all flagged |
| Retrieval latency per task | n/a |
| Model inference latency per task | n/a |
| Rate-limit waiting, total (in neither row above) | 0 s |
| Wall time per task, waiting included | n/a |
| Pointing latency per step | median 4.4 ms, p90 9.9, max 15.3 |
| Model requests | 0 (0 tasks needed a second try) |
| Tokens (prompt / completion) | 0 / 0 |
| Models | oracle: 49 |

| Kind | Success |
|---|---|
| single | 20/20 |
| multi | 3/3 |
| dialog | 5/5 |
| hidden | 2/2 |
| menu | 4/4 |
| scroll | 3/3 |
| canvas | 3/3 |
| unavailable | 3/3 |
| unsupported | 6/6 |

| Shown as | Steps |
|---|---|
| canvas | 0 |
| dom-name | 4 |
| dom-selector | 40 |
| keys | 1 |
| not_found | 5 |

| Task | Kind | Result | Plan | On asking | Steps | Wrong targets |
|---|---|---|---|---|---|---|
| split-clip | single | pass | 1/1 expected | btnSplit: pointed/selector | btnSplit: pointed/selector | - |
| ripple-delete | single | pass | 1/1 expected | btnRippleDelete: pointed/selector | btnRippleDelete: pointed/selector | - |
| lock-track | single | pass | 1/1 expected | track:lock: pointed/selector | track:lock: pointed/selector | - |
| solo-track | single | pass | 1/1 expected | track:solo: pointed/selector | track:solo: pointed/selector | - |
| add-video-track | single | pass | 1/1 expected | btnAddV: pointed/selector | btnAddV: pointed/selector | - |
| snapping | single | pass | 1/1 expected | btnSnap: pointed/selector | btnSnap: pointed/selector | - |
| find-gap | single | pass | 1/1 expected | btnNextGap: pointed/selector | btnNextGap: pointed/selector | - |
| close-gap | single | pass | 1/1 expected | btnCloseGap: pointed/selector | btnCloseGap: pointed/selector | - |
| ripple-tool | single | pass | 1/1 expected | edit-tool:ripple: pointed/selector | edit-tool:ripple: pointed/selector | - |
| slip-clip | single | pass | 1/1 expected | edit-tool:slip: pointed/selector | edit-tool:slip: pointed/selector | - |
| mark-in | single | pass | 1/1 expected | btnMarkIn: pointed/selector | btnMarkIn: pointed/selector | - |
| go-to-start | single | pass | 1/1 expected | btnHome: pointed/selector | btnHome: pointed/selector | - |
| open-project | single | pass | 1/1 expected | btnProjectsDash: pointed/selector | btnProjectsDash: pointed/selector | - |
| search-actions | single | pass | 1/1 expected | btnSearch: pointed/selector | btnSearch: pointed/selector | - |
| color-workspace | single | pass | 1/1 expected | ws:color: pointed/selector | ws:color: pointed/selector | - |
| import-url | single | pass | 1/1 expected | btnImportUrl: pointed/selector | btnImportUrl: pointed/selector | - |
| add-title | single | pass | 1/1 expected | btnTitle: pointed/selector | btnTitle: pointed/selector | - |
| mixer | single | pass | 1/1 expected | side:mixer: pointed/selector | side:mixer: pointed/selector | - |
| export-video | single | pass | 1/1 expected | btnExport: pointed/selector | btnExport: pointed/selector | - |
| shortcuts-help | single | pass | 1/1 expected | btnHelp: pointed/selector | btnHelp: pointed/selector | - |
| in-out-trim | multi | pass | 3/3 expected | btnMarkIn: pointed/selector | btnMarkIn: pointed/selector; btnMarkOut: pointed/selector; btnTrimIO: keys (unavailable) | - |
| split-then-delete | multi | pass | 2/2 expected | btnSplit: pointed/selector | btnSplit: pointed/selector; btnDelete: pointed/selector | - |
| add-track-and-lock | multi | pass | 2/2 expected | btnAddV: pointed/selector | btnAddV: pointed/selector; track:lock: pointed/selector | - |
| export-range | dialog | pass | 2/2 expected | btnExport: pointed/selector | btnExport: pointed/selector [user: clicked where the cursor pointed]; exportRangeSel: pointed/selector | - |
| export-file-name | dialog | pass | 2/2 expected | btnExport: pointed/selector | btnExport: pointed/selector [user: clicked where the cursor pointed]; exportName: pointed/selector | - |
| import-url-flow | dialog | pass | 3/3 expected | btnImportUrl: pointed/selector | btnImportUrl: pointed/selector [user: clicked where the cursor pointed]; importUrlInput: pointed/selector; btnDoImportUrl: pointed/selector | - |
| ask-before-export | dialog | pass | 2/2 expected | btnSettings: pointed/selector | btnSettings: pointed/selector [user: clicked where the cursor pointed]; setExportAsk: pointed/selector | - |
| new-project | dialog | pass | 2/2 expected | btnProjectsDash: pointed/selector | btnProjectsDash: pointed/selector [user: clicked where the cursor pointed]; pjNewBtn: pointed/selector | - |
| export-preset-hidden | hidden | pass | 1/1 expected | exportProfileSel: not_found | exportProfileSel: not_found (unavailable) | - |
| link-selection-hidden | hidden | pass | 1/1 expected | setLinkSelect: not_found | setLinkSelect: not_found (unavailable) | - |
| lock-clip-menu | menu | pass | 1/1 expected | ctx:clip:lock-clip: not_found | ctx:clip:lock-clip: pointed/name [user: rightclick:.clip[data-id]] | - |
| disable-clip-menu | menu | pass | 1/1 expected | ctx:clip:disable-clip: keys | ctx:clip:disable-clip: pointed/name [user: rightclick:.clip[data-id]] | - |
| precompose-menu | menu | pass | 1/1 expected | ctx:clip:precompose: not_found | ctx:clip:precompose: pointed/name [user: rightclick:.clip[data-id]] | - |
| remove-track-menu | menu | pass | 1/1 expected | ctx:track:remove-track: not_found | ctx:track:remove-track: pointed/name [user: rightclick:.track-head[data-track="A4"]] | - |
| title-font-scroll | scroll | pass | 1/1 expected | insp:font:family: pointed/selector | insp:font:family: pointed/selector | - |
| title-glow-scroll | scroll | pass | 1/1 expected | insp:text-style:glow-color: pointed/selector | insp:text-style:glow-color: pointed/selector | - |
| zoom-fit-narrow | scroll | pass | 1/1 expected | btnZoomFit: pointed/selector | btnZoomFit: pointed/selector | - |
| ruler-click | canvas | pass | answered | - | - | - |
| pan-monitor | canvas | pass | answered | - | - | - |
| read-meters | canvas | pass | answered | - | - | - |
| font-no-clip | unavailable | pass | 1/1 expected | insp:font:family: not_found | insp:font:family: not_found (unavailable) | - |
| lock-clip-no-clip | unavailable | pass | 1/1 expected | ctx:clip:lock-clip: not_found | ctx:clip:lock-clip: not_found (unavailable) | - |
| gain-no-clip | unavailable | pass | 1/1 expected | insp:audio-time:gain: not_found | insp:audio-time:gain: not_found (unavailable) | - |
| no-dvd | unsupported | pass | not_in_docs | - | - | - |
| no-3d-camera | unsupported | pass | not_in_docs | - | - | - |
| no-stabilize | unsupported | pass | not_in_docs | - | - | - |
| no-voiceover | unsupported | pass | not_in_docs | - | - | - |
| no-password | unsupported | pass | not_in_docs | - | - | - |
| no-multicam | unsupported | pass | not_in_docs | - | - | - |
