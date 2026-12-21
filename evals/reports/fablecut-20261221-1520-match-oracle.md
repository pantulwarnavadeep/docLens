# Documented steps matched with controls

- app: fablecut 1.24.0, a scratch copy with made-up media
- date: 2026-12-21T15:25
- tasks: 40 of 40 in match.toml
- plans: the expected controls (no model)
- models: oracle
- tasks that say something else of the page than the page itself: none

| Measure | Result |
|---|---|
| whole tasks right | 40 of 40 (100.0%) |
| match accuracy (the cursor gets to the right control) | 37 of 37 (100.0%) |
| - on screen when asked | 14 of 14 (100.0%) |
| - not on screen when asked | 21 of 21 (100.0%) |
| - canvas | 2 of 2 (100.0%) |
| "not on screen" cases: said so, and the way there led to it | 21 of 21 (100.0%) |
| on screen, and said to be | 14 of 14 (100.0%) |
| cursor on a wrong control | 0 of 37 (0.0%) of the steps that show one |
| steps whose way there led nowhere | 0 |
| questions the docs do not cover, declined | 3 of 3 (100.0%) |
| questions the docs cover, declined | 0 |
| no usable answer | 0 |
| found by | key 36, selector 1 |
| describing the page | median 287 ms |
| user text in what was told of the page | 0 |

## Tasks

| Task | Where | Right | Steps |
|---|---|---|---|
| audio-hold | here | yes | btnAudioHold: btnAudioHold |
| limit-playback | here | yes | btnWorkAreaPlay: btnWorkAreaPlay |
| compact-tracks | here | yes | track-size:s: track-size:s |
| vertical-canvas | here | yes | aspectSel: aspectSel |
| project-fps | here | yes | fpsSel: fpsSel |
| extract-range | here | yes | btnExtract: btnExtract |
| rolling-edit | here | yes | edit-tool:roll: edit-tool:roll |
| slide-clip | here | yes | edit-tool:slide: edit-tool:slide |
| snap-targets | here | yes | btnSnapMenu: btnSnapMenu |
| bin-search | here | yes | binSearch: binSearch |
| list-view | here | yes | binViewBtn: binViewBtn |
| untarget-track | here | yes | track:target: track:target |
| timecode | here | yes | ui:uvyxsc1xba: css:#tcCurrent |
| rotate-title | here | yes | ui:1yt3589c4wl: css:#inspector [data-k="rotation"] |
| second-timeline | away | yes | ctx:sequence:new-sequence: Sequences → ctx:sequence:new-sequence |
| sound-effects | away | yes | tab:sfx: Audio → tab:sfx |
| star-shape | away | yes | tab:shapes: Graphics → tab:shapes |
| lower-thirds | away | yes | tab:templates: Graphics → tab:templates |
| slow-clip | away | yes | ui:1zj1h5m1qfc: Video clip → css:#inspector [data-k="speed"] |
| half-transparent | away | yes | ui:bykesjll2j: Image clip → css:#inspector [data-k="opacity"] |
| title-words | away | yes | insp:text:content: Title clip → insp:text:content |
| export-loudness | away | yes | dlvLoud: ⬇ Export → dlvLoud |
| copyright-note | away | yes | dlvMetaCopyright: ⬇ Export → File name and metadata → dlvMetaCopyright |
| mov-file | away | yes | dlvContainer: ⬇ Export → dlvContainer |
| batch-output | away | yes | dlvBatchAdd: ⬇ Export → dlvBatchAdd |
| save-preset | away | yes | dlvSaveBtn: ⬇ Export → dlvSaveBtn |
| archived-projects | away | yes | pj-view:archived: Projects → pj-view:archived |
| tablet-layout | away | yes | setLayout: Settings → setLayout |
| find-pauses | away | yes | ctx:clip:find-silences: Audio clip → ctx:clip:find-silences |
| split-off-sound | away | yes | ctx:clip:unlink-audio-video: Audio clip → ctx:clip:unlink-audio-video |
| tag-media | away | yes | ctx:media:tags: Media item → ctx:media:tags |
| bin-folder | away | yes | ctx:project-tab:new-folder: Project → ctx:project-tab:new-folder |
| best-moments | away | yes | ctx:sequence:highlights: Sequences → ctx:sequence:highlights |
| submix-bus | away | yes | ui:1lsr6zu5gsb: Mixer → css:.mix-add |
| look-up-shortcut | away | yes | helpFilter: ? → helpFilter |
| drag-marker | canvas | yes | ui:21sckxa9hpn: css:#ruler |
| resize-on-preview | canvas | yes | ui:wwshlzhz4d: css:#preview |
| edit-together | none | yes | not_in_docs |
| premiere-xml | none | yes | not_in_docs |
| translate-captions | none | yes | not_in_docs |
