# Architecture

Outline only. It grows with each phase.

```mermaid
flowchart LR
  Docs[Product docs] --> Ingest --> Qdrant[(Qdrant: chunks)]
  Ingest --> Map[UI action map] --> SQLite[(SQLite)]
  User[Extension or overlay] --> API --> Answer[Answer engine]
  Qdrant --> Answer
  SQLite --> Answer
  Answer --> User
```

Guide and Auto mode run one loop: plan, ground, act, verify. Grounding tries the
accessibility tree, then vision, then a text-only instruction.

## Ingestion

1. **Discover** pages from llms.txt, then the sitemap, then nav links.
2. **Fetch** them while obeying robots.txt, a rate limit and a domain allowlist.
3. **Extract** Markdown: the site's own if published, otherwise Trafilatura. If a
   page has no static content, Crawl4AI renders it first.
4. **Store** pages in SQLite, writing only those whose content hash changed.
5. **Chunk** by heading into 300-800 tokens, each starting with breadcrumb and URL.

Apps whose docs ship in a local repository (FableCut) skip steps 1-3. Their adapter
reads the files of the tagged release, splits them into sections and links each one
to the official docs site or to GitHub at that tag. Each chunk also records its
source file, its audience (user or agent) and the UI area it covers.

## Expected-UI registry

Parsers read the controls a product should have from its own code: for FableCut,
`index.html`, the shortcuts dialog, and the menu and Inspector builders in
`app.js`. Each entry has a selector, label, area, shortcut, a docs link and a
`destructive` flag from reviewed rules. A coverage report counts how many
documented tasks name only controls the registry knows. A live check opens the
running app with Playwright and confirms each selector finds one element with
the expected accessible name.

## Retrieval

Each app has its own Qdrant collection. Every chunk is stored with a dense
vector and a sparse (keyword weight) vector from bge-m3, plus its provenance:
app, version, source URL and breadcrumb.

A question is embedded the same way. Qdrant takes the top 30 from each vector
type and fuses them by reciprocal rank. bge-reranker-v2-m3 then scores each of
the 30 against the question and keeps the best 6.

Searches can be filtered by version, audience and UI area (keyword payload
indexes). Each side fetches 60 so the fused list is cut to 30 in a fixed order,
ties broken by chunk id. The final order multiplies the reranker score by an
audience weight, so user docs win over the agent manual when both fit equally.

The embedder and reranker sit behind the `Embedder` and `Reranker` interfaces in
`doclens.core.interfaces`, so cloud models can replace them.

## Answers

`AnswerEngine` (`core/answer`) retrieves the top 6 excerpts and, unless the best
reranker score is under the "not in the docs" threshold, asks a chat model for
JSON: whether the docs answer the question, the answer with `[n]` citations, and
the excerpt numbers used. The reply is checked in code: shape, citations that
exist, and every bold UI term present in a cited excerpt. Problems go back to
the model once; a second failure is reported, not hidden.

Chat models implement `ChatModel` (`core/interfaces/chat.py`). The `Router`
(`core/llm`) walks an ordered chain from `providers/models.toml`: it skips paid
models unless allowed, paces each model under its per-minute limits, waits out
short rate limits, counts daily use in SQLite and falls back on errors.
Providers (`providers/cloud`, `providers/local/ollama.py`) only map HTTP to the
core errors and never log keys.

`core/evals/qa.py` grades a TOML case file: recall@k, citation accuracy, fact
accuracy and hallucination rate, all in code.

## Guide mode

`GuideEngine` (`core/guide`) extends the answer engine. Code first picks the 40
controls that best match the question and the retrieved excerpts (`candidates.py`, by
shared words and by meaning). One model call returns the
answer plus steps; each step names one of those controls or "none", and the JSON
schema allows only those ids. Code checks again: a step must name its control by
label or shortcut, or it loses the cursor and is shown as text. `targets.py` then
settles what the cursor is drawn on: the button behind a shortcut, a control the
step names without targeting it, and the route to a hidden one (written per app in
`apps/<app>/reach.py`).

`core/serve` is the local API the extension calls: Python's threaded stdlib
server on 127.0.0.1 with a token, a Host check and an extension-only origin
check. `doclens serve` wires it to one guide engine, so both endpoints share a
model router and its pacing.

The extension (`extension/`, WXT + React, Chrome and Edge) has a side panel and an
ask bar (Alt+Shift+H, `entrypoints/askbar`) that ask the API, and a content script
that finds each step's control in the live page (registry selector, or a unique
accessible name if it has none, then the shortcut) and draws a cursor and ring over
it in a closed shadow root, with a step card under it (`entrypoints/card`). The bar
and the card are extension pages in frames, so the app gets none of their keys or
clicks; they and the side panel share one conversation per tab in session storage
(`lib/session.ts`). While the control is
hidden the cursor is on the next thing to open, and it moves on when the user has
opened it (`lib/route.ts`, `lib/guide.ts`). It never clicks or
types, never reads input values, and skips password and payment fields.

`core/evals/guide.py` and `guide_live.py` run the scripted tasks in Playwright's
Chromium with the extension loaded and grade where the cursor was drawn against
the control's own element, measured independently.

### UI map (P1)

`extension/lib/uimap` lists what is on the page now: controls, headings, dialogs,
canvases and frames, each with role, name, state, box, the panels around it, the text
beside it and several ways to find it again. It looks into open and closed shadow roots
and same-origin frames. Hidden, covered and scrolled-away controls are listed and marked
as such. Password, payment and one-time-code fields are only counted, field values are
never read, and the user's own names are cut out. `compact.ts` turns the map into short
lines for a prompt. `page.ts` turns it into what the local server is told (P5).

`core/evals/uimap.py` and `uimap_live.py` compare it with Chrome's accessibility tree.

### Finding a saved element again (P2)

`resolve.ts` saves an element with all its evidence and with how its look-alikes
differed. To find it, every element of a new map is weighed against that evidence. The
best one is taken only if it is proven not to be one of the old look-alikes and is
clearly ahead of the next; otherwise the answer is `lost` or `unsure`. Locators that no
longer fit are renewed, with before and after in the healing log (`heal-log.ts`).
`core/evals/locators.py` and `locators_live.py` measure it.

### DevTools panel and tags (P3)

`entrypoints/devtools` adds the panel, `entrypoints/tags-panel` draws it. It only shows
things: its messages go through the background script to the content script, where
`tagger.ts` does the work. `picker.ts` lets the user click an element without the app
seeing the click, `tags.ts` stores tags per app and version and reads imported files. A
tag holds what `resolve.ts` saves of an element, so it is found, refused and healed by the
same rules. `core/evals/devtools.py` drives the panel inside the real DevTools window, for
the tests and for `tag-eval` (`tags_live.py`).

### Exploration and the UI graph (P4)

A screen is the set of controls and headings that can be seen at one moment
(`lib/uimap/screen.ts`). The UI graph (`core/uigraph/model.py`) holds screens, and which
click on which control leads from one to the next. `route()` gives the fewest clicks from
what is on screen now to a control that is not. Controls are kept with the same evidence
as tags, and all of the user's clips of one kind count as one control.

`explore.py` opens an app's menus, tabs and dialogs breadth first. `policy.py` decides what
it may press; `apps/<app>/explore.py` holds the app's allow and deny lists. Requests that
could change or send something are refused in the browser, the project is compared after
every click, and a dialog, download or new window ends the run. `replay()` then walks to
each screen again in a new session. `lib/recorder.ts` makes the same kind of graph from the
user's own clicks, and `doclens explore --add` merges it.

### Matching steps with the page (P5)

`core/guide/catalog.py` joins the registry with the UI graph into one list of controls,
with the keys each has on a live page. The model picks from that list, and never gives a
place. `core/guide/match.py` then works on this computer with the page the extension sent
along (which controls can be used now, and the user's tags). A step gets, in this order: the
user's tag, the control on the page, or the way to it by the graph. When the only way starts
at something of the user's own that the page lacks, such as a clip in an empty project, the
step says to add one first. With none of these it keeps the registry's selector and
hand-written way.

An app adapter may add a note to a control's description: FableCut's says which clip value
an Inspector field sets (`data-k`), so a doc that names `props.speed` leads to the Speed
slider. When a step points at nothing, code gives it the one control its text names, if
exactly one fits; such steps are marked as found on the page, not in the docs.

In the extension, `lib/target.ts` turns that into an element: by key, else by its saved
evidence (a repair is logged), else the last thing on the way that can be used now.
`lib/route.ts` falls back to the registry. The page goes into a prompt only when the user
shares it, or when every model runs on this computer.

`core/evals/match.py` and `match_live.py` follow the cursor for 40 documented tasks and
grade where it ends up.

### Questions in the user's words

`core/answer/rewrite.py` asks a small model for the question's goal in the docs' words and
up to three search queries. `Retriever.retrieve(also=...)` searches with each, fuses the
lists by reciprocal rank and keeps the better reranker score of the question and the goal,
so the question's own search is never lost. The goal also counts when ranking controls, and
the prompt shows it beside the question. `core/evals/wording.py` measures, without writing
answers, whether each way of asking finds the right control and clears the bar; the ways
come from `evals/<app>/wording.toml` and from tasks recorded in the DevTools panel.

### Recipes (rebuild, R1)

A recipe is one task the docs describe, written once and checked on the app: its goal, the
ways people ask for it, and its steps. Each step names its control by registry id and may
say what is true once it is done (`then`: controls that show or hide). `core/recipes/model.py`
reads `data/recipes/<app>.toml` and names controls the registry lacks (`doclens recipes`).
`core/recipes/play.py` turns a recipe into the same `Guide` a model's answer gives, with no
model call: steps are made by `make_step`, placed on the page by `GuideEngine.place`, and a
step's check carries each control as it would be found on that page.

In the extension, `StepGuide` watches a step that has a check. It moves on once the check
comes true after the step was shown, or, when it was already true, once the user used the
step's own control. The background then shows the next step of the shared conversation, or
ends the guide after the last. If the control was used and the check is still not true 3 s
later, the card says what did not appear. Matching a question with a recipe comes in R3.

### Checking recipes (R2)

Controls are named by catalog id, so `ui:<key>` controls of the graph can be used. A recipe
says how the app starts (`start`, `setup`). `doclens recipe-eval` (`core/evals/recipes_live.py`)
opens a scratch copy of the app per recipe, asks the extension to point at each step, clicks
what the cursor says to open, uses the step's control at the cursor's tip and waits for its
check. It holds back from controls that could change work (unless exploring pressed them
safely) or need a value, and then counts the step by where the ring is. It tells that by the
runner's own selector: the registry's, else exploring's unique CSS (not by position), else
the control's words, and by position only when the words find nothing. Results go to
`data/recipes/<app>.checked.json` (`core/recipes/checked.py`), per app version.

When several kinds of a control are on screen (four clips), `match` keeps those the step or
question names ("the video clip"), and all when the words tell none apart.

### Finding the recipe (R3)

`core/recipes/find.py` matches a question with the recipes that worked on this version
(`working()`), as a small ranker before a judge: bge-m3 shortlists the 8 nearest in meaning,
then the reranker reads the question against each one's goal, ask, and goal with its steps.
The best is used when it clears `BAR` and beats the next by `MARGIN`. `GuideEngine.guide`
tries it on the question as asked (no model; sources from the local search), and otherwise
asks the model as before. The finder can also read the rewrite's texts (`also`), but the
guide does not use that (decision 176). `core/evals/recipe_match.py` keeps
every score, so the bar and margin can be tried after one pass.

### The control index (R4)

The 40 controls offered to the model are ranked by shared words and by meaning, merged by
reciprocal rank (`candidates.py`). For meaning, `Catalog.about` gives each control its name,
description, menu path and area, and now also up to 3 sentences the docs write about it
(`core/guide/said.py`): those that put the control's name in bold, user docs first. A word
such as "speed" alone does not count, since most such sentences are about something else.
These say what a control is for ("Find silences ... marks every pause on the timeline"),
which its name and place do not. bge-m3 embeds the 639 controls once (about 5 s) and each
question in about 0.07 s. A reranker pass over the best 60 was measured and left out
(decision 179).

Trade-offs are recorded in [DECISIONS.md](../DECISIONS.md).

## Code layout

The backend is split so that no product or model is built into the core:

| Package | Holds | May import |
|---|---|---|
| `doclens.core` | Schemas, interfaces, chunking, hashing, page store, hybrid retrieval, answers, guide plans, the local API, routing, evals | Only `doclens.core` |
| `doclens.providers` | Model implementations behind core interfaces (`local/`: bge-m3, bge-reranker-v2-m3, Ollama; `cloud/`: Groq and OpenRouter) and `models.toml` | `doclens.core` |
| `doclens.apps` | One adapter per product (`claude_code/`: web docs crawl) and the `APPS` registry | `doclens.core` |
| `doclens.cli` | Wires an app, providers and the core together | Everything |
