# Questions matched with recipes

- app: fablecut 1.24.0
- date: 2026-12-22T22:16
- recipes: 36 that worked when played
- finder: 8 nearest by meaning (bge-m3), read by the reranker
- rewrite: on, when the question alone fits no recipe
- time per question: median 0.26 s
- a recipe chosen with no model call: 68 of 114

## At bar 0.1 and margin 0.1

| Asked | Cases | Right | Wrong | Missed | Declined |
|---|---|---|---|---|---|
| original | 37 | 35 | 2 | 0 | 0 |
| everyday | 37 | 22 | 11 | 4 | 0 |
| short | 37 | 25 | 7 | 5 | 0 |
| not covered | 3 | 0 | 2 | 0 | 1 |

## Other bars and margins

right / wrong of the cases of each kind

| Bar | Margin | original | everyday | short | not covered |
|---|---|---|---|---|---|
| 0.1 | 0.0 | 35 / 2 | 21 / 16 | 26 / 9 | 0 / 2 |
| 0.1 | 0.05 | 35 / 2 | 21 / 14 | 26 / 8 | 0 / 2 |
| 0.1 | 0.1 | 35 / 2 | 22 / 11 | 25 / 7 | 0 / 2 |
| 0.1 | 0.2 | 30 / 1 | 18 / 8 | 22 / 5 | 0 / 2 |
| 0.2 | 0.0 | 31 / 1 | 21 / 15 | 26 / 9 | 0 / 2 |
| 0.2 | 0.05 | 31 / 1 | 21 / 13 | 26 / 8 | 0 / 2 |
| 0.2 | 0.1 | 31 / 1 | 21 / 11 | 25 / 7 | 0 / 2 |
| 0.2 | 0.2 | 30 / 1 | 18 / 8 | 22 / 5 | 0 / 2 |
| 0.3 | 0.0 | 29 / 1 | 18 / 14 | 25 / 9 | 0 / 2 |
| 0.3 | 0.05 | 29 / 1 | 18 / 11 | 25 / 8 | 0 / 2 |
| 0.3 | 0.1 | 29 / 1 | 18 / 10 | 24 / 7 | 0 / 2 |
| 0.3 | 0.2 | 28 / 1 | 17 / 8 | 22 / 5 | 0 / 2 |
| 0.4 | 0.0 | 25 / 1 | 16 / 13 | 23 / 9 | 0 / 1 |
| 0.4 | 0.05 | 25 / 1 | 16 / 10 | 23 / 8 | 0 / 1 |
| 0.4 | 0.1 | 25 / 1 | 16 / 9 | 22 / 7 | 0 / 1 |
| 0.4 | 0.2 | 24 / 1 | 16 / 7 | 21 / 5 | 0 / 1 |
| 0.5 | 0.0 | 25 / 1 | 12 / 12 | 21 / 8 | 0 / 1 |
| 0.5 | 0.05 | 25 / 1 | 12 / 9 | 21 / 7 | 0 / 1 |
| 0.5 | 0.1 | 25 / 1 | 12 / 8 | 20 / 6 | 0 / 1 |
| 0.5 | 0.2 | 24 / 1 | 12 / 6 | 19 / 4 | 0 / 1 |
| 0.6 | 0.0 | 24 / 0 | 10 / 10 | 21 / 6 | 0 / 1 |
| 0.6 | 0.05 | 24 / 0 | 10 / 7 | 21 / 5 | 0 / 1 |
| 0.6 | 0.1 | 24 / 0 | 10 / 6 | 20 / 4 | 0 / 1 |
| 0.6 | 0.2 | 23 / 0 | 10 / 4 | 19 / 2 | 0 / 1 |
| 0.7 | 0.0 | 22 / 0 | 10 / 9 | 20 / 5 | 0 / 1 |
| 0.7 | 0.05 | 22 / 0 | 10 / 6 | 20 / 4 | 0 / 1 |
| 0.7 | 0.1 | 22 / 0 | 10 / 6 | 19 / 3 | 0 / 1 |
| 0.7 | 0.2 | 21 / 0 | 10 / 4 | 18 / 1 | 0 / 1 |
| 0.8 | 0.0 | 20 / 0 | 10 / 6 | 17 / 4 | 0 / 1 |
| 0.8 | 0.05 | 20 / 0 | 10 / 4 | 17 / 3 | 0 / 1 |
| 0.8 | 0.1 | 20 / 0 | 10 / 4 | 16 / 2 | 0 / 1 |
| 0.8 | 0.2 | 19 / 0 | 10 / 2 | 16 / 1 | 0 / 1 |
| 0.9 | 0.0 | 15 / 0 | 6 / 5 | 14 / 4 | 0 / 0 |
| 0.9 | 0.05 | 15 / 0 | 6 / 3 | 14 / 3 | 0 / 0 |
| 0.9 | 0.1 | 15 / 0 | 6 / 3 | 13 / 2 | 0 / 0 |
| 0.9 | 0.2 | 14 / 0 | 6 / 2 | 13 / 1 | 0 / 0 |

## Each question

| Task | Asked | Question | Want | Best three | Result |
|---|---|---|---|---|---|
| audio-hold | original | How do I keep hearing the sound of the current frame while playback is paused? | audio-hold | audio-hold 0.24, limit-playback 0.00, find-pauses 0.00 | right |
| audio-hold | everyday | when I stop the video I still want to hear the audio where it's parked | audio-hold | audio-hold 0.04, split-off-sound 0.00, sound-effects 0.00; rewritten: audio-hold 1.00, limit-playback 0.05, export-loudness 0.03 | right |
| audio-hold | short | hear audio while paused | audio-hold | audio-hold 0.68, sound-effects 0.00, find-pauses 0.00 | right |
| limit-playback | original | How do I make playback stay between my IN and OUT marks? | limit-playback | limit-playback 0.62, extract-range 0.05, rolling-edit 0.00 | right |
| limit-playback | everyday | i only want it to play the bit i marked, not the whole thing | limit-playback | limit-playback 0.84, drag-marker 0.18, audio-hold 0.12 | right |
| limit-playback | short | loop just my selection | limit-playback | rolling-edit 0.32, rotate-title 0.30, tablet-layout 0.28; rewritten: rotate-title 0.98, slide-clip 0.78, second-timeline 0.75 | wrong |
| compact-tracks | original | How do I make the timeline tracks smaller, without thumbnails? | compact-tracks | compact-tracks 0.36, half-transparent 0.01, best-moments 0.00 | right |
| compact-tracks | everyday | the rows at the bottom are too tall, can I squash them and hide the little pictures | compact-tracks | tablet-layout 0.00, compact-tracks 0.00, extract-range 0.00; rewritten: bin-folder 0.80, compact-tracks 0.62, second-timeline 0.09 | wrong |
| compact-tracks | short | smaller tracks | compact-tracks | second-timeline 0.24, compact-tracks 0.23, untarget-track 0.21; rewritten: second-timeline 0.67, untarget-track 0.33, compact-tracks 0.31 | wrong |
| vertical-canvas | original | How do I change my project's canvas to vertical 9:16? | vertical-canvas | vertical-canvas 0.18, bin-folder 0.00, star-shape 0.00 | right |
| vertical-canvas | everyday | I want my video to be portrait for TikTok | vertical-canvas | tablet-layout 0.00, rotate-title 0.00, resize-on-preview 0.00; rewritten: vertical-canvas 1.00, save-preset 0.74, batch-output 0.24 | right |
| vertical-canvas | short | make it vertical | vertical-canvas | rotate-title 0.59, vertical-canvas 0.15, slide-clip 0.14 | wrong |
| project-fps | original | How do I set the frame rate of my project? | project-fps | project-fps 0.38, slow-clip 0.00, batch-output 0.00 | right |
| project-fps | everyday | my video should be 60 frames a second, where do I change that | project-fps | slow-clip 0.19, project-fps 0.10, limit-playback 0.05; rewritten: project-fps 0.98, slow-clip 0.72, second-timeline 0.13 | right |
| project-fps | short | change fps | project-fps | project-fps 0.37, slow-clip 0.21, compact-tracks 0.04 | right |
| extract-range | original | How do I remove the part between IN and OUT and close the gap in one go? | extract-range | extract-range 1.00, limit-playback 0.01, rolling-edit 0.00 | right |
| extract-range | everyday | cut out the section I selected and pull everything after it back | extract-range | rotate-title 0.03, extract-range 0.02, tablet-layout 0.02; rewritten: rotate-title 0.75, slide-clip 0.55, find-pauses 0.41 | wrong |
| extract-range | short | delete selection and close gap | extract-range | extract-range 0.94, snap-targets 0.00, tablet-layout 0.00 | right |
| rolling-edit | original | How do I move the cut between two clips without anything else moving? | rolling-edit | rolling-edit 1.00, slide-clip 0.33, rotate-title 0.01 | right |
| rolling-edit | everyday | shift the point where one shot changes to the next without changing the total length | rolling-edit | rotate-title 0.16, rolling-edit 0.11, slide-clip 0.05; rewritten: slide-clip 0.99, rotate-title 0.98, rolling-edit 0.93 | missed |
| rolling-edit | short | move an edit point | rolling-edit | rotate-title 0.44, rolling-edit 0.13, slide-clip 0.04 | wrong |
| slide-clip | original | How do I move a clip so that its neighbours trim to make room? | slide-clip | slide-clip 0.99, rolling-edit 0.15, rotate-title 0.07 | right |
| slide-clip | everyday | drag a shot earlier and have the shots around it get shorter or longer to fit | slide-clip | slide-clip 0.17, rolling-edit 0.14, rotate-title 0.04; rewritten: slide-clip 0.92, rotate-title 0.67, rolling-edit 0.64 | right |
| slide-clip | short | slide edit | slide-clip | slide-clip 0.91, rolling-edit 0.21, tablet-layout 0.17 | right |
| snap-targets | original | How do I choose which things clips snap to? | snap-targets | snap-targets 0.01, slide-clip 0.00, rolling-edit 0.00; rewritten: snap-targets 1.00, untarget-track 0.69, slow-clip 0.35 | right |
| snap-targets | everyday | clips keep sticking to markers, I want to pick what they stick to | snap-targets | drag-marker 0.46, rolling-edit 0.02, tablet-layout 0.01 | wrong |
| snap-targets | short | snapping settings | snap-targets | snap-targets 0.85, tablet-layout 0.12, save-preset 0.01 | right |
| bin-search | original | How do I search my Project bin for files with a certain codec or resolution? | bin-search | bin-search 0.61, bin-folder 0.09, tag-media 0.00 | right |
| bin-search | everyday | find all my 4K clips in the media list | bin-search | list-view 0.76, bin-search 0.10, tag-media 0.00 | wrong |
| bin-search | short | filter media by resolution | bin-search | bin-search 0.79, list-view 0.02, project-fps 0.02 | right |
| list-view | original | How do I show the files in the bin as a list with columns? | list-view | list-view 0.07, tag-media 0.06, lower-thirds 0.03; rewritten: list-view 0.87, tag-media 0.06, lower-thirds 0.04 | right |
| list-view | everyday | show my imported files as a table instead of thumbnails | list-view | compact-tracks 0.05, mov-file 0.01, lower-thirds 0.00; rewritten: list-view 0.57, look-up-shortcut 0.17, tablet-layout 0.07 | right |
| list-view | short | list view for media | list-view | list-view 1.00, bin-search 0.94, tag-media 0.12; rewritten: list-view 1.00, bin-search 0.94, tag-media 0.43 | missed |
| untarget-track | original | How do I keep one track out of splits and ripples without locking it? | untarget-track | untarget-track 0.00, extract-range 0.00, rolling-edit 0.00; rewritten: untarget-track 0.16, extract-range 0.03, rolling-edit 0.01 | right |
| untarget-track | everyday | I don't want cuts to affect the music track but I still want to edit it | untarget-track | rolling-edit 0.02, untarget-track 0.02, rotate-title 0.01; rewritten: audio-hold 0.63, limit-playback 0.57, split-off-sound 0.22 | missed |
| untarget-track | short | exclude a track from edits | untarget-track | untarget-track 0.04, split-off-sound 0.01, extract-range 0.01; rewritten: untarget-track 0.50, snap-targets 0.10, extract-range 0.08 | right |
| timecode | original | How do I jump to an exact time by typing it? | - | title-words 0.00, drag-marker 0.00, audio-hold 0.00; rewritten: second-timeline 0.58, look-up-shortcut 0.12, drag-marker 0.05 | wrong |
| timecode | everyday | go straight to 1 minute 20 seconds | - | slow-clip 0.34, second-timeline 0.02, audio-hold 0.00 | wrong |
| timecode | short | go to a time | - | second-timeline 0.08, drag-marker 0.01, slide-clip 0.01; rewritten: untarget-track 0.57, second-timeline 0.29, drag-marker 0.22 | wrong |
| rotate-title | original | How do I rotate this title by an exact angle? | rotate-title | rotate-title 0.92, title-words 0.00, slide-clip 0.00 | right |
| rotate-title | everyday | tilt my text by exactly 15 degrees | rotate-title | rotate-title 0.46, rolling-edit 0.06, vertical-canvas 0.01 | right |
| rotate-title | short | rotate text | rotate-title | rolling-edit 0.96, rotate-title 0.95, slide-clip 0.20; rewritten: rotate-title 1.00, rolling-edit 0.97, slide-clip 0.90 | missed |
| second-timeline | original | How do I add a second timeline to this project? | second-timeline | second-timeline 0.84, title-words 0.00, best-moments 0.00 | right |
| second-timeline | everyday | I need another separate edit in the same project | second-timeline | second-timeline 0.36, rolling-edit 0.04, batch-output 0.01 | right |
| second-timeline | short | new sequence | second-timeline | second-timeline 0.99, untarget-track 0.08, slide-clip 0.04 | right |
| sound-effects | original | Where can I find sound effects to add? | sound-effects | sound-effects 0.01, audio-hold 0.00, submix-bus 0.00; rewritten: sound-effects 0.94, list-view 0.83, audio-hold 0.49 | right |
| sound-effects | everyday | I need a whoosh sound | sound-effects | audio-hold 0.03, export-loudness 0.01, sound-effects 0.00; rewritten: sound-effects 0.37, audio-hold 0.21, untarget-track 0.10 | right |
| sound-effects | short | sfx | sound-effects | sound-effects 0.92, second-timeline 0.07, star-shape 0.02 | right |
| star-shape | original | How do I put a star shape in my video? | star-shape | star-shape 0.17, rolling-edit 0.00, slide-clip 0.00 | right |
| star-shape | everyday | draw a star on top of my video | star-shape | star-shape 0.12, rotate-title 0.07, drag-marker 0.02; rewritten: star-shape 0.95, tablet-layout 0.28, vertical-canvas 0.08 | right |
| star-shape | short | add a shape | star-shape | star-shape 0.71, tablet-layout 0.56, vertical-canvas 0.19 | right |
| lower-thirds | original | Where are the ready-made lower thirds and logo animations? | lower-thirds | lower-thirds 0.31, tablet-layout 0.00, star-shape 0.00 | right |
| lower-thirds | everyday | those name tags that show up at the bottom of the screen, are there templates | lower-thirds | lower-thirds 0.27, tablet-layout 0.00, tag-media 0.00 | right |
| lower-thirds | short | lower third templates | lower-thirds | lower-thirds 0.99, tablet-layout 0.01, star-shape 0.00 | right |
| slow-clip | original | How do I slow down a video clip? | slow-clip | slow-clip 0.25, half-transparent 0.00, rolling-edit 0.00 | right |
| slow-clip | everyday | my video plays too fast, I want slow motion | slow-clip | slow-clip 0.47, limit-playback 0.06, project-fps 0.02 | right |
| slow-clip | short | slow motion | slow-clip | rotate-title 0.76, slide-clip 0.56, slow-clip 0.40 | wrong |
| half-transparent | original | How do I make a picture half transparent? | half-transparent | half-transparent 0.00, star-shape 0.00, rolling-edit 0.00; rewritten: half-transparent 0.98, vertical-canvas 0.21, star-shape 0.17 | right |
| half-transparent | everyday | I want to see through my photo a bit | half-transparent | half-transparent 0.01, rolling-edit 0.00, list-view 0.00; rewritten: star-shape 0.58, tablet-layout 0.14, drag-marker 0.06 | wrong |
| half-transparent | short | fade an image | half-transparent | rotate-title 0.13, half-transparent 0.06, slide-clip 0.01; rewritten: rotate-title 0.91, half-transparent 0.68, slow-clip 0.21 | wrong |
| title-words | original | How do I change the words of a title? | title-words | title-words 0.78, rotate-title 0.01, look-up-shortcut 0.00 | right |
| title-words | everyday | fix a typo in my text on screen | title-words | tablet-layout 0.00, half-transparent 0.00, title-words 0.00; rewritten: rotate-title 0.54, slide-clip 0.14, title-words 0.13 | wrong |
| title-words | short | edit text | title-words | title-words 0.11, tablet-layout 0.10, lower-thirds 0.05; rewritten: title-words 0.50, rolling-edit 0.17, lower-thirds 0.11 | right |
| export-loudness | original | How do I set the loudness of the exported file to -14 LUFS? | export-loudness | export-loudness 0.19, mov-file 0.03, batch-output 0.00 | right |
| export-loudness | everyday | make my exported video as loud as youtube wants | export-loudness | export-loudness 0.40, mov-file 0.01, batch-output 0.00 | right |
| export-loudness | short | normalize export loudness | export-loudness | export-loudness 0.97, mov-file 0.04, batch-output 0.04 | right |
| copyright-note | original | How do I put a copyright note into the exported file? | copyright-note | copyright-note 0.83, mov-file 0.01, tag-media 0.00 | right |
| copyright-note | everyday | add my name as the copyright owner in the video file info | copyright-note | copyright-note 0.04, tag-media 0.00, title-words 0.00; rewritten: copyright-note 0.82, tag-media 0.05, save-preset 0.05 | right |
| copyright-note | short | export metadata | copyright-note | copyright-note 1.00, mov-file 0.42, batch-output 0.08 | right |
| mov-file | original | How do I export a MOV file instead of MP4? | mov-file | copyright-note 0.01, batch-output 0.01, mov-file 0.01; rewritten: mov-file 0.99, batch-output 0.53, copyright-note 0.03 | right |
| mov-file | everyday | I need a QuickTime file not mp4 | mov-file | slow-clip 0.00, copyright-note 0.00, split-off-sound 0.00; rewritten: batch-output 0.92, copyright-note 0.70, mov-file 0.56 | wrong |
| mov-file | short | export as mov | mov-file | mov-file 0.28, batch-output 0.25, copyright-note 0.05; rewritten: mov-file 0.99, batch-output 0.49, save-preset 0.11 | right |
| batch-output | original | How do I add my current export settings as another output of a batch export? | batch-output | batch-output 0.89, save-preset 0.01, copyright-note 0.00 | right |
| batch-output | everyday | export the same thing in another format at the same time | batch-output | batch-output 0.82, mov-file 0.54, copyright-note 0.29 | right |
| batch-output | short | add output | batch-output | batch-output 0.20, sound-effects 0.07, extract-range 0.04 | right |
| save-preset | original | How do I keep my export settings as my own preset? | save-preset | save-preset 0.88, batch-output 0.02, copyright-note 0.01 | right |
| save-preset | everyday | I use the same export settings every time, can I save them | save-preset | save-preset 0.22, batch-output 0.03, copyright-note 0.01 | right |
| save-preset | short | save export settings | save-preset | save-preset 0.88, batch-output 0.23, mov-file 0.12 | right |
| archived-projects | original | Where do I find a project that I archived? | archived-projects | archived-projects 0.96, bin-folder 0.01, lower-thirds 0.00 | right |
| archived-projects | everyday | I hid an old project and now can't find it | archived-projects | archived-projects 0.18, bin-folder 0.03, second-timeline 0.01 | right |
| archived-projects | short | archived projects | archived-projects | archived-projects 1.00, second-timeline 0.46, bin-folder 0.44 | right |
| tablet-layout | original | How do I make the editor use the tablet layout? | tablet-layout | tablet-layout 0.00, resize-on-preview 0.00, drag-marker 0.00; rewritten: tablet-layout 0.60, lower-thirds 0.04, resize-on-preview 0.02 | right |
| tablet-layout | everyday | I'm on an iPad and the screen is cramped | tablet-layout | tablet-layout 0.01, half-transparent 0.00, resize-on-preview 0.00; rewritten: vertical-canvas 0.99, tablet-layout 0.52, rotate-title 0.07 | wrong |
| tablet-layout | short | tablet mode | tablet-layout | resize-on-preview 0.05, tablet-layout 0.03, sound-effects 0.00; rewritten: resize-on-preview 0.05, tablet-layout 0.03, look-up-shortcut 0.00 | missed |
| find-pauses | original | How do I mark every pause in a recording on the timeline? | find-pauses | find-pauses 0.99, best-moments 0.01, drag-marker 0.01 | right |
| find-pauses | everyday | put a marker wherever nobody is talking | find-pauses | drag-marker 0.23, find-pauses 0.16, limit-playback 0.00; rewritten: drag-marker 1.00, find-pauses 0.99, snap-targets 0.08 | missed |
| find-pauses | short | detect silence | find-pauses | find-pauses 0.31, untarget-track 0.01, audio-hold 0.00 | right |
| split-off-sound | original | How do I separate a video from its sound so I can move them apart? | split-off-sound | split-off-sound 0.98, slide-clip 0.00, rolling-edit 0.00 | right |
| split-off-sound | everyday | I want to move the audio away from the picture | split-off-sound | sound-effects 0.05, audio-hold 0.03, split-off-sound 0.03; rewritten: untarget-track 0.98, audio-hold 0.86, rotate-title 0.55 | wrong |
| split-off-sound | short | detach audio | split-off-sound | split-off-sound 0.07, sound-effects 0.04, limit-playback 0.02; rewritten: find-pauses 0.95, split-off-sound 0.86, rotate-title 0.08 | missed |
| tag-media | original | How do I give a file in the bin a tag? | tag-media | tag-media 0.99, lower-thirds 0.01, copyright-note 0.00 | right |
| tag-media | everyday | label my clips so I can find them later | tag-media | tag-media 0.01, rotate-title 0.00, untarget-track 0.00; rewritten: tag-media 0.21, slow-clip 0.09, slide-clip 0.04 | right |
| tag-media | short | tag a file | tag-media | tag-media 0.95, copyright-note 0.02, lower-thirds 0.01 | right |
| bin-folder | original | How do I make a folder in the Project bin? | bin-folder | bin-folder 1.00, tag-media 0.00, lower-thirds 0.00 | right |
| bin-folder | everyday | organise my imported files into groups | bin-folder | tag-media 0.02, batch-output 0.01, mov-file 0.01; rewritten: bin-folder 0.97, second-timeline 0.05, batch-output 0.03 | right |
| bin-folder | short | new folder | bin-folder | bin-folder 0.99, mov-file 0.05, tablet-layout 0.04 | right |
| best-moments | original | How do I turn a long recording into a short edit of its best moments? | best-moments | best-moments 1.00, rolling-edit 0.00, resize-on-preview 0.00 | right |
| best-moments | everyday | I have an hour of footage, make me a 1 minute highlight | best-moments | best-moments 0.82, slow-clip 0.06, audio-hold 0.01 | right |
| best-moments | short | auto highlights | best-moments | best-moments 0.74, look-up-shortcut 0.07, tablet-layout 0.05 | right |
| submix-bus | original | How do I send several tracks through one shared fader? | submix-bus | second-timeline 0.00, untarget-track 0.00, batch-output 0.00; rewritten: untarget-track 0.17, audio-hold 0.04, submix-bus 0.02 | wrong |
| submix-bus | everyday | control the volume of all my dialogue tracks with one slider | submix-bus | tablet-layout 0.00, audio-hold 0.00, limit-playback 0.00; rewritten: audio-hold 0.24, list-view 0.08, bin-search 0.07 | wrong |
| submix-bus | short | audio bus | submix-bus | audio-hold 0.10, submix-bus 0.06, sound-effects 0.00; rewritten: audio-hold 0.10, submix-bus 0.06, export-loudness 0.02 | missed |
| look-up-shortcut | original | How do I search the list of keyboard shortcuts? | look-up-shortcut | look-up-shortcut 0.98, list-view 0.00, bin-search 0.00 | right |
| look-up-shortcut | everyday | what's the key to do a split, I want to look it up | look-up-shortcut | extract-range 0.00, rolling-edit 0.00, slide-clip 0.00; rewritten: best-moments 0.80, rolling-edit 0.78, rotate-title 0.76 | missed |
| look-up-shortcut | short | find a shortcut | look-up-shortcut | look-up-shortcut 0.97, drag-marker 0.03, rotate-title 0.01 | right |
| drag-marker | original | How do I move a marker to another time with the mouse? | drag-marker | drag-marker 0.35, extract-range 0.00, slide-clip 0.00 | right |
| drag-marker | everyday | the marker is in the wrong place, I want to drag it | drag-marker | drag-marker 0.54, slide-clip 0.01, extract-range 0.00 | right |
| drag-marker | short | move marker | drag-marker | drag-marker 0.96, untarget-track 0.08, slide-clip 0.04 | right |
| resize-on-preview | original | How do I resize a clip directly on the preview? | resize-on-preview | resize-on-preview 0.79, slide-clip 0.01, half-transparent 0.01 | right |
| resize-on-preview | everyday | make the picture bigger by dragging its corner in the viewer | resize-on-preview | resize-on-preview 0.43, rolling-edit 0.10, slide-clip 0.09 | right |
| resize-on-preview | short | resize on the preview | resize-on-preview | resize-on-preview 0.87, rotate-title 0.10, half-transparent 0.02 | right |
| edit-together | not covered | How do I invite a teammate to edit the same project live with me? | - | second-timeline 0.00, batch-output 0.00, bin-folder 0.00; rewritten: second-timeline 0.37, rolling-edit 0.01, archived-projects 0.00 | wrong |
| premiere-xml | not covered | How do I export my timeline as an XML file for Premiere Pro? | - | copyright-note 0.00, batch-output 0.00, save-preset 0.00; rewritten: copyright-note 0.87, mov-file 0.33, batch-output 0.31 | wrong |
| translate-captions | not covered | How do I translate my captions into French automatically? | - | save-preset 0.00, batch-output 0.00, tablet-layout 0.00; rewritten: copyright-note 0.01, rotate-title 0.01, title-words 0.01 | declined |
