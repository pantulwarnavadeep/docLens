# Documented steps matched with controls

- app: fablecut 1.24.0, a scratch copy with made-up media
- date: 2026-12-21T01:23
- tasks: 13 of 40 in match.toml
- plans: fablecut-20261221-match-both-models-plans.json
- models: groq-gpt-oss-120b, groq-gpt-oss-20b
- tasks that say something else of the page than the page itself: none

| Measure | Result |
|---|---|
| whole tasks right | 9 of 13 (69.2%) |
| match accuracy (the cursor gets to the right control) | 10 of 13 (76.9%) |
| - on screen when asked | 10 of 13 (76.9%) |
| - not on screen when asked | n/a |
| - canvas | n/a |
| "not on screen" cases: said so, and the way there led to it | n/a |
| on screen, and said to be | 10 of 13 (76.9%) |
| cursor on a wrong control | 4 of 17 (23.5%) of the steps that show one |
| steps whose way there led nowhere | 0 |
| questions the docs do not cover, declined | n/a |
| questions the docs cover, declined | 0 |
| no usable answer | 1 |
| found by | key 16, selector 1 |
| describing the page | median 255 ms |
| user text in what was told of the page | 0 |
| right control among the first 10 offered | 11 of 13 (84.6%) |
| right control among the first 40 offered | 11 of 13 (84.6%) |

## Tasks

| Task | Where | Right | Steps |
|---|---|---|---|
| audio-hold | here | NO | btnPlay: a control that is not expected<br>btnAudioHold: btnAudioHold |
| limit-playback | here | yes | btnWorkAreaPlay: btnWorkAreaPlay |
| compact-tracks | here | yes | track-size:s: track-size:s |
| vertical-canvas | here | NO | btnProjectsDash: a control that is not expected<br>pjNewBtn: Projects → a control that is not expected<br>ui:anda84qmg9: + New project → a control that is not expected |
| project-fps | here | yes | fpsSel: fpsSel<br>text: text_only |
| extract-range | here | yes | key:in-out-and-markers:i-o: keys<br>btnExtract: btnExtract |
| rolling-edit | here | yes | edit-tool:roll: edit-tool:roll<br>timeline:clip: timeline:clip |
| slide-clip | here | yes | edit-tool:slide: edit-tool:slide<br>edit-tool:slide: edit-tool:slide |
| snap-targets | here | yes | btnSnap: btnSnap<br>btnSnapMenu: btnSnapMenu<br>timeline:clip: not_found |
| bin-search | here | NO | failed |
| list-view | here | yes | binViewBtn: binViewBtn |
| untarget-track | here | NO | text: text_only |
| timecode | here | yes | ui:uvyxsc1xba: css:#tcCurrent<br>key:playback:0-9-click-timecode: keys |
