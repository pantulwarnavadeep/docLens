# FableCut Guide mode (D5): results and limitations

**The model-planned runs are partial.** Groq's free plan allows 200,000 tokens a day per
model, refilled gradually (about 8,300 an hour; a guide task used about 7,500, second tries included).
120B planned 11 of 49 tasks and 20B planned 28 before it ran out. Neither model has been
tested on hidden, menu, scroll, canvas, unavailable or unsupported tasks. The planned tasks
are the first in the file, mostly the easiest kind, so these rates are not an estimate for
all 49.

Oracle, 120B and 20B are three separate results and must not be averaged.

## Extension only (oracle plans), 49 of 49 tasks

49/49 tasks; cursor positioning 100%; no cursor drawn for any unavailable control (100%).
The plan is the expected answer, so this says nothing about a model. The canvas (3) and
unsupported (6) tasks pass by construction. Report: `fablecut-20261219-1209-guide-oracle.md`.

## Model plans

| | 120B (11 tasks, all "single") | 20B (28 tasks), as first run | 20B, same plans, fixed extension |
|---|---|---|---|
| Complete task success | 81.8% (9/11) | 71.4% (20/28) | 78.6% (22/28) |
| Control identification | 81.8% | 81.6% | 81.6% |
| Step correctness | 100% | 89.6% | 89.6% |
| Cursor positioning | 100% | 87.5% | 100% |
| Unavailable control: no cursor | n/a | 87.5% | 100% |
| Unsupported requests rejected | not tested | not tested | not tested |
| single / multi / dialog | 9/11 / - / - | 16/20 / 2/3 / 2/5 | 17/20 / 2/3 / 3/5 |

On the 11 tasks both models planned, each passes the same 9. 120B's results are identical
before and after the extension fix.

| Latency and usage | 120B | 20B |
|---|---|---|
| Retrieval per task, median | 1.7 s | 1.7 s |
| Model inference per task, median / p90 / max | 1.7 / 3.7 / 3.8 s | 1.8 / 2.8 / 10.8 s |
| Rate-limit waiting, total | 353 s | 2,097 s |
| Requests | 15 | 41 |
| Tasks needing a second try | 4 | 13 |
| Tokens, prompt / completion | 73,335 / 8,790 | 196,992 / 17,614 |

Waiting is not in the retrieval or inference rows. The models were planned in turn, task by
task, so each waited partly during the other's turn: total waiting here is lower than a
single-model run would see.

## Failures

| Task | Model | Cause | State |
|---|---|---|---|
| add-video-track | both | Our check: the step says "Click the **+V** button", but "+V" was not recognised as naming the control, so its target was dropped | Fixed and unit-tested; not yet rerun with a model |
| export-video, export-range | 20B | Extension: with the intended Export button hidden, the cursor went to another button named "Export" | Fixed; both pass on replay |
| export-file-name | 20B | Extension bug above, and the model chose the delivery panel's "File name" field instead of the dialog's "Save as" | Extension part fixed; model error remains |
| solo-track | both | Step text is usable, but the model gave no target. 20B also said the **S** key solos a track; S splits clips | Open, model |
| shortcuts-help | 20B | Wrote the internal id "btnHelp" as a label, then chose the help panel instead of the **?** button | Open, model |
| add-track-and-lock | 20B | No target for the "+V" step | Open, model |
| import-url-flow | 20B | Targets only the first of three steps | Open, model |

Bugs found on the way and fixed: 11 of 49 questions were never sent because the size
estimate was too high (DECISIONS #97), and plans were lost if a run was interrupted (#98).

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

Plan the remaining tasks as quota refills, one model at a time, with
`doclens guide-eval fablecut --model <name> --resume <plans file>`, and plan
add-video-track again with the fixed check.
