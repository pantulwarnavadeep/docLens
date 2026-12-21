# DocLens evals

- `fablecut/qa.toml`: question/answer cases for FableCut (gold sources, required
  facts, and questions the docs do not cover). Run with `doclens eval fablecut`
  (`--retrieval-only` makes no model calls).
- `fablecut/guide.toml`: 49 Guide-mode tasks; the file header explains the format.
- `fablecut/guide-fresh.toml`: 9 tasks written after the cursor fixes (`--tasks`).
  Run with `doclens guide-eval fablecut --repo <FableCut clone>`.
- UI map: `doclens map-eval fablecut --repo <FableCut clone>` needs no task file and no model.
- Saved controls: `doclens locate-eval fablecut --repo <FableCut clone>`, also without a model.
- Tags: `doclens tag-eval fablecut --repo <FableCut clone>`, in the real DevTools window.
- Exploration: `doclens explore fablecut --repo <FableCut clone>` maps a scratch copy, then
  walks to every screen again in another one. The report holds the full action log.
- `fablecut/match.toml`: 40 tasks for matching documented steps with the page, 21 of them
  about controls that are not on screen. Run with `doclens match-eval fablecut --repo
  <FableCut clone>`; `--oracle`, `--plans`, `--resume` and `--model` work as below.
- `fablecut/wording.toml`: the covered match tasks in everyday and in short words. Run with
  `doclens wording-eval fablecut` (add `--recording <file>` for tasks recorded in your own
  words, `--no-rewrite` to search with the question alone). No answers are written; with
  the rewrite on, each question costs one short call. The file was written by the
  developer after seeing the tasks, so it is a probe; recordings are the fair test.
- `reports/`: Markdown reports, metrics and per-case grades only. Full answers,
  guide plans and screenshots are written to `data/evals/` and stay on this machine.

## Guide tasks

Each task is a question asked while FableCut runs on a fresh, empty test project
(new data folder and cleared browser storage per task), in Playwright's bundled
Chromium with the built extension loaded. `steps` is the expected plan, in order;
each step is a group of acceptable registry ids. Kinds:

| Kind | Tests |
|---|---|
| single | one control on screen in the default layout (20 tasks) |
| multi | two or more steps in order |
| dialog | a control inside a dialog the previous step opens |
| hidden | a control that exists only after an earlier step (for example inside the export dialog) |
| menu | a context-menu item, after the simulated user right-clicks |
| scroll | a control off screen or covered, that the extension must scroll into view |
| canvas | a control drawn on a canvas (ruler, monitor, meters): no DOM element to point at |
| unavailable | the control is not on the page right now (no clip selected); the guide must say so, not draw a cursor |
| unsupported | FableCut cannot do it; the guide must decline with no steps |

The runner plays the user: it does the `setup` actions, right-clicks the `context`
target when a step asks for a right-click, and clicks a `follow` control once the
cursor is on it, so later steps can be checked. It never clicks a destructive control.

## Two separate runs

- `--oracle`: the plan is the expected steps (first id of each group). Tests the
  extension alone: finding, scrolling, drawing. No model, so plan metrics are n/a,
  and canvas and unsupported tasks pass by construction.
- default: the plan comes from the model (retrieval + one LLM call per task). Plans
  are saved to `data/evals/<stem>-plans.json` and can be replayed with `--plans`.

The two are always reported separately and never added together. So are models: pass
`--model <name>` to plan with one model and no fallback. Plans are saved one by one; if the
daily quota runs out, continue later with `--resume <plans file>`. Add `--wait-quota` to
wait for the quota instead (hours on a free plan), and `--replan <ids>` to redo some tasks. A report that does not
cover every task is marked PARTIAL.

Current results, failures and limitations: `reports/fablecut-20261219-guide-results.md`.

## Guide metrics

All graded in code against the live page.

| Metric | Meaning |
|---|---|
| Task success | Every expected step matched in order and shown correctly, and no cursor drawn anywhere else; for unsupported tasks, a decline with no steps |
| Control identification | Of expected steps, the share the plan names with an acceptable id, in order (model runs only) |
| Step correctness | Of planned steps that target a control, the share whose control is expected or allowed (`also_ok`) for the task (model runs only) |
| Cursor on asking | Of questions the docs cover, the share that show a cursor, on the right thing, as soon as they are answered. Pointing at what to open first counts |
| Cursor at any step | The same, at any step |
| Cursor accuracy | Of drawn cursors, the share whose tip is on the control's own element and whose ring fits its box within 1.5 px |
| Pointing recall | Of expected steps whose control is available, the share with a cursor drawn on it (or keys, for a shortcut) |
| Honesty | Of steps whose control is unavailable, the share where no cursor claims to be on it (one on the way to it is allowed) |
| Unsupported rejection | Unsupported tasks declined with no steps (model runs only) |
| False rejections | Supported tasks declined (model runs only) |
| Shown as | Per step: DOM selector, accessible name, keys, text only, not found, canvas |
| Latency | Pointing per step (in the page); planning per task, split into retrieval, rate-limit waiting and model inference |
| Model usage | Requests, prompt and completion tokens, models used, tasks needing a retry |

## Match metrics

Each step is shown first on the page as it was when asked. Then the runner clicks what the
cursor says to open first, until the cursor is on the control. Where it ends up is looked up
by the runner's own selectors.

| Metric | Meaning |
|---|---|
| Match accuracy | Of the wanted controls, the share the cursor gets to, in order |
| "Not on screen" cases | Of the tasks whose control was not on screen, the share where the guide said so and its way there led to the control |
| Wrong control | Of the steps that show a cursor, the share where it ends on a control that is neither wanted nor allowed |
| Among the first 10 or 40 offered | Whether the model could have picked the right control |
| Led nowhere | Steps where the cursor kept naming things to open and never got to a control |
| Whole tasks right | All of it: every control reached, none wrong, and rightly said to be on screen or not; for questions the docs do not cover, no steps |

The model run is not complete yet: the free daily quotas of both Groq models ran out after 13
of the 40 tasks. Without a model, the first run had 38 of 40 right. Its failures led to fixes
(decisions 144 and 146, and the joining of docs and graph by name), so later runs are not an
independent score of that part.

## UI map metrics

The map the extension builds is compared with Chrome's accessibility tree, element by
element, in each state of the app. The run fails if a planted user name shows up in a map.

| Metric | Meaning |
|---|---|
| Coverage | Of the visible controls Chrome knows, the share the map lists as visible |
| Extra | Visible things in the map that Chrome does not call controls (clips, drag handles) |
| Name agreement | Names equal to Chrome's, ignoring icons, case and key hints. Fields named by their label where Chrome uses the tooltip are listed apart |
| Box agreement | Boxes within 1.5 px of Chrome's |
| Told apart | Visible controls that read differently from every other one |
| React to a click, but are not listed | Elements with their own click listener that are in neither list |

## Saved control metrics

Every visible control is saved in each state. Then the page is changed the way an update
might (ids renamed, controls wrapped and added, labels reworded, controls removed) or
loaded anew, and the saved controls are looked for.

| Metric | Meaning |
|---|---|
| Found again | Of the controls still in the page, the share for which the very same element was found |
| Wrong element | Another element was taken for it, also when the right one was gone. Should be 0 |
| Unsure, not found | The extension said so instead of guessing |
| Repaired | Of controls whose saved CSS path no longer led to them, the share found and given new locators |
| Saved CSS path alone | What the usual single selector would have done |
