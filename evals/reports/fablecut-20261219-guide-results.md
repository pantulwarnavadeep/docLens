# FableCut Guide mode (D5): results and limitations

**20B is complete (49 of 49 tasks). 120B is partial (11 of 49)** and resumes as Groq's free
quota refills. 120B's 11 tasks are the first in the file, all of the easiest kind, so its
rates are not an estimate for all 49 and cannot be set against 20B's full result.

Oracle, 120B and 20B are three separate results and must not be averaged.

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

Report: `fablecut-20261219-1236-guide-groq-gpt-oss-20b.md`. Earlier partial runs (28 tasks):
71.4% as first run, 78.6% with the extension fixed (`-1202-` and `-1206-`).

## 120B plans, 11 of 49 tasks (partial, all "single")

Task success 81.8% (9/11), control identification 81.8%, step correctness 100%, cursor
positioning 100%. No unavailable control or unsupported request has been tested. Results are
identical before and after the extension fix. Report: `-1206-guide-groq-gpt-oss-120b.md`.

## Latency and usage

| | 20B (49 tasks) | 120B (11 tasks) |
|---|---|---|
| Retrieval per task, median | 1.7 s | 1.7 s |
| Model inference per task, median / p90 / max | 2.1 / 5.8 / 10.8 s | 1.7 / 3.7 / 3.8 s |
| Rate-limit waiting, total | 48,700 s (13.5 h) | 353 s |
| Requests in the saved plans | 93 | 15 |
| Tasks needing a second try | 18 | 4 |
| Tokens, prompt / completion | 306,839 / 29,243 | 73,335 / 8,790 |

Waiting is not in the retrieval or inference rows. 20B's total leaves out about 2.5 hours
between attempts at gain-no-clip, when the limit of 100 requests a day was reached, and the
discarded first attempt at zoom-fit-narrow.

## Failures

| Task | Model | Cause | State |
|---|---|---|---|
| solo-track | both | No target given. 20B also said the **S** key solos a track; S splits clips | Open, model |
| add-track-and-lock | 20B | No target for the "+V" step. Planned before the "+V" fix, so this may be our check | Open, not rerun |
| export-file-name | 20B | Chose the delivery panel's "File name" field instead of the dialog's "Save as" | Open, model |
| import-url-flow | 20B | Targets only the first of three steps | Open, model |
| title-font-scroll | 20B | Pointed at "Google font" three times, never at the font list | Open, model |
| zoom-fit-narrow | 20B | Invalid JSON on the first attempt | Open, model |
| ruler-click | 20B | Declined; the docs do not cover it | Our question is wrong |
| add-video-track | 120B | Our check dropped the "+V" target. Fixed; 20B now passes | To be planned again |

Passed, but with faults the score does not show:

- **Wrong menu name:** lock-clip-no-clip says "Clip lock"; the menu says "Lock clip". Our
  wording check had rejected "Lock clip" in lock-clip-menu because no excerpt contains it, and
  "Disable clip" likewise, although both are the controls' real labels. This costs second
  tries and may be what pushed the model to the wrong name. Left as is until 120B is done, so
  both models are judged by the same check.
- **Internal id shown to the user:** gain-no-clip's instruction contains "insp:audio-time:gain".

Also fixed earlier: the cursor went to another button named "Export" when the intended one was
hidden; 11 of 49 questions were never sent because of a high size estimate (#97); plans were
lost if a run was interrupted (#98).

## Limitations

- **No canvas pointing.** The timeline ruler, monitor and meters have no elements to point
  at; the guide can only describe them. There is no vision model.
- **Text-only steps can hide a miss.** A step without a target draws nothing and does not
  fail a task unless an expected control goes unnamed, and wrong step text is not graded
  (the **S** error in solo-track was found by reading).
- **Tasks and fixes share one set.** The bugs were found and fixed on these tasks, which
  were written by the developer. One app, one version (1.24.0).
- **Candidate limit.** The model sees 40 of 312 controls, chosen by shared words.
- **126 of 312 controls have no selector** and rely on a name match, or show as keys or text.
- **Simulated user.** Clicks and right-clicks come from the runner on an empty project, in
  headless Playwright Chromium. Chrome and Edge themselves have not been tested.
- **Narrow windows** switch FableCut to a compact layout; only one size of it is covered.
- **Free-tier speed.** Prompts of 4,000-6,000 tokens under an 8,000-a-minute limit mean
  about one question a minute, and roughly 27 a day per model.

## To finish

Plan the other 38 tasks with 120B, and add-video-track again, with
`doclens guide-eval fablecut --model groq-gpt-oss-120b --resume <plans file> --wait-quota`.
