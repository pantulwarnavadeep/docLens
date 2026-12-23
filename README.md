# DocLens Guide

DocLens learns a software product's official documentation, answers questions
while you use that product, and points a guide cursor at the right control.

**Status:** Guide mode works on FableCut: it answers from the docs with cited
sources and points the cursor at each step. Checked recipes guide common tasks
without a model (phases R1 to R3); the control index (R4) is next. Auto mode, which
would click for you, is not built.

## Set up

You need Docker and [uv](https://docs.astral.sh/uv/).

```sh
docker compose up -d --wait    # Qdrant on http://127.0.0.1:6333
cd backend
uv sync
uv run pytest
```

To use another port, copy `.env.example` to `.env` and change it there.

## Daily use

Once the set-up below is done (the registry built, `doclens explore` run, the extension
loaded and its token pasted in Settings; see [Guide mode](#guide-mode)), start four things,
each in its own terminal, and leave them running:

1. Docker Desktop, then Qdrant, from the repository root: `docker compose up -d --wait`.
2. FableCut: `npx -y fablecut` (http://localhost:7777).
3. The local API, in `backend/`: `uv run --extra ml doclens serve` (127.0.0.1:8765). The
   first question after it starts takes about a minute while the local models load.
4. FableCut in Chrome or Edge. Press **Alt+Shift+H**, type a question and press Enter.

A question that fits a checked recipe is guided with no model call. Any other question is
answered by the free models whose keys are in `.env`; their daily quotas reset at 00:00 UTC.

After changing the extension's code, run `npm run build` in `extension/` and press the reload
icon on DocLens in `chrome://extensions`. To stop, press Ctrl+C in the server and FableCut
terminals, and run `docker compose down` to stop Qdrant.

| What you see | Why |
|---|---|
| Connection refused, or a Qdrant error | Docker Desktop or Qdrant is not running (step 1) |
| The panel cannot reach the server | `doclens serve` is not running, or the token in Settings is wrong; `uv run doclens serve --show-token` prints it |
| Alt+Shift+H does nothing | Click the FableCut page first, or check the key in `chrome://extensions/shortcuts` |
| "daily limit reached" | A free model's quota is used up until it resets |

## Learn an app's docs

Run these in `backend/`:

```sh
uv run playwright install chromium    # once, for pages that need JavaScript
uv run doclens crawl claude-code      # about 4 minutes, one request per second
uv run doclens chunks claude-code     # chunk the stored pages and report sizes
```

Then index them and search. The `ml` extra adds PyTorch and the local models
(several GB). It uses an NVIDIA GPU when one is available, otherwise the CPU.
Run these commands from `backend/` (from the repository root, first run `cd backend`):

```sh
uv sync --extra ml
uv run doclens index claude-code      # embeds every chunk into Qdrant
uv run doclens ask --app claude-code "how do I open settings?"
```

FableCut is read from a local clone of its repository (README, CLAUDE.md, the Studio
guide, the changelog and the shortcuts dialog). Point `FABLECUT_REPO` in `.env` at the
folder holding its `package.json`, or pass `--repo`:

```sh
uv run doclens ingest fablecut        # store one page per docs section
uv run doclens chunks fablecut        # sizes, audience and UI-area counts
uv run doclens index fablecut
uv run doclens ask "how do I export a video?"
uv run doclens ask "how do I lock a track?" --area timeline --audience user
```

`ask` ranks docs written for users above the agent manual (`--agent-weight` changes
the 0.85 weight) and can filter by `--area`, `--audience` and `--version`.

The expected-UI registry lists the controls FableCut should have, parsed from the
same clone, and reports how much of the user documentation it can point at.
`--verify` starts FableCut on port 7787 with its own data folder (`data/fablecut-test`)
and checks each control in the running page without clicking anything:

```sh
uv run playwright install chromium    # once
uv run doclens registry fablecut --verify
```

It writes `data/registry/fablecut-<version>.json` and a Markdown report beside it.

## Answers

`answer` turns the top 6 excerpts into a short answer with numbered citations.
Put `GROQ_API_KEY` (and optionally `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`,
`OLLAMA_MODEL`) in `.env`; see `.env.example`.

```sh
uv run doclens answer "how do I export a video?"
uv run doclens answer "how do I lock a track?" --mode local   # Ollama only
uv run doclens eval fablecut --retrieval-only                  # recall@6, no model calls
uv run doclens eval fablecut                                   # answers too
```

Models are tried in the order set in `backend/src/doclens/providers/models.toml`
(Groq first). Paid models are never used unless `allow_paid = true` is set there.
Only the question, doc excerpts and, in Guide mode, the app's own list of controls are sent to
a cloud model.

## Guide mode

Guide mode answers in a side panel next to FableCut and moves a fake cursor to
each control the answer uses. When a control is hidden, the cursor shows what to
open first and moves on once you have. It only points; it never clicks, types or
changes the project. FableCut itself is not modified: the cursor is an overlay the
extension draws over the page.

1. Build the registry once: `uv run doclens registry fablecut` (in `backend/`).
2. Start the local API: `uv run --extra ml doclens serve`. It listens on
   127.0.0.1:8765 only and needs a token; print it with
   `uv run doclens serve --show-token`.
3. Build the extension (Chrome or Edge): in `extension/`, run `npm ci` and
   `npm run build`, then load `extension/.output/chrome-mv3` as an unpacked
   extension (`chrome://extensions`, Developer mode, Load unpacked).
4. Open FableCut (`http://localhost:7777`), click the DocLens icon, paste the
   token in Settings, and ask.

Run `doclens explore` once as well (see below). Without it, Guide mode knows only the
controls the docs list, and can show the way to fewer of them.

### Ask from the page (Alt+Shift+H)

In FableCut, press **Alt+Shift+H**. A bar opens at the top of the page; type how you would
ask and press Enter. The bar closes, the cursor moves to the first control, and a card
under it says what to do there, with the control's name highlighted, **Step 1 of 3**,
**Back** and **Next** (**Done** on the last step). **Details** opens the side panel with the
whole answer and its sources; **✕** ends the guide. If the answer has nothing to point at,
the bar shows it instead. Esc, or Alt+Shift+H again, closes the bar and gives
FableCut the keyboard back.

To move the bar, drag it by the dots on its left, its logo or any empty part of it. It
stays where you leave it, also after a reload, and never goes off the window. With the dots
focused (Tab), the arrow keys move it (Shift for bigger steps). Double-click the dots, or
press Home on them, to put it back at the top.

What you type in the bar and click in the card never reaches FableCut, so its shortcuts
do not fire. The bar, the card and the side panel show the same conversation.

To use another key, open `chrome://extensions/shortcuts` (Edge:
`edge://extensions/shortcuts`). Chrome allows shortcuts with Ctrl or Alt, not both, and
none with the Windows key. On pages that are not on localhost the key opens the side panel.

The cursor and card are drawn only in your own browser; nobody else working on the project
sees them. If you share or record this tab's screen, they are in the picture.

When you ask, the extension tells the local server which controls can be used right now.
Cloud AI models do not see that list, nor your tags, unless you turn on **Let cloud AI
models see which controls are on the page, and my tags** in Settings. It is off by default.
On or off, the names of your files, clips and projects are left out.

From the terminal, `uv run --extra ml doclens guide "how do I lock a track?"`
prints the same steps and the controls they point at.

The scripted guide tasks run in a real browser with the extension loaded:

```sh
uv run doclens guide-eval fablecut --oracle   # the extension alone: expected controls, no model
uv run --extra ml doclens guide-eval fablecut # model plans, then the live run
```

This asks 40 questions, some about controls that are not on screen, and follows the cursor
to see whether it gets to the right control:

```sh
uv run doclens match-eval fablecut --oracle --repo <FableCut clone>   # expected controls, no model
uv run --extra ml doclens match-eval fablecut --model groq-gpt-oss-120b --repo <FableCut clone>
```

Crawling, ingesting and indexing again only process pages whose content changed. Crawled docs stay in
`data/` for your own use. Do not redistribute them.

The UI map (the list of what is on the page right now, which Guide mode matches its steps
with) is checked against Chrome's own accessibility tree, in 26 states of a FableCut
copy with made-up media:

```sh
uv run doclens map-eval fablecut --repo <FableCut clone>
```

Saved controls must be found again after a reload or a FableCut update. This saves the
controls of the same 26 states, changes or reloads the page, and counts which are found:

```sh
uv run doclens locate-eval fablecut --repo <FableCut clone>
```

### Tag a control by hand

Open FableCut, press F12 and choose the **DocLens** tab (it may be behind `»`).

1. Press **Pick an element** and click a control in the page. The click does not reach
   FableCut, so an open menu stays open and nothing is pressed. Esc stops.
   Or select an element in Elements and press **Use the one selected in Elements**.
2. Give it a label, the docs concept or task it belongs to, and notes, then save.
3. After a reload the list says which tags were found. **Show** points at one.

Tags are stored on this machine, for each FableCut version. **Export** and **Import** use a
JSON file. When a step speaks of something you tagged, by its label or its task, the cursor
goes to the element you tagged.

This tags nine controls in the real panel, reloads, and checks where each tag points:

```sh
uv run doclens tag-eval fablecut --repo <FableCut clone>
```

### Map the menus, tabs and dialogs

This starts a separate FableCut with made-up media, opens its menus, tabs, panels and
dialogs, and stores which click leads where:

```sh
uv run doclens explore fablecut --repo <FableCut clone>
```

It never uses the FableCut you have open. It presses only controls that are known to just
open something, blocks every request that could change or send anything, and stops if the
project changes or something asks for confirmation. The report in `evals/reports/` lists
every click. The graph goes to `data/uigraph/` and stays on this machine.

You can also show it the way yourself: in the **DocLens** tab of DevTools press
**Record my clicks**, use FableCut, then **Export recording** and add the file:

```sh
uv run doclens explore fablecut --add <recording.json>
```

While recording, your clicks work as always, so use a project you do not mind changing.
Only clicks are recorded, never what you type.

To check that questions are understood however they are put, record tasks in your own
words: type how you would ask for one (one way per line) in the box under **Teach it the
way around**, press **Record a task**, do it in FableCut, then **Finish task**. Every click
of a task is kept in order. Export, add the file to the graph as above, then:

```sh
uv run --extra ml doclens wording-eval fablecut --recording <recording.json>
```

It reports, for each way of asking, whether the control of the task's last click is among
those the model may pick from, and whether the question clears the "not in the docs" bar.
The ways of asking stay in the exported file on this machine.

## Questions in your own words

Before searching, a small model call puts the question in the docs' words ("portrait for
TikTok" becomes "vertical 9:16 canvas"); the search uses both. It uses the `rewrite` chain
in `models.toml`, the smaller free model first. Only the question is sent, as for answers.
If no model answers, the question is searched as asked. `--no-rewrite` turns it off.

## Recipes

A recipe is a task's steps, written once and checked on the app, so the cursor can guide it
without asking a model. They are kept in `data/recipes/<app>.toml`, on this computer only,
since their steps retell the app's docs. A step can say what is true once it is done; the
cursor then moves to the next step by itself when that happens, and the card says so if a
click did not do it.

```toml
app = "fablecut"
version = "1.24.0"

[[recipes]]
id = "export-video"
goal = "Export the project as a video file"
asks = ["How do I export?", "save my video as mp4"]

[[recipes.steps]]
say = "Click Export at the top right."
control = "btnExport"
then = { shows = ["dlvFormat"] }
```

A control is named by its catalog id: the registry's, or `ui:<key>` for one only the UI
graph has. A recipe may also say how the app must start (`start = "clips"`) and what the
user did before (`setup = ["key:Escape"]`).

`doclens recipes fablecut` lists them, names any control the catalog does not have, and
says whether each worked when last played. `doclens recipe-eval fablecut` plays them on a
scratch copy of FableCut with the extension, as a user who does what the cursor says, and
writes `data/recipes/fablecut.checked.json` and a report in `evals/reports/`. It does not
press anything that could change or remove work, or that needs a value; it then checks
only that the cursor is on it.

`doclens guide` and `doclens serve` try the recipes that worked before asking a model: the
question as asked is read by the local models only (about a second). If no recipe clearly
fits, the model answers as before. `--no-recipes` turns this off. `doclens recipe-match
fablecut` measures which recipe each eval question finds (`--rewrite` also tries the
question in the docs' words, with one call per question to the free rewrite chain; the
rewrites are kept for reruns).

## Checks

CI runs these in `backend/`:

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

and these in `extension/`:

```sh
npm ci
npm run compile
npm run build
```

With the extension built and `uv run playwright install chromium` done, `pytest` also
runs the browser tests in `tests/browser/`; otherwise it skips them.

## Layout

| Folder | Contents |
|---|---|
| `backend/` | Ingestion, retrieval, answers and the API: `core/`, `providers/`, `apps/` (see [architecture](docs/architecture.md#code-layout)) |
| `extension/` | Chrome and Edge extension: side panel, element finder and fake cursor (WXT + React) |
| `overlay/` | Desktop overlay (Phase 9) |
| `evals/` | Question sets, guide tasks and reports |
| `data/` | Local crawls and packs, never committed |

Decisions and their trade-offs are in [DECISIONS.md](DECISIONS.md).
