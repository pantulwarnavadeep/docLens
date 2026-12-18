# fablecut Q/A eval

- date: 2026-12-18T23:44
- cases file: evals\fablecut\qa.toml
- graded: retrieval
- models: none
- agent weight: 0.85

| Metric | Value |
|---|---|
| Cases (answerable / not in docs) | 60 / 8 |
| recall@6 | 98.3% |
| MRR@6 | 0.856 |
| Best score, answerable: min / median | 0.042 / 0.894 |
| Best score, not in docs: max | 0.141 |

| Case | Gold rank | Best score | Status | Cited gold | Missing facts | Flags |
|---|---|---|---|---|---|---|
| split-at-playhead | 1 | 0.975 | - | - | - | - |
| ripple-delete | 1 | 0.964 | - | - | - | - |
| undo | 1 | 0.453 | - | - | - | - |
| trim-to-playhead | 1 | 0.942 | - | - | - | - |
| add-transition | 1 | 0.953 | - | - | - | - |
| disable-clip | 1 | 0.885 | - | - | - | - |
| unlink-audio | 1 | 0.976 | - | - | - | - |
| find-gaps | 1 | 0.856 | - | - | - | - |
| close-gap | 1 | 0.975 | - | - | - | - |
| ripple-tool | 1 | 0.168 | - | - | - | - |
| slip-clip | 1 | 0.990 | - | - | - | - |
| lift-vs-extract | 2 | 0.887 | - | - | - | - |
| lock-track | 1 | 0.923 | - | - | - | - |
| solo-track | 1 | 0.482 | - | - | - | - |
| add-video-track | 2 | 0.311 | - | - | - | - |
| remove-track | 1 | 0.960 | - | - | - | - |
| target-tracks | 4 | 0.355 | - | - | - | - |
| play-reverse | - | 0.280 | - | - | - | - |
| step-frame | 1 | 0.786 | - | - | - | - |
| type-timecode | 1 | 0.391 | - | - | - | - |
| next-cut | 2 | 0.974 | - | - | - | - |
| snapping | 2 | 0.042 | - | - | - | - |
| search-commands | 1 | 0.747 | - | - | - | - |
| select-all | 2 | 0.938 | - | - | - | - |
| add-to-selection | 1 | 0.446 | - | - | - | - |
| set-in-out | 1 | 0.931 | - | - | - | - |
| add-marker | 1 | 0.932 | - | - | - | - |
| next-marker | 2 | 0.972 | - | - | - | - |
| next-keyframe | 1 | 0.990 | - | - | - | - |
| reset-property | 1 | 0.994 | - | - | - | - |
| add-keyframe | 1 | 0.979 | - | - | - | - |
| crossfade | 2 | 0.920 | - | - | - | - |
| normalize-loudness | 1 | 0.861 | - | - | - | - |
| auto-duck | 1 | 0.958 | - | - | - | - |
| remove-silences | 2 | 0.730 | - | - | - | - |
| audio-hold | 1 | 0.672 | - | - | - | - |
| cut-transcript-words | 2 | 0.932 | - | - | - | - |
| add-captions | 1 | 0.867 | - | - | - | - |
| import-url | 1 | 0.806 | - | - | - | - |
| relink-offline | 1 | 0.700 | - | - | - | - |
| create-proxy | 1 | 0.884 | - | - | - | - |
| bin-folder | 1 | 0.902 | - | - | - | - |
| save-version | 1 | 0.938 | - | - | - | - |
| restore-version | 2 | 0.713 | - | - | - | - |
| projects-dashboard | 1 | 0.982 | - | - | - | - |
| new-sequence | 1 | 0.633 | - | - | - | - |
| color-workspace | 3 | 0.795 | - | - | - | - |
| white-balance | 1 | 0.609 | - | - | - | - |
| close-mask-pen | 1 | 0.400 | - | - | - | - |
| track-point | 2 | 0.949 | - | - | - | - |
| export-range | 1 | 0.723 | - | - | - | - |
| export-file-name | 1 | 0.378 | - | - | - | - |
| export-tiktok | 4 | 0.753 | - | - | - | - |
| batch-export | 1 | 0.803 | - | - | - | - |
| requirements | 1 | 0.975 | - | - | - | - |
| lan-access | 1 | 0.980 | - | - | - | - |
| data-dir | 1 | 0.976 | - | - | - | - |
| studio-claude-code | 1 | 0.984 | - | - | - | - |
| studio-firefox | 1 | 0.993 | - | - | - | - |
| send-to-device | 1 | 0.968 | - | - | - | - |
| no-3d-camera | n/a | 0.013 | - | - | - | - |
| no-dvd | n/a | 0.014 | - | - | - | - |
| no-stabilize | n/a | 0.016 | - | - | - | - |
| no-multicam | n/a | 0.090 | - | - | - | - |
| no-vst | n/a | 0.030 | - | - | - | - |
| no-password | n/a | 0.141 | - | - | - | - |
| no-light-theme | n/a | 0.060 | - | - | - | - |
| no-voiceover | n/a | 0.028 | - | - | - | - |
