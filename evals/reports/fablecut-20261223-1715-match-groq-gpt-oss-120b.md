# Documented steps matched with controls

- app: fablecut 1.24.0, a scratch copy with made-up media
- date: 2026-12-23T17:22
- tasks: 40 of 40 in match.toml
- plans: fablecut-20261221-2133-match-model-plans.json
- models: groq-gpt-oss-120b
- tasks that say something else of the page than the page itself: none

| Measure | Result |
|---|---|
| whole tasks right | 27 of 40 (67.5%) |
| match accuracy (the cursor gets to the right control) | 30 of 37 (81.1%) |
| - on screen when asked | 13 of 14 (92.9%) |
| - not on screen when asked | 16 of 21 (76.2%) |
| - canvas | 1 of 2 (50.0%) |
| "not on screen" cases: said so, and the way there led to it | 16 of 21 (76.2%) |
| on screen, and said to be | 13 of 14 (92.9%) |
| cursor on a wrong control | 9 of 64 (14.1%) of the steps that show one |
| steps whose way there led nowhere | 0 |
| questions the docs do not cover, declined | 2 of 3 (66.7%) |
| questions the docs cover, declined | 1 |
| no usable answer | 1 |
| found by | key 63, selector 1 |
| describing the page | median 108 ms |
| user text in what was told of the page | 0 |
| right control among the first 10 offered | 29 of 37 (78.4%) |
| right control among the first 40 offered | 33 of 37 (89.2%) |

## Tasks

| Task | Where | Right | Steps |
|---|---|---|---|
| audio-hold | here | NO | btnPlay: a control that is not expected<br>btnAudioHold: btnAudioHold |
| limit-playback | here | yes | btnWorkAreaPlay: btnWorkAreaPlay |
| compact-tracks | here | yes | track-size:s: track-size:s |
| vertical-canvas | here | yes | aspectSel: aspectSel |
| project-fps | here | yes | fpsSel: fpsSel<br>fpsSel: fpsSel |
| extract-range | here | yes | key:in-out-and-markers:i-o-2: keys<br>btnExtract: btnExtract |
| rolling-edit | here | yes | edit-tool:roll: edit-tool:roll<br>timeline:clip: timeline:clip |
| slide-clip | here | yes | timeline:clip: timeline:clip<br>edit-tool:slide: edit-tool:slide<br>timeline:clip: timeline:clip |
| snap-targets | here | yes | btnSnapMenu: btnSnapMenu |
| bin-search | here | yes | binSearch: binSearch<br>text: text_only<br>text: text_only |
| list-view | here | yes | binViewBtn: binViewBtn |
| untarget-track | here | NO | ui:99tuo3hk9i: a control that is not expected<br>btnSplit: a control that is not expected |
| timecode | here | yes | ui:uvyxsc1xba: css:#tcCurrent<br>ui:uvyxsc1xba: css:#tcCurrent |
| rotate-title | here | yes | timeline:clip: timeline:clip<br>ui:1yt3589c4wl: css:#inspector [data-k="rotation"] |
| second-timeline | away | NO | btnSequences: btnSequences<br>ui:1qzzqg7v577: Sequences → New sequence… → a control that is not expected |
| sound-effects | away | NO | group:audio: group:audio<br>tab:sfx: Audio → tab:sfx<br>ui:1kf1wlinlj7: SFX → a control that is not expected<br>text: text_only<br>text: text_only<br>timeline:playhead: not_found |
| star-shape | away | yes | tab:shapes: Graphics → tab:shapes<br>ui:1el421nmk1p: Shapes → css:#libList > div:nth-of-type(4) |
| lower-thirds | away | yes | tab:templates: Graphics → tab:templates<br>text: text_only |
| slow-clip | away | NO | not_in_docs |
| half-transparent | away | yes | ui:bykesjll2j: Image clip → css:#inspector [data-k="opacity"] |
| title-words | away | yes | insp:text:content: Title clip → insp:text:content |
| export-loudness | away | yes | btnExport: btnExport<br>dlvLoud: ⬇ Export → dlvLoud<br>btnStartExport: btnStartExport |
| copyright-note | away | yes | btnExport: btnExport<br>dlvMetaCopyright: ⬇ Export → File name and metadata → dlvMetaCopyright<br>btnStartExport: btnStartExport |
| mov-file | away | yes | btnExport: btnExport<br>dlvContainer: ⬇ Export → dlvContainer<br>dlvContainer: dlvContainer<br>btnStartExport: btnStartExport |
| batch-output | away | NO | text: text_only<br>dlvBatchAdd: ⬇ Export → dlvBatchAdd<br>btnBatchExport: a control that is not expected |
| save-preset | away | yes | text: text_only<br>text: text_only<br>dlvSaveBtn: ⬇ Export → dlvSaveBtn<br>dlvSaveName: Save preset… → dlvSaveName<br>dlvSaveOk: dlvSaveOk |
| archived-projects | away | yes | btnProjectsDash: btnProjectsDash<br>pj-view:archived: Projects → pj-view:archived<br>text: text_only |
| tablet-layout | away | yes | btnSettings: btnSettings<br>setLayout: Settings → setLayout |
| find-pauses | away | NO | timeline:clip: timeline:clip<br>ui:2088ctw06z0: Audio clip → a control that is not expected |
| split-off-sound | away | yes | timeline:clip: timeline:clip<br>key:editing:ctrl-cmd-l: keys<br>timeline:clip: timeline:clip |
| tag-media | away | NO | text: text_only<br>ctx:media:tags: Media item → ctx:media:tags<br>ui:p4hj5l8bqu: Tags… → a control that is not expected |
| bin-folder | away | yes | ctx:project-tab:new-folder: Project → ctx:project-tab:new-folder |
| best-moments | away | NO | failed |
| submix-bus | away | NO | side:mixer: side:mixer<br>ui:1lsr6zu5gsb: Mixer → css:.mix-add<br>ui:1kfds1phvoo: a control that is not expected |
| look-up-shortcut | away | NO | btnSearch: btnSearch<br>cmdkInput: Search → cmdkInput |
| drag-marker | canvas | NO | text: text_only<br>text: text_only<br>text: text_only |
| resize-on-preview | canvas | yes | ui:wwshlzhz4d: css:#preview |
| edit-together | none | NO | text: text_only<br>text: text_only<br>text: text_only<br>text: text_only |
| premiere-xml | none | yes | not_in_docs |
| translate-captions | none | yes | not_in_docs |
