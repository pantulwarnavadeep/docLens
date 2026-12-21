# Wording: fablecut 1.24.0

- date: 2026-12-21T12:58
- rewrite: on
- rewritten: 112 of 114
- recordings: none

Offered: the right control is among the first N the model may pick from. Declined: the best excerpt is below the "not in the docs" bar, so no model is asked; for "not covered" tasks that is right, for the others wrong.

| asked | ways | offered @10 | offered @40 | declined | control unknown | median best |
|---|---|---|---|---|---|---|
| original | 37 | 28 | 33 | 0 | 0 | 0.789 |
| everyday | 37 | 21 | 27 | 1 | 0 | 0.287 |
| short | 37 | 28 | 33 | 0 | 0 | 0.463 |
| not covered | 3 | 0 | 0 | 0 | 0 | 0.13 |

## Each way of asking

| task | asked | question | offered at | best | searched also as |
|---|---|---|---|---|---|
| audio-hold | original | How do I keep hearing the sound of the current frame while playback is paused? | 1 | 0.1196 | Listen to audio of the current frame while playback is paused; audio preview while paused; playback pause audio; frame audio playback |
| audio-hold | everyday | when I stop the video I still want to hear the audio where it's parked | 1 | 0.0299 | Keep audio playing after stopping video playback; audio continues after video stop; audio playback after stopping video; audio pause setting |
| audio-hold | short | hear audio while paused | 1 | 0.4195 | Listen to audio while the timeline is paused; audio preview; play audio while paused; listen to audio without playing timeline |
| limit-playback | original | How do I make playback stay between my IN and OUT marks? | 4 | 0.8435 | Enable loop playback between IN and OUT marks; Loop playback; Playback between markers; Play between IN and OUT |
| limit-playback | everyday | i only want it to play the bit i marked, not the whole thing | 6 | 0.0506 | Play only the marked portion of the video; Play selection; Loop selection; Trim playback |
| limit-playback | short | loop just my selection | 34 | 0.241 | Loop only the selected portion; Loop selection; Repeat selection; Loop selected clip |
| compact-tracks | original | How do I make the timeline tracks smaller, without thumbnails? | 3 | 0.6673 | Adjust timeline track height to hide thumbnails; timeline track height; hide thumbnails; reduce track size |
| compact-tracks | everyday | the rows at the bottom are too tall, can I squash them and hide the little pictures | no | 0.5761 | Adjust timeline row height and hide clip thumbnails; Timeline row height; Hide clip thumbnails; Reduce timeline row size |
| compact-tracks | short | smaller tracks | 3 | 0.215 | Adjust track height to smaller size; Track height; Timeline track size; Reduce track height |
| vertical-canvas | original | How do I change my project's canvas to vertical 9:16? | 4 | 0.704 | Change project canvas to vertical 9:16; Canvas size; Aspect ratio; Project settings |
| vertical-canvas | everyday | I want my video to be portrait for TikTok | no | 0.0561 | Set video to portrait orientation for TikTok; Portrait aspect ratio; TikTok video settings; Vertical video export |
| vertical-canvas | short | make it vertical | no | 0.1226 | Change video orientation to vertical; Change aspect ratio to 9:16; Set video orientation to portrait; Convert to vertical video |
| project-fps | original | How do I set the frame rate of my project? | 1 | 0.9004 | Set the frame rate of the project; Change project frame rate; Adjust frame rate settings; Set project FPS |
| project-fps | everyday | my video should be 60 frames a second, where do I change that | 1 | 0.6489 | Set video frame rate to 60 fps; Frame rate settings; Video export frame rate; Adjust frame rate |
| project-fps | short | change fps | 1 | 0.4522 | Change the frame rate of the video; Change frame rate; Set FPS; Adjust video frame rate |
| extract-range | original | How do I remove the part between IN and OUT and close the gap in one go? | 3 | 0.9591 | Delete the segment between In and Out points and close the gap; Trim and close gap; Delete segment and close gap; Cut and close gap |
| extract-range | everyday | cut out the section I selected and pull everything after it back | 12 | 0.1781 | Cut a selected section and restore the following content; Cut selected section; Undo last action; Restore timeline after cut |
| extract-range | short | delete selection and close gap | 8 | 0.9519 | Delete selection and close gap; Remove selection and close gap; Delete clip and close gap |
| rolling-edit | original | How do I move the cut between two clips without anything else moving? | 1 | 0.9876 | Move the cut point between two clips without affecting other clips; Adjust cut point; Move split point; Edit transition point |
| rolling-edit | everyday | shift the point where one shot changes to the next without changing the total length | 3 | 0.7754 | Adjust the cut point between two clips without changing the total timeline length; trim; cut point; split point |
| rolling-edit | short | move an edit point | 6 | 0.4265 | Move an edit point; Adjust edit point; Move a cut point; Reposition edit marker |
| slide-clip | original | How do I move a clip so that its neighbours trim to make room? | 1 | 0.983 | Move a clip and auto-trim neighboring clips to create space; Clip movement with auto-trim; Auto-trim neighbors when moving clip; Move clip with auto-trimming |
| slide-clip | everyday | drag a shot earlier and have the shots around it get shorter or longer to fit | 10 | 0.7835 | Perform a ripple edit to shift a clip and automatically adjust surrounding clips; ripple edit; auto trim timeline; auto adjust clip lengths |
| slide-clip | short | slide edit | 5 | 0.8118 | Apply a slide transition; Slide transition; Slide effect; Slide animation |
| snap-targets | original | How do I choose which things clips snap to? | 4 | 0.208 | Adjust clip snapping preferences; Clip snapping settings; Snap target selection; Snap to markers |
| snap-targets | everyday | clips keep sticking to markers, I want to pick what they stick to | 5 | 0.5798 | Set clip snapping to specific markers; Clip snapping settings; Marker snapping options; Clip to marker behavior |
| snap-targets | short | snapping settings | 9 | 0.1089 | snapping settings; snapping options; snapping behavior; snap to grid |
| bin-search | original | How do I search my Project bin for files with a certain codec or resolution? | 1 | 0.927 | search Project bin for files by codec or resolution; Filter bin by codec; Search bin by resolution; Find media by codec |
| bin-search | everyday | find all my 4K clips in the media list | no | 0.42 | Locate 4K clips in media list; Search 4K videos; Filter by resolution 4K; Find 4K media |
| bin-search | short | filter media by resolution | no | 0.6568 | filter media by resolution; resolution filter; media resolution filter |
| list-view | original | How do I show the files in the bin as a list with columns? | 2 | 0.8166 | Show bin files as a column list; File list view; Bin view columns; Show files in bin as list |
| list-view | everyday | show my imported files as a table instead of thumbnails | 8 | 0.0494 | display imported files in table view; file list view; table view of media; change thumbnail view to table |
| list-view | short | list view for media | 1 | 0.9334 | switch to list view for media; media list view; list view for media files; view media in list mode |
| untarget-track | original | How do I keep one track out of splits and ripples without locking it? | no | 0.82 | Exclude a track from split and ripple operations without locking it; Exclude track from split; Track split exclusion; Ripple exclusion |
| untarget-track | everyday | I don't want cuts to affect the music track but I still want to edit it | 30 | 0.5037 | Edit audio track independently of cuts; audio track editing; audio track split; audio track trimming |
| untarget-track | short | exclude a track from edits | 32 | 0.2848 | Exclude a track from edits; Track exclusion; Exclude track from timeline; Mute track |
| timecode | original | How do I jump to an exact time by typing it? | 4 | 0.4609 | Jump to a specific time by typing; Seek to time; Jump to time; Go to time |
| timecode | everyday | go straight to 1 minute 20 seconds | 21 | 0.4867 | Jump to a specific time in the timeline; Go to time; Navigate to timestamp; Jump to frame |
| timecode | short | go to a time | 6 | 0.0948 | Go to a specific time; Jump to time; Navigate to timestamp; Seek to time |
| rotate-title | original | How do I rotate this title by an exact angle? | 12 | 0.158 | Rotate a title by an exact angle; Title rotation angle; Adjust title rotation; Set title rotation |
| rotate-title | everyday | tilt my text by exactly 15 degrees | 7 | 0.1513 | tilt text by 15 degrees; rotate text; text rotation; text angle |
| rotate-title | short | rotate text | 11 | 0.3616 | Rotate text; Text rotation; Rotate text layer; Text orientation |
| second-timeline | original | How do I add a second timeline to this project? | no | 0.3926 | Add a second timeline to the project; Create new timeline; Duplicate existing timeline; Add additional timeline |
| second-timeline | everyday | I need another separate edit in the same project | no | 0.2691 | Create a new separate edit in the same project; Add new edit; Create new edit; Duplicate edit |
| second-timeline | short | new sequence | 1 | 0.8548 | Create a new sequence; Add new sequence; Create sequence |
| sound-effects | original | Where can I find sound effects to add? | 2 | 0.7891 | Find sound effects library; Sound Effects Library; Audio Effects Panel; Add Audio Clip |
| sound-effects | everyday | I need a whoosh sound | 4 | 0.1788 |  |
| sound-effects | short | sfx | 5 | 0.761 | Add sound effects to a video; Insert audio effect; Add audio effect; Sound effects panel |
| star-shape | original | How do I put a star shape in my video? | 1 | 0.1984 | Add a star shape overlay; Insert shape; Add shape overlay; Insert star shape |
| star-shape | everyday | draw a star on top of my video | 2 | 0.1564 | Add a star overlay to the video; Insert shape; Add graphic overlay; Overlay a star |
| star-shape | short | add a shape | 4 | 0.7817 | add a shape; Insert shape; Add graphic shape; Add shape overlay |
| lower-thirds | original | Where are the ready-made lower thirds and logo animations? | 1 | 0.8163 | Locate ready-made lower thirds and logo animations; lower thirds library; logo animation presets; animation templates |
| lower-thirds | everyday | those name tags that show up at the bottom of the screen, are there templates | 1 | 0.1999 | Find name tag templates; Name tag templates; Bottom screen name tag templates; Name tag style presets |
| lower-thirds | short | lower third templates | 1 | 0.8764 | lower third templates; lower third presets; lower third styles |
| slow-clip | original | How do I slow down a video clip? | 9 | 0.163 | slow down a video clip; Change clip speed; Adjust playback speed; Speed adjustment |
| slow-clip | everyday | my video plays too fast, I want slow motion | 16 | 0.3719 | Create a slow motion effect; Slow motion; Change playback speed; Speed adjustment |
| slow-clip | short | slow motion | no | 0.3402 | Create a slow motion effect; Speed adjustment; Frame rate conversion; Time remapping |
| half-transparent | original | How do I make a picture half transparent? | 1 | 0.0882 | Set image opacity to 50%; Change image opacity; Set image transparency; Adjust picture opacity |
| half-transparent | everyday | I want to see through my photo a bit | 6 | 0.0306 | Adjust photo transparency; Opacity; Transparency; Layer blending |
| half-transparent | short | fade an image | 4 | 0.1539 | fade an image; image fade effect; fade transition for image; image opacity animation |
| title-words | original | How do I change the words of a title? | 15 | 0.5894 | Edit title text; Edit text layer; Modify title text; Change title content |
| title-words | everyday | fix a typo in my text on screen | no | 0.2427 | edit text overlay; text overlay editing; correct text on screen; fix text typo |
| title-words | short | edit text | 4 | 0.5036 | Edit text; Add text overlay; Text tool; Text editing |
| export-loudness | original | How do I set the loudness of the exported file to -14 LUFS? | 1 | 0.865 | Set export loudness to -14 LUFS; Export loudness settings; Audio normalization; Loudness meter |
| export-loudness | everyday | make my exported video as loud as youtube wants | 2 | 0.9527 | Export video with YouTube loudness target; YouTube loudness target; loudness normalization; export loudness level |
| export-loudness | short | normalize export loudness | 1 | 0.9041 | normalize export loudness; loudness normalization; export loudness settings; normalize audio export |
| copyright-note | original | How do I put a copyright note into the exported file? | 1 | 0.1451 | Add a copyright note to exported video; Add watermark to export; Insert copyright text in export; Export with copyright overlay |
| copyright-note | everyday | add my name as the copyright owner in the video file info | 9 | 0.0922 | Add copyright owner metadata to video file; Add copyright metadata; Edit video file metadata; Set copyright owner |
| copyright-note | short | export metadata | 23 | 0.5467 | Export metadata; Export project metadata; Export media metadata; Export timeline metadata |
| mov-file | original | How do I export a MOV file instead of MP4? | 2 | 0.5805 | Export video as MOV instead of MP4; Export format; Video export settings; Change output format |
| mov-file | everyday | I need a QuickTime file not mp4 | 3 | 0.1657 | Export video as QuickTime; Export format; Save as QuickTime; Output format QuickTime |
| mov-file | short | export as mov | 3 | 0.6754 | Export project as MOV; Export to MOV; Save as MOV; Export video format MOV |
| batch-output | original | How do I add my current export settings as another output of a batch export? | 1 | 0.7515 | Add current export settings as an additional output in a batch export; Batch export settings; Add output to batch export; Duplicate export profile |
| batch-output | everyday | export the same thing in another format at the same time | 29 | 0.2867 | Export the same project in another format simultaneously; Export multiple formats; Export to multiple formats; Export in parallel |
| batch-output | short | add output | 1 | 0.2718 |  |
| save-preset | original | How do I keep my export settings as my own preset? | 1 | 0.8456 | Save export settings as a preset; Export preset; Save export settings; Create export preset |
| save-preset | everyday | I use the same export settings every time, can I save them | 1 | 0.7296 | Save export settings; Export presets; Export settings profile; Export configuration |
| save-preset | short | save export settings | 1 | 0.7426 | Save export settings; Export presets; Export settings profile; Export configuration |
| archived-projects | original | Where do I find a project that I archived? | 1 | 0.9099 | Locate archived projects; Archived projects; Project archive; Find archived project |
| archived-projects | everyday | I hid an old project and now can't find it | 4 | 0.0848 | Find a hidden project; Show hidden projects; Unhide project; Locate hidden project |
| archived-projects | short | archived projects | 1 | 0.8678 | view archived projects; open archived projects; access archived projects; restore archived projects |
| tablet-layout | original | How do I make the editor use the tablet layout? | 1 | 0.6877 | Use tablet layout; tablet layout; switch to tablet view; change interface layout |
| tablet-layout | everyday | I'm on an iPad and the screen is cramped | 2 | 0.0167 | Adjust the app layout for iPad screen size; iPad screen layout; interface scaling; zoom UI |
| tablet-layout | short | tablet mode | 1 | 0.0415 | Enable tablet mode; touch interface mode; tablet UI |
| find-pauses | original | How do I mark every pause in a recording on the timeline? | no | 0.9089 | Mark pauses on the timeline; detect silence and add markers; auto‑pause detection; insert markers at silent sections |
| find-pauses | everyday | put a marker wherever nobody is talking | 9 | 0.2955 | Add markers at silent sections; automatic silence detection markers; insert markers on silent audio; add markers to gaps |
| find-pauses | short | detect silence | 1 | 0.1525 | detect silence; silence detection; audio silence detection; detect silent parts |
| split-off-sound | original | How do I separate a video from its sound so I can move them apart? | 2 | 0.8087 | Detach audio from video; unlink audio and video; separate audio track from video; split audio from video |
| split-off-sound | everyday | I want to move the audio away from the picture | 6 | 0.4336 | Adjust audio timing relative to video; audio offset; shift audio track; delay audio |
| split-off-sound | short | detach audio | 2 | 0.4138 | Detach audio from a video clip; Separate audio track; Extract audio; Unlink audio |
| tag-media | original | How do I give a file in the bin a tag? | 1 | 0.7017 | Tag a file in the bin; add tag to file in bin; assign tag to trash item; metadata tagging for bin files |
| tag-media | everyday | label my clips so I can find them later | no | 0.3491 | Label clips for later retrieval; Add tags to clips; Assign labels to clips; Name clips for searching |
| tag-media | short | tag a file | 1 | 0.26 | Tag a file; file tagging; add tags to media; metadata tags |
| bin-folder | original | How do I make a folder in the Project bin? | 2 | 0.8557 | Create a folder in the Project bin; add folder to project bin; create new folder in project bin; organize project bin with folders |
| bin-folder | everyday | organise my imported files into groups | no | 0.1723 | Organise imported files into groups; group imported files; create file collections; organise media library |
| bin-folder | short | new folder | 1 | 0.6762 | Create a new folder; create folder; add new folder; make folder |
| best-moments | original | How do I turn a long recording into a short edit of its best moments? | no | 0.9508 | Create a short edit of the best moments from a longer recording; trim video; cut clips; create highlights |
| best-moments | everyday | I have an hour of footage, make me a 1 minute highlight | 4 | 0.4146 | Create a 1‑minute highlight from longer footage; trim to highlight; make short summary clip; create a highlight reel |
| best-moments | short | auto highlights | 3 | 0.2746 | Create automatic highlights; auto highlight generation; automatic highlight detection; auto highlight feature |
| submix-bus | original | How do I send several tracks through one shared fader? | 13 | 0.0737 | Send several tracks through one shared fader; Group tracks to a shared fader; Route tracks to a bus; Use a shared fader for multiple tracks |
| submix-bus | everyday | control the volume of all my dialogue tracks with one slider | no | 0.2276 | Adjust volume of all dialogue tracks with a single slider; global dialogue volume control; master dialogue level slider; adjust all dialogue track volume |
| submix-bus | short | audio bus | 11 | 0.4628 | Configure audio bus settings; audio bus settings; audio routing; audio output bus |
| look-up-shortcut | original | How do I search the list of keyboard shortcuts? | 5 | 0.9461 | Search keyboard shortcuts; Find keyboard shortcuts; Lookup shortcut list; Search shortcut reference |
| look-up-shortcut | everyday | what's the key to do a split, I want to look it up | no | 0.8588 | Split a clip; Split clip; Cut at playhead; Divide video |
| look-up-shortcut | short | find a shortcut | 3 | 0.7699 | Find a keyboard shortcut; keyboard shortcuts; shortcut keys; hotkeys |
| drag-marker | original | How do I move a marker to another time with the mouse? | 13 | 0.2752 | Move a marker to another time with the mouse; drag timeline marker; adjust marker position; move marker on timeline |
| drag-marker | everyday | the marker is in the wrong place, I want to drag it | no | 0.8472 | move timeline marker; drag marker; adjust marker position |
| drag-marker | short | move marker | no | 0.8527 | Move a marker on the timeline; move timeline marker; adjust marker position; drag marker |
| resize-on-preview | original | How do I resize a clip directly on the preview? | 12 | 0.9378 | Resize a clip directly on the preview; Resize clip in preview; Scale clip using preview handles; Adjust clip size on preview |
| resize-on-preview | everyday | make the picture bigger by dragging its corner in the viewer | 26 | 0.3916 | Resize picture by dragging its corner in the viewer; Resize clip; Scale picture; Adjust image size |
| resize-on-preview | short | resize on the preview | 2 | 0.7381 | Resize preview; preview size; change preview dimensions; adjust preview scaling |
| edit-together | not covered | How do I invite a teammate to edit the same project live with me? | — | 0.1304 | Invite a teammate to edit the same project live; Live collaboration; Invite teammate to project; Share project for real-time editing |
| premiere-xml | not covered | How do I export my timeline as an XML file for Premiere Pro? | — | 0.5275 | Export timeline as XML file; Export project as XML; XML export for Premiere Pro; Save timeline to XML |
| translate-captions | not covered | How do I translate my captions into French automatically? | — | 0.0298 | Translate captions to French automatically; automatic caption translation; translate subtitles; language translation for captions |
