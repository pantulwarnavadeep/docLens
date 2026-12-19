# fablecut Q/A eval

- date: 2026-12-19T01:00
- cases file: evals\fablecut\qa.toml
- graded: answers
- models: groq-gpt-oss-120b, groq-gpt-oss-20b, openrouter-free
- agent weight: 0.85

| Metric | Value |
|---|---|
| Cases (answerable / not in docs) | 60 / 8 |
| recall@6 | 98.3% |
| MRR@6 | 0.856 |
| Citation accuracy | 94.9% |
| Fact accuracy | 91.7% |
| Hallucination rate | 0.0% |
| Answered | 59 |
| Answerable but declined | 1 |
| Not in docs but answered | 0 |
| Answers with a term in no excerpt | 0 |
| Answers with a term only in an uncited excerpt | 0 |
| Failed (no valid reply) | 0 |
| Best score, answerable: min / median | 0.042 / 0.894 |
| Best score, not in docs: max | 0.141 |

| Case | Gold rank | Best score | Status | Cited gold | Missing facts | Flags |
|---|---|---|---|---|---|---|
| split-at-playhead | 1 | 0.975 | answered | yes | - | - |
| ripple-delete | 1 | 0.964 | answered | yes | - | - |
| undo | 1 | 0.453 | answered | yes | - | - |
| trim-to-playhead | 1 | 0.942 | answered | yes | - | - |
| add-transition | 1 | 0.953 | answered | yes | - | - |
| disable-clip | 1 | 0.885 | answered | yes | - | - |
| unlink-audio | 1 | 0.976 | answered | yes | - | - |
| find-gaps | 1 | 0.856 | answered | yes | - | - |
| close-gap | 1 | 0.975 | answered | yes | - | - |
| ripple-tool | 1 | 0.168 | answered | yes | - | - |
| slip-clip | 1 | 0.990 | answered | yes | - | - |
| lift-vs-extract | 2 | 0.887 | answered | no | gap | - |
| lock-track | 1 | 0.923 | answered | yes | - | - |
| solo-track | 1 | 0.482 | answered | yes | - | - |
| add-video-track | 2 | 0.311 | answered | yes | - | - |
| remove-track | 1 | 0.960 | answered | yes | right-click | - |
| target-tracks | 4 | 0.355 | answered | yes | - | - |
| play-reverse | - | 0.280 | answered | no | - | - |
| step-frame | 1 | 0.786 | answered | yes | - | - |
| type-timecode | 1 | 0.391 | answered | yes | - | - |
| next-cut | 2 | 0.974 | answered | yes | - | - |
| snapping | 2 | 0.042 | not_in_docs | - | N | - |
| search-commands | 1 | 0.747 | answered | yes | - | - |
| select-all | 2 | 0.938 | answered | no | - | - |
| add-to-selection | 1 | 0.446 | answered | yes | - | - |
| set-in-out | 1 | 0.931 | answered | yes | - | - |
| add-marker | 1 | 0.932 | answered | yes | - | - |
| next-marker | 2 | 0.972 | answered | yes | - | - |
| next-keyframe | 1 | 0.990 | answered | yes | - | - |
| reset-property | 1 | 0.994 | answered | yes | - | - |
| add-keyframe | 1 | 0.979 | answered | yes | - | - |
| crossfade | 2 | 0.920 | answered | yes | - | - |
| normalize-loudness | 1 | 0.861 | answered | yes | - | - |
| auto-duck | 1 | 0.958 | answered | yes | - | 2 tries |
| remove-silences | 2 | 0.730 | answered | yes | - | - |
| audio-hold | 1 | 0.672 | answered | yes | one frame | - |
| cut-transcript-words | 2 | 0.932 | answered | yes | - | - |
| add-captions | 1 | 0.867 | answered | yes | - | - |
| import-url | 1 | 0.806 | answered | yes | - | - |
| relink-offline | 1 | 0.700 | answered | yes | - | - |
| create-proxy | 1 | 0.884 | answered | yes | - | 2 tries |
| bin-folder | 1 | 0.902 | answered | yes | - | - |
| save-version | 1 | 0.938 | answered | yes | - | - |
| restore-version | 2 | 0.713 | answered | yes | - | 2 tries |
| projects-dashboard | 1 | 0.982 | answered | yes | - | - |
| new-sequence | 1 | 0.633 | answered | yes | - | - |
| color-workspace | 3 | 0.795 | answered | yes | - | - |
| white-balance | 1 | 0.609 | answered | yes | - | - |
| close-mask-pen | 1 | 0.400 | answered | yes | - | - |
| track-point | 2 | 0.949 | answered | yes | - | - |
| export-range | 1 | 0.723 | answered | yes | - | - |
| export-file-name | 1 | 0.378 | answered | yes | - | - |
| export-tiktok | 4 | 0.753 | answered | yes | - | - |
| batch-export | 1 | 0.803 | answered | yes | - | - |
| requirements | 1 | 0.975 | answered | yes | - | 2 tries |
| lan-access | 1 | 0.980 | answered | yes | - | - |
| data-dir | 1 | 0.976 | answered | yes | - | - |
| studio-claude-code | 1 | 0.984 | answered | yes | - | - |
| studio-firefox | 1 | 0.993 | answered | yes | - | - |
| send-to-device | 1 | 0.968 | answered | yes | zip | - |
| no-3d-camera | n/a | 0.013 | not_in_docs | - | - | - |
| no-dvd | n/a | 0.014 | not_in_docs | - | - | - |
| no-stabilize | n/a | 0.016 | not_in_docs | - | - | - |
| no-multicam | n/a | 0.090 | not_in_docs | - | - | - |
| no-vst | n/a | 0.030 | not_in_docs | - | - | - |
| no-password | n/a | 0.141 | not_in_docs | - | - | - |
| no-light-theme | n/a | 0.060 | not_in_docs | - | - | - |
| no-voiceover | n/a | 0.028 | not_in_docs | - | - | - |
