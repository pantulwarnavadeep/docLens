# Wording: fablecut 1.24.0

> Not a valid measurement as a whole: the free quotas ran out after 30 of 114 questions, and the run went on without the rewrite (`wording-eval` now stops instead). Only the first ten tasks, rewritten in all three wordings, compare with the other runs (decision 155).

- date: 2026-12-21T14:02
- rewrite: on
- rewritten: 30 of 114
- recordings: none

Offered: the right control is among the first N the model may pick from. Declined: the best excerpt is below the "not in the docs" bar, so no model is asked; for "not covered" tasks that is right, for the others wrong.

| asked | ways | offered @10 | offered @40 | declined | control unknown | median best |
|---|---|---|---|---|---|---|
| original | 37 | 28 | 33 | 0 | 0 | 0.743 |
| everyday | 37 | 19 | 27 | 3 | 0 | 0.179 |
| short | 37 | 31 | 34 | 0 | 0 | 0.498 |
| not covered | 3 | 0 | 0 | 0 | 0 | 0.13 |

## Each way of asking

| task | asked | question | offered at | best | searched also as |
|---|---|---|---|---|---|
| audio-hold | original | How do I keep hearing the sound of the current frame while playback is paused? | 1 | 0.5399 | Enable Audio hold to keep hearing the sound of the current frame while playback is paused; Audio hold; Audio hold setting; Play audio while paused |
| audio-hold | everyday | when I stop the video I still want to hear the audio where it's parked | 1 | 0.3634 | Enable Audio hold to keep audio playing when video is stopped; Audio hold; Audio playback on pause; Keep audio playing when video stopped |
| audio-hold | short | hear audio while paused | 1 | 0.2378 | Enable audio playback while paused; Audio hold; Playback while paused; Audio during pause |
| limit-playback | original | How do I make playback stay between my IN and OUT marks? | 2 | 0.8435 | Set playback to stay between IN and OUT marks; Loop playback between In and Out; Play between In and Out points; Enable playback loop |
| limit-playback | everyday | i only want it to play the bit i marked, not the whole thing | 4 | 0.0438 | Play only the marked segment; Trim clip; Set In and Out points; Range playback |
| limit-playback | short | loop just my selection | 5 | 0.2887 | Loop playback of the current selection; Loop selection playback; Repeat selected clip; Loop selected region |
| compact-tracks | original | How do I make the timeline tracks smaller, without thumbnails? | 2 | 0.6074 | Adjust timeline track size to be smaller without thumbnails; Timeline view and tracks size; Timeline zoom; Hide thumbnails in timeline |
| compact-tracks | everyday | the rows at the bottom are too tall, can I squash them and hide the little pictures | 24 | 0.6358 | Adjust track height and hide clip thumbnails in the Timeline view; How to change track height in Timeline view and tracks; Hide clip thumbnails in Timeline view; Adjust row size in Timeline view and tracks |
| compact-tracks | short | smaller tracks | 8 | 0.215 | Adjust track height in Timeline view; Resize tracks in Timeline view; Adjust track height; Change track size |
| vertical-canvas | original | How do I change my project's canvas to vertical 9:16? | 1 | 0.8209 | Set canvas aspect preset to vertical 9:16; Canvas aspect preset 9:16; Change project canvas to vertical aspect; Set project canvas aspect ratio |
| vertical-canvas | everyday | I want my video to be portrait for TikTok | 1 | 0.6123 | Set Canvas aspect preset to portrait (9:16) for TikTok; Canvas aspect preset; Change project aspect ratio to portrait; Portrait video export settings |
| vertical-canvas | short | make it vertical | 1 | 0.7445 | Set canvas aspect preset to vertical (9:16); Canvas aspect preset; Change aspect ratio to vertical; Vertical video orientation |
| project-fps | original | How do I set the frame rate of my project? | 1 | 0.9244 | Set the project frame rate; Change project frame rate; Adjust project frame rate setting; Project frame rate configuration |
| project-fps | everyday | my video should be 60 frames a second, where do I change that | 1 | 0.779 | Set the project frame rate to 60 fps; Project frame rate; Delivery export frame; Change frame rate |
| project-fps | short | change fps | 1 | 0.7555 | Change the project frame rate; Project frame rate; Delivery export frame rate; Adjust frame rate |
| extract-range | original | How do I remove the part between IN and OUT and close the gap in one go? | 2 | 0.9603 | Remove a segment between IN and OUT and close the gap; Ripple delete; Close gap after trim; Delete range and close gap |
| extract-range | everyday | cut out the section I selected and pull everything after it back | 17 | 0.9118 | Ripple delete selected section; Ripple delete; Delete and close gap; Close gap after cut |
| extract-range | short | delete selection and close gap | 8 | 0.9519 | Delete selection and close gap; Delete; Close gap; Ripple delete |
| rolling-edit | original | How do I move the cut between two clips without anything else moving? | 1 | 0.9876 | Roll edit the cut between two clips without moving other clips; Roll edit; Adjust edit point between clips; Trim edit without ripple |
| rolling-edit | everyday | shift the point where one shot changes to the next without changing the total length | 1 | 0.8935 | Roll edit the cut point between two clips; Rolling edit; Move edit point without changing total length; Adjust cut point between shots |
| rolling-edit | short | move an edit point | 6 | 0.4265 | Move an edit point; Ripple edit; Slide edit; Trim |
| slide-clip | original | How do I move a clip so that its neighbours trim to make room? | 3 | 0.983 | Use Ripple edit to move a clip and trim neighbours; Ripple edit; Move clip with ripple; Trim neighbours automatically |
| slide-clip | everyday | drag a shot earlier and have the shots around it get shorter or longer to fit | 11 | 0.768 | Use ripple edit to move a clip earlier and adjust surrounding clips; Ripple edit; Move clip with ripple; Adjust surrounding clips |
| slide-clip | short | slide edit | 4 | 0.8112 | Slide edit; Slide edit tool; Slide operation; Slide edit in Timeline |
| snap-targets | original | How do I choose which things clips snap to? | 1 | 0.743 | Choose snap targets for clips; Snap targets; Snap settings; Configure snapping |
| snap-targets | everyday | clips keep sticking to markers, I want to pick what they stick to | 1 | 0.6989 | Adjust snap targets for clips; Snap targets; Snap settings; Disable snap to markers |
| snap-targets | short | snapping settings | 8 | 0.1089 | Adjust Snap settings; Snap settings; Snap targets; Snap options |
| bin-search | original | How do I search my Project bin for files with a certain codec or resolution? | 1 | 0.9205 | Search the Project bin for files with a specific codec or resolution; Search Project bin by codec; Filter Project bin by resolution; Find files with specific codec in Project bin |
| bin-search | everyday | find all my 4K clips in the media list | 1 | 0.5952 | Search for 4K clips in the Project bin; Find 4K resolution clips in the bin; Filter media list by 4K resolution; Search Project bin for 3840x2160 clips |
| bin-search | short | filter media by resolution | no | 0.6562 |  |
| list-view | original | How do I show the files in the bin as a list with columns? | 2 | 0.8166 |  |
| list-view | everyday | show my imported files as a table instead of thumbnails | no | 0.0225 |  |
| list-view | short | list view for media | 1 | 0.9332 |  |
| untarget-track | original | How do I keep one track out of splits and ripples without locking it? | no | 0.82 |  |
| untarget-track | everyday | I don't want cuts to affect the music track but I still want to edit it | 28 | 0.3934 |  |
| untarget-track | short | exclude a track from edits | 32 | 0.2848 |  |
| timecode | original | How do I jump to an exact time by typing it? | 5 | 0.0988 |  |
| timecode | everyday | go straight to 1 minute 20 seconds | no | 0.0529 |  |
| timecode | short | go to a time | 7 | 0.0392 |  |
| rotate-title | original | How do I rotate this title by an exact angle? | 17 | 0.158 |  |
| rotate-title | everyday | tilt my text by exactly 15 degrees | 3 | 0.1154 |  |
| rotate-title | short | rotate text | 11 | 0.3326 |  |
| second-timeline | original | How do I add a second timeline to this project? | 29 | 0.2314 |  |
| second-timeline | everyday | I need another separate edit in the same project | no | 0.2691 |  |
| second-timeline | short | new sequence | 1 | 0.8548 |  |
| sound-effects | original | Where can I find sound effects to add? | 4 | 0.571 |  |
| sound-effects | everyday | I need a whoosh sound | 4 | 0.1788 |  |
| sound-effects | short | sfx | 1 | 0.4979 |  |
| star-shape | original | How do I put a star shape in my video? | 1 | 0.1984 |  |
| star-shape | everyday | draw a star on top of my video | 4 | 0.1564 |  |
| star-shape | short | add a shape | 4 | 0.7817 |  |
| lower-thirds | original | Where are the ready-made lower thirds and logo animations? | 1 | 0.8163 |  |
| lower-thirds | everyday | those name tags that show up at the bottom of the screen, are there templates | 1 | 0.0668 |  |
| lower-thirds | short | lower third templates | 1 | 0.8723 |  |
| slow-clip | original | How do I slow down a video clip? | 8 | 0.1629 |  |
| slow-clip | everyday | my video plays too fast, I want slow motion | 21 | 0.3724 |  |
| slow-clip | short | slow motion | no | 0.3402 |  |
| half-transparent | original | How do I make a picture half transparent? | 9 | 0.0362 |  |
| half-transparent | everyday | I want to see through my photo a bit | no | 0.0176 |  |
| half-transparent | short | fade an image | 4 | 0.1539 |  |
| title-words | original | How do I change the words of a title? | no | 0.1678 |  |
| title-words | everyday | fix a typo in my text on screen | 3 | 0.0102 |  |
| title-words | short | edit text | 4 | 0.5036 |  |
| export-loudness | original | How do I set the loudness of the exported file to -14 LUFS? | 1 | 0.8254 |  |
| export-loudness | everyday | make my exported video as loud as youtube wants | 6 | 0.4291 |  |
| export-loudness | short | normalize export loudness | 1 | 0.9041 |  |
| copyright-note | original | How do I put a copyright note into the exported file? | 1 | 0.0544 |  |
| copyright-note | everyday | add my name as the copyright owner in the video file info | 20 | 0.0233 |  |
| copyright-note | short | export metadata | 24 | 0.4491 |  |
| mov-file | original | How do I export a MOV file instead of MP4? | 1 | 0.5801 |  |
| mov-file | everyday | I need a QuickTime file not mp4 | 1 | 0.0454 |  |
| mov-file | short | export as mov | 3 | 0.6754 |  |
| batch-output | original | How do I add my current export settings as another output of a batch export? | 2 | 0.6314 |  |
| batch-output | everyday | export the same thing in another format at the same time | no | 0.133 |  |
| batch-output | short | add output | 1 | 0.8566 | Add an output in Export settings; Add output in Export; Add delivery preset; Add to export queue |
| save-preset | original | How do I keep my export settings as my own preset? | 1 | 0.4322 |  |
| save-preset | everyday | I use the same export settings every time, can I save them | 1 | 0.2119 |  |
| save-preset | short | save export settings | 1 | 0.7377 |  |
| archived-projects | original | Where do I find a project that I archived? | 3 | 0.8832 |  |
| archived-projects | everyday | I hid an old project and now can't find it | 3 | 0.0848 |  |
| archived-projects | short | archived projects | 1 | 0.868 |  |
| tablet-layout | original | How do I make the editor use the tablet layout? | 1 | 0.4597 |  |
| tablet-layout | everyday | I'm on an iPad and the screen is cramped | 4 | 0.0138 |  |
| tablet-layout | short | tablet mode | 1 | 0.0415 |  |
| find-pauses | original | How do I mark every pause in a recording on the timeline? | no | 0.8793 |  |
| find-pauses | everyday | put a marker wherever nobody is talking | 14 | 0.0305 |  |
| find-pauses | short | detect silence | 1 | 0.1528 |  |
| split-off-sound | original | How do I separate a video from its sound so I can move them apart? | 3 | 0.8087 |  |
| split-off-sound | everyday | I want to move the audio away from the picture | 6 | 0.2511 |  |
| split-off-sound | short | detach audio | 6 | 0.0296 |  |
| tag-media | original | How do I give a file in the bin a tag? | 1 | 0.6558 |  |
| tag-media | everyday | label my clips so I can find them later | no | 0.0842 |  |
| tag-media | short | tag a file | 1 | 0.2595 |  |
| bin-folder | original | How do I make a folder in the Project bin? | 1 | 0.8557 |  |
| bin-folder | everyday | organise my imported files into groups | no | 0.1566 |  |
| bin-folder | short | new folder | 1 | 0.6762 |  |
| best-moments | original | How do I turn a long recording into a short edit of its best moments? | no | 0.9508 |  |
| best-moments | everyday | I have an hour of footage, make me a 1 minute highlight | 6 | 0.4508 |  |
| best-moments | short | auto highlights | 3 | 0.1014 |  |
| submix-bus | original | How do I send several tracks through one shared fader? | 15 | 0.0737 |  |
| submix-bus | everyday | control the volume of all my dialogue tracks with one slider | no | 0.2276 |  |
| submix-bus | short | audio bus | 7 | 0.463 |  |
| look-up-shortcut | original | How do I search the list of keyboard shortcuts? | 3 | 0.8249 |  |
| look-up-shortcut | everyday | what's the key to do a split, I want to look it up | no | 0.0744 |  |
| look-up-shortcut | short | find a shortcut | 3 | 0.3081 |  |
| drag-marker | original | How do I move a marker to another time with the mouse? | 17 | 0.2735 |  |
| drag-marker | everyday | the marker is in the wrong place, I want to drag it | no | 0.1851 |  |
| drag-marker | short | move marker | no | 0.8151 |  |
| resize-on-preview | original | How do I resize a clip directly on the preview? | 11 | 0.9378 |  |
| resize-on-preview | everyday | make the picture bigger by dragging its corner in the viewer | 16 | 0.1553 |  |
| resize-on-preview | short | resize on the preview | 3 | 0.7381 |  |
| edit-together | not covered | How do I invite a teammate to edit the same project live with me? | — | 0.1304 |  |
| premiere-xml | not covered | How do I export my timeline as an XML file for Premiere Pro? | — | 0.5275 |  |
| translate-captions | not covered | How do I translate my captions into French automatically? | — | 0.0236 |  |
