# Quality comparison

Compares Claude models, effort levels and prompt layouts on BookForge's own prompts, so that a cheaper setting is only switched on after it has passed. Plan, arms and pass marks: section "M32 Lower Claude costs per book" of the costs spec (`docs/features/costs.md`).

It is started only by hand. CI and `scripts/check` run its unit tests with fakes (`tests/test_evals_*.py`) and never call Claude.

## Run it

In `backend/`:

```
uv run python -m evals list                       # suites, arms, pass marks, limits
uv run python -m evals run entities               # dry run: calls, tokens, expected cost
uv run python -m evals run entities --confirm     # calls Claude and costs money
uv run python -m evals resume <folder> --confirm  # go on after a stop, nothing is paid twice
uv run python -m evals report <folder>            # grade the stored answers again, no call
```

Without `--confirm` nothing is sent, and the process does not even have the API key. `--only c01 t05` runs some cases (good for a first look, but it decides nothing), `--limit-usd` changes the dollar limit, `--cases own` or `--cases all` uses your own cases.

The two suites of stage 3 are rated by you:

```
uv run python -m evals blind <folder>   # opens blind.html
uv run python -m evals score <folder>   # after filling in ratings.yaml
uv run python -m evals judge <folder>   # optional opinion of Claude, dry without --confirm
```

`blind.html` shows today's version and one candidate per pair, in random order and without names. Write your ratings into `ratings.yaml` next to it: whether text 2 is better, equal or worse than text 1, and any factual, name or joining error. Leave `key.json` closed until you are done. Today's version of a case comes up once per candidate, each time in another round, so rate the rounds on different days if you can. Claude's opinion lands in `judge.md`; it looks at every pair in both orders and never decides.

## Suites and costs

| Stage | Suite | Requests | Expected | Default limit |
|---|---|---|---|---|
| 1 | `cache` | 8 per layout | $0.35 per layout | $1.50 |
| 1 | `json` | 20 | $1.18 | $1.50 |
| 2 | `entities` | 96, batch | $0.49 | $1.00 |
| 2 | `craft` | 72, batch | $2.71 | $3.00 |
| 2 | `timeline` | 96, batch | $1.77 | $2.50 |
| 2 | `approval` | 54, batch | $1.14 | $1.50 |
| 3 | `passages` | 48 | $2.72 | $4.00 |
| 3 | `drafts` | 24 | $2.94 | $4.00 |
| 3 | `judge` | 72 or 32, batch | $0.87 (passages), $0.59 (drafts) | $2.00 |

All amounts are estimates: 3.5 characters per token and an assumed answer length per arm (`output` in the suite), thinking included. The report shows the real usage values of the API and the cost they add up to by the app's price table. Your bill in the Claude Console is what counts.

**The limit** is checked before anything is sent, against the most a request could cost: 2.5 characters per token, everything written to the cache, and an answer that fills `max_tokens`. A batch is paid as a whole, so one that could exceed the limit is split and the next part waits for the real cost of the last. A higher limit therefore means fewer batches and less waiting, not a higher cost. To keep that reserve small, each suite caps `max_tokens` (`ceiling`) at or below the app's own value; an answer cut off there is listed as unusable.

## How it works

- `workspace.py` points the app at a temporary data folder before it reads its settings, and refuses to go on if the folder is, contains or lies in a real one. Every case becomes a project there.
- `wire.py` runs the app's own function (for example `extract_entities`) against a stub of the SDK and keeps the request it builds. The request is sent as it is, only without the fallback to another model, so a refusal shows up as one. The answer is then handed back to the same function, and what the app makes of it is graded. A prompt change is tested as shipped.
- An arm (`arms.py`) replaces model and effort of one call profile in this process. A request that does not carry its arm stops the run.
- Stage 2 grading is plain code (`graders/`). What it cannot decide, such as the right place with another category, is listed as doubtful. It counts as missed, and if a pass mark hangs on it the result is "look by hand".
- Errors of the API are not answers: they are asked once more and otherwise leave the result "incomplete". Refused, cut off and unreadable answers count as empty ones and are listed.

## Where results go

`data/evals/results/<timestamp>-<suite>/` in your data folder, which git ignores: `report.md`, every answer with its usage (`answers.jsonl`), what was sent and paid (`events.jsonl`), and for stage 3 the page, your ratings and the key. If the connection breaks while a batch is being sent, the run stops and asks you to look into the Claude Console first (`resume --batch-id`).

## Cases

All cases in `cases/` are invented for this purpose. `c` files are German chapters with planted weaknesses (also used for entities and passages), `t` files have planted contradictions, `k` files are clean, `e` files are English, `p` files are plans without a text. A file serves every suite it has a section for.

To add one, write `<name>.md` (the chapter, 900 to 1,500 words) and `<name>.yaml` next to it. Lower case letters, digits and hyphens in the name. The fields are the models in `cases.py`:

- the book: `title`, `language`, `genre`, `style`, `script`, `bible`, `earlier` (accepted chapters with summary, time and states), `chapter_title`, `brief`, `time_anchor`
- `entities`: `expected` names (any of `names` counts) and `tolerated` ones, which are neither found nor false alarms
- `craft` and `timeline`: `start` and `end` quote the first and last words of the place, each exactly once in the text; `categories` lists every category a careful reader could choose, `timeline: []` marks a clean chapter
- `approval`: facts with `wordings`, a list of groups. A sentence states the fact if it has one wording of every group. A wording matches the beginning of a word, with `~` in front also the inside
- `passage`: the place and the instruction; `plan`: what the plan leaves open; `draft`: the scene plan

Your own chapters go into `data/evals/cases/` in the same form. That folder is only read. Built-in cases also need to keep the numbers of the spec: run `uv run pytest tests/test_evals_cases.py tests/test_evals_summaries.py`.

Changing a case, a prompt or an arm makes older runs incomparable; `resume` refuses to mix them. Fix a pass mark before a run, never after.

## Plugging in the new cache layout

`suites/cache.py` has the list `LAYOUTS`. The arm `new-layout` has no `activate` yet and is reported as "not available". Give it a function that returns a context manager which turns the new layout on (and give `today-layout` one that turns it off, if the new one is the default by then).
