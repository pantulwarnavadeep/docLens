# fablecut guide eval: model plans

- app: fablecut
- date: 2026-12-19T12:06
- tasks file: guide.toml
- coverage: 11 of 49 tasks (PARTIAL)
- plans: fablecut-20261219-1130-guide-groq-gpt-oss-120b-plans.json
- browser: Playwright Chromium, headless

| Metric | Value |
|---|---|
| Tasks | 11 |
| Complete task success | 81.8% |
| Control identification (expected steps named, in order) | 81.8% |
| Step correctness (planned controls expected or allowed) | 100.0% |
| Cursor positioning accuracy (cursors on their control) | 100.0% |
| Pointing recall (available expected controls shown) | 100.0% |
| No cursor when the control is unavailable | n/a |
| Unsupported questions rejected | n/a |
| Supported questions wrongly rejected | 0 |
| Steps scrolled into view | 0 |
| Destructive steps | 1 steps, all flagged |
| Retrieval latency per task | median 1.7 s, p90 1.8, max 1.8 |
| Model inference latency per task | median 1.7 s, p90 3.7, max 3.8 |
| Rate-limit waiting, total (in neither row above) | 353 s |
| Wall time per task, waiting included | median 3.8 s, p90 66.0, max 119.3 |
| Pointing latency per step | median 5.6 ms, p90 11.6, max 19.2 |
| Model requests | 15 (4 tasks needed a second try) |
| Tokens (prompt / completion) | 73335 / 8790 |
| Models | groq-gpt-oss-120b: 11 |

| Kind | Success |
|---|---|
| single | 9/11 |

| Shown as | Steps |
|---|---|
| canvas | 0 |
| dom-selector | 3 |
| keys | 6 |
| text_only | 8 |

| Task | Kind | Result | Plan | Steps | Wrong targets |
|---|---|---|---|---|---|
| split-clip | single | pass | 1/1 expected | (text): text_only; key:editing:s: keys | - |
| ripple-delete | single | pass | 1/1 expected | (text): text_only; key:editing:del-2: keys | - |
| lock-track | single | pass | 1/1 expected | track:lock: pointed/selector | - |
| solo-track | single | FAIL | 0/1 expected | (text): text_only | - |
| add-video-track | single | FAIL | 0/1 expected | (text): text_only | - |
| snapping | single | pass | 1/1 expected | key:timeline-view-and-tracks:n: keys | - |
| find-gap | single | pass | 1/1 expected | key:editing:g: keys | - |
| close-gap | single | pass | 1/1 expected | key:editing:g-2: keys | - |
| ripple-tool | single | pass | 1/1 expected | edit-tool:ripple: pointed/selector; (text): text_only; (text): text_only; (text): text_only | - |
| slip-clip | single | pass | 1/1 expected | edit-tool:slip: pointed/selector; (text): text_only | - |
| mark-in | single | pass | 1/1 expected | key:in-out-and-markers:i-o: keys | - |
