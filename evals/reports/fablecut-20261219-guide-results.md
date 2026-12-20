# FableCut Guide mode (D5): results and limitations

**Both models are complete: 49 of 49 tasks each.** Full-task success, all tasks:
**120B 89.8% (44/49), 20B 85.7% (42/49)**. Each model ran once, and two tasks apart is too
close to call one better: 120B alone passed four tasks and 20B alone passed two.

Three of the failures are shared and are not the models' fault: two where our candidate list
left out the control, and one question the docs do not answer (see Failures).

**These scores overstate how the guide felt to use.** "Cursor positioning 100%" counts only
cursors that were drawn, and keys or text alone could pass a task. See the next section.

Oracle, 120B and 20B are three separate results and must not be averaged.

## Cursor fixes, 2026-12-20

The user tried the guide and mostly saw no cursor. Counted on the 43 questions the docs are
meant to cover:

| Cursor shown as soon as the question is answered | 120B | 20B |
|---|---|---|
| Before | 42% (18/43) | 44% (19/43) |
| After, same saved answers | **88.4%** (38/43) | **81.4%** (35/43) |

Cursors were on the right thing in every case. "After" replays the answers of the runs below
with their steps resolved again by the new code, so it measures the fixes to pointing
(DECISIONS #105-#107), not new answers. Reports: `fablecut-20261220-1906-guide-*`.

**New questions, new answers (20B, real Edge 159):** 9 tasks written after the fixes,
`guide-fresh.toml`. 8/9 passed, and 7 of the 8 covered questions showed a cursor at once. The
eighth (find-music) had no route to a tab inside the Audio group; with that route added, 8 of
8. One of 9 needed a second try, against 18 of 49 before. queue-export fails because its first step
does not name which "Export" to click, though the cursor does show the way. Report:
`fablecut-20261220-1900-guide-groq-gpt-oss-20b.md` (before the route was added).

**Old failures asked again:** solo-track now gets its button (20B), go-to-start the Home button
(20B), and export-video all its buttons at the first try with no ids shown (120B). These were
read from the plans, not graded. import-url-flow could not be asked again (daily quota);
its three controls are now offered to the model.

**Side panel in real browsers:** Chrome 159 and Edge 159, headless, throwaway profiles, the
real panel page with canned answers. 11 of 11 checks passed in both, including: the cursor
moves by itself from **Export** to a control in the dialog once it is opened, goes back when
it is closed, and finds a control again after FableCut redraws it.

Still without a cursor: controls drawn on a canvas, menu or Inspector controls when the project
has no clip (the guide says to add one), and steps that name no known control. 9 fresh tasks
are too few for a rate; a proper held-out run is still to do.

## Extension only (oracle plans), 49 of 49 tasks

49/49 tasks; cursor positioning 100%; no cursor drawn for any unavailable control (100%).
The plan is the expected answer, so this says nothing about a model. The canvas (3) and
unsupported (6) tasks pass by construction. Report: `fablecut-20261219-1209-guide-oracle.md`.

## 20B plans, 49 of 49 tasks

| Complete task success | Score |
|---|---|
| As generated | 87.8% (43/49) |
| **Counting zoom-fit-narrow as a failure** (see below) | **85.7% (42/49)** |
| Also accepting the refusal of ruler-click (our question was wrong) | 87.8% (43/49) |

The middle row is the result to use. The other metrics are as generated:

| Metric | Value |
|---|---|
| Control identification | 88.0% |
| Step correctness | 92.6% |
| Cursor positioning | 100% |
| Unavailable control: no cursor | 100% |
| Unsupported requests rejected | 100% (6/6) |
| Supported questions wrongly rejected | 1 (ruler-click) |

| single | multi | dialog | hidden | menu | scroll | canvas | unavailable | unsupported |
|---|---|---|---|---|---|---|---|---|
| 19/20 | 2/3 | 3/5 | 2/2 | 4/4 | 2/3 (1/3 with zoom-fit-narrow failed) | 2/3 | 3/3 | 6/6 |

- **zoom-fit-narrow:** the model's first reply was invalid JSON, after two quota waits. A bug
  took that for an outage and asked again; the second attempt passed. Fixed (DECISIONS #104).
- **ruler-click:** FableCut's docs never say that clicking the ruler moves the playhead, so
  declining was correct. The task is unchanged, so both models face the same set.
- **Unsupported requests:** four of the six were declined by the retrieval score threshold
  before any model was asked. The model itself declined two (no-voiceover, no-multicam).
- **Mixed code versions:** 26 plans were made before the "+V" fix (#101) and 23 after it,
  including add-video-track and shortcuts-help, which were planned again because of it.
  For 120B it is 10 before and 39 after.

Report: `fablecut-20261219-1236-guide-groq-gpt-oss-20b.md`. Earlier partial runs (28 tasks):
71.4% as first run, 78.6% with the extension fixed (`-1202-` and `-1206-`).

## 120B plans, 49 of 49 tasks

| Complete task success | Score |
|---|---|
| **As generated** | **89.8% (44/49)** |
| Also accepting the refusal of ruler-click (our question was wrong) | 91.8% (45/49) |

| Metric | Value |
|---|---|
| Control identification | 90.0% |
| Step correctness | 96.8% |
| Cursor positioning | 100% |
| Unavailable control: no cursor | 100% |
| Unsupported requests rejected | 100% (6/6; four by the score threshold, two by the model) |
| Supported questions wrongly rejected | 1 (ruler-click) |

| single | multi | dialog | hidden | menu | scroll | canvas | unavailable | unsupported |
|---|---|---|---|---|---|---|---|---|
| 19/20 | 3/3 | 3/5 | 2/2 | 4/4 | 3/3 | 2/3 | 2/3 | 6/6 |

No model failure was retried as an outage in this run. It was interrupted once, when the
editor session closed, and resumed from 46 saved plans. Report:
`fablecut-20261220-1601-guide-groq-gpt-oss-120b.md`. Earlier partial run (11 tasks): 81.8%.

## Latency and usage

| | 20B | 120B |
|---|---|---|
| Retrieval per task, median | 1.7 s | 1.7 s |
| Model inference per task, median / p90 / max | 2.1 / 5.8 / 10.8 s | 2.0 / 4.6 / 8.5 s |
| Rate-limit waiting, total | 48,700 s (13.5 h) | 40,153 s (11.2 h) |
| Requests in the saved plans | 93 | 89 |
| Tasks needing a second try | 18 | 18 |
| Tokens, prompt / completion | 306,839 / 29,243 | 306,952 / 37,757 |

Waiting is not in the retrieval or inference rows. 20B's total leaves out about 2.5 hours
between attempts at gain-no-clip, when the limit of 100 requests a day was reached, and the
discarded first attempt at zoom-fit-narrow. 120B's leaves out the wait cut off by the
interruption.

## Failures

| Task | Model | Cause | Whose |
|---|---|---|---|
| solo-track | both | The solo button was not among the 40 controls offered, so no model could choose it. 20B's text was also wrong: it said the **S** key solos a track; S splits clips | Ours: candidate list |
| import-url-flow | both | The link field and the Import button were not offered; only **+ URL** was | Ours: candidate list |
| ruler-click | both | Declined; the docs do not cover it | Ours: the question |
| new-project | 120B | Described the docs' online "home page" route and never gave the Projects button (offered) | Model |
| font-no-clip | 120B | Pointed at "Google font" twice, never at the font list (offered) | Model |
| title-font-scroll | 20B | The same miss on the same question | Model |
| add-track-and-lock | 20B | Chose no target for the "+V" step (offered) | Model |
| export-file-name | 20B | Chose the delivery panel's "File name" field instead of the dialog's "Save as" (both offered) | Model |
| zoom-fit-narrow | 20B | Invalid JSON on the first attempt | Model |

"Offered" was checked by rebuilding the candidate list for these questions after the runs.
title-font-scroll and font-no-clip ask the same question; each model passed one and failed the
other, so that difference looks like chance.

Passed, but with faults the score does not show:

- **Real control names rejected.** Our wording check rejects bold names that no excerpt
  contains, even when they are the control's own label: "Lock clip", "Disable clip",
  "+ Title", "⬇ Export", "✂ Split". This caused many of the second tries in both runs, and may
  have pushed 20B to write "Clip lock" for "Lock clip".
- **Internal ids shown to the user,** for example "(btnExport)" or "(insp:audio-time:gain)",
  in the steps of 4 tasks with 20B and 2 with 120B.

Also fixed earlier: the cursor went to another button named "Export" when the intended one was
hidden; 11 of 49 questions were never sent because of a high size estimate (#97); plans were
lost if a run was interrupted (#98).

## Limitations

- **No canvas pointing.** The timeline ruler, monitor and meters have no elements to point
  at; the guide can only describe them. There is no vision model.
- **Text-only steps can hide a miss.** A step without a target draws nothing and does not
  fail a task unless an expected control goes unnamed, and wrong step text is not graded
  (the **S** error in solo-track was found by reading).
- **One run per model.** Differences of a task or two are within chance.
- **Tasks and fixes share one set.** The bugs were found and fixed on these tasks, which
  were written by the developer. One app, one version (1.24.0).
- **Candidate limit.** The model sees 40 of 312 controls, chosen by shared words. Two tasks
  failed in both runs because a needed control was not among them; both are offered now.
- **126 of 312 controls have no selector** and rely on a name match, or show as keys or text.
- **Simulated user.** Clicks and right-clicks come from the runner on an empty project, in
  headless Playwright Chromium. Chrome and Edge have since passed a shorter check (above).
- **Narrow windows** switch FableCut to a compact layout; only one size of it is covered.
- **Free-tier speed.** Prompts of 4,000-6,000 tokens under an 8,000-a-minute limit mean
  about one question a minute, and roughly 27 a day per model.

## Before Auto mode (not started)

1. Replace the ruler-click question.
2. A larger held-out run with both models on the new code.
