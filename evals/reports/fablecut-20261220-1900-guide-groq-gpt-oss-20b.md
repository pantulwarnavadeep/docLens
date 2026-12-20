# fablecut guide eval: model plans

- app: fablecut
- date: 2026-12-20T19:10
- tasks file: guide-fresh.toml
- coverage: 9 of 9 tasks
- plans: fablecut-20261220-1900-guide-groq-gpt-oss-20b-plans.json
- browser: msedge, headless

| Metric | Value |
|---|---|
| Tasks | 9 |
| Complete task success | 88.9% |
| Control identification (expected steps named, in order) | 88.9% |
| Step correctness (planned controls expected or allowed) | 100.0% |
| **Cursor shown as soon as the question is answered** | 87.5% |
| **Cursor shown at any step** | 87.5% |
| Cursor accuracy, when one is drawn | 100.0% |
| Pointing recall (available expected controls shown) | 100.0% |
| No cursor when the control is unavailable | 100.0% |
| Unsupported questions rejected | 100.0% |
| Supported questions wrongly rejected | 0 |
| Steps scrolled into view | 0 |
| Destructive steps | 1 steps, all flagged |
| Retrieval latency per task | median 1.8 s, p90 2.0, max 8.4 |
| Model inference latency per task | median 1.2 s, p90 1.4, max 2.6 |
| Rate-limit waiting, total (in neither row above) | 468 s |
| Wall time per task, waiting included | median 61.2 s, p90 61.5, max 122.7 |
| Pointing latency per step | median 4.8 ms, p90 7.7, max 8.3 |
| Model requests | 9 (1 tasks needed a second try) |
| Tokens (prompt / completion) | 45856 / 3186 |
| Models | groq-gpt-oss-20b: 8 |

| Kind | Success |
|---|---|
| single | 7/7 |
| dialog | 0/1 |
| unsupported | 1/1 |

| Shown as | Steps |
|---|---|
| canvas | 0 |
| dom-selector | 6 |
| not_found | 1 |
| opener | 1 |
| text_only | 6 |

| Task | Kind | Result | Plan | On asking | Steps | Wrong targets |
|---|---|---|---|---|---|---|
| hide-track | single | pass | 1/1 expected | track:toggle: pointed/selector | track:toggle: pointed/selector | - |
| adjustment-layer | single | pass | 1/1 expected | btnAdjust: pointed/selector | btnAdjust: pointed/selector | - |
| find-music | single | pass | 1/1 expected | tab:music: not_found | tab:music: not_found (unavailable); (text): text_only; (text): text_only | - |
| lift-range | single | pass | 1/1 expected | btnLift: pointed/selector | (text): text_only; btnLift: pointed/selector | - |
| safe-guides | single | pass | 1/1 expected | btnGuides: pointed/selector | btnGuides: pointed/selector | - |
| play-faster | single | pass | 1/1 expected | btnSpeed: pointed/selector | btnSpeed: pointed/selector; (text): text_only | - |
| new-sound-track | single | pass | 1/1 expected | btnAddA: pointed/selector | btnAddA: pointed/selector | - |
| queue-export | dialog | FAIL | 1/2 expected | btnQueueExport: opener | (text): text_only; (text): text_only; btnQueueExport: opener (unavailable) | - |
| no-print | unsupported | pass | not_in_docs | - | - | - |
