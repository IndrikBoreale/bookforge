# Quality comparison

Compares Claude models, effort levels and prompt layouts on BookForge's own prompts, so that a cheaper setting is only switched on after it has passed. Plan, arms and pass marks: section "M32 Lower Claude costs per book" of the costs spec (`docs/features/costs.md`).

It is started only by hand. CI and `scripts/check` run its unit tests with fakes (`tests/test_evals_*.py`) and never call Claude.

## Run it

In `backend/`:

```
uv run python -m evals list                       # suites, arms, pass marks, limits
uv run python -m evals run entities               # dry run: calls, tokens, expected cost
uv run python -m evals run entities --confirm     # calls Claude and costs money
uv run python -m evals resume <folder> --confirm  # go on after a stop, keeps every stored answer
uv run python -m evals report <folder>            # grade the stored answers again, no call
uv run python -m evals score <folder>             # the same with your answers in doubtful.yaml
```

Without `--confirm` nothing is sent, and the process does not even have the API key. `--only c01 t05` runs some cases (good for a first look, but it decides nothing), `--limit-usd` changes the dollar limit, `--cases own` or `--cases all` uses your own cases.

The two suites of stage 3 are rated by you:

```
uv run python -m evals blind <folder>   # opens blind.html
uv run python -m evals score <folder>   # after filling in ratings.yaml
uv run python -m evals judge <folder>   # optional opinion of Claude, dry without --confirm
```

`blind.html` shows today's version and one candidate per pair, in random order and without names. Write your ratings into `ratings.yaml` next to it: whether text 2 is better, equal or worse than text 1, and any factual, name or joining error. Leave `key.json` closed until you are done. Today's version of a case comes up once per candidate, each time in another round, so rate the rounds on different days if you can. Claude's opinion lands in `judge.md`; it looks at every pair in both orders and never decides.

## What the numbers can and cannot show

The sets are small: 12 to 16 chapters, 6 for the approval, 8 to 12 for the blind comparisons. That is enough to notice a gross loss and not enough to prove that there is none.

- **no gross loss found**: the figure is on the right side of its mark, and so is its whole interval. It does not mean "equally good".
- **FAIL**: clearly on the wrong side, or a mark about these very cases is missed (a critical fact, a factual error).
- **look by hand**: the mark lies inside the interval, or it hangs on doubtful matches. This is the normal outcome of a close result. The report says whether the mark itself was reached.
- **incomplete**: answers are missing, or today's arm has an answer that cannot be used (refused, cut off, invalid). Counted as empty it would lower the bar for the candidate, so nothing is compared. Start a new run.
- **decides nothing**: only some cases (`--only`) or your own ones. The pass marks were fixed for the full built-in set.

The interval (95 %) comes from drawing the cases again at random. The case is the unit: three runs of one chapter show how much an answer varies, but they are not three chapters. If all cases agree the interval has no width. Even then a problem in up to 22 % of all chapters can go unseen with 12 cases, and in up to 39 % with 6.

How sharp that is, from a simulation with made-up hit rates (60 comparisons each) for the recall mark of `craft` and `timeline`: a candidate 30 points worse always failed, one 15 points worse failed in about every second case and never passed, and one that is exactly as good as today passed in only 30 % (`craft`) and 10 % (`timeline`) of the comparisons. The rest was "look by hand". So a pass means something, and its absence does not mean that a model is worse.

All texts are invented, by the same author as the graders and the expected results, and shorter than real chapters. Every craft chapter has planted weaknesses, so the set cannot show how often a model finds fault with a clean one; the timeline suite has four clean chapters for that. The facts grader compares words: it notices a negation or the wrong person in a sentence and then asks you, but not every way to turn a fact round. Read a few answers yourself before you switch anything.

## Doubtful matches

What a grader cannot decide goes into `doubtful.yaml` in the folder of the run, each question once and without the name of the model. Write `yes` or `no` after `answer:` and run `score`. A yes counts as found, a no as missed, and in the craft, timeline and entities suites also as a false alarm. Open questions count against a candidate and for it, and if a mark hangs on that, the result stays "look by hand".

## Suites and costs

| Stage | Suite | Requests | Expected | Default limit |
|---|---|---|---|---|
| 1 | `cache` | 8 per layout | $0.35 per layout | $1.50 |
| 1 | `json` | 20 | $1.18 | $2.00 |
| 2 | `entities` | 96, batch | $0.49 | $2.50 |
| 2 | `craft` | 72, batch | $2.71 | $6.00 |
| 2 | `timeline` | 96, batch | $1.76 | $6.00 |
| 2 | `approval` | 54, batch | $1.14 | $5.00 |
| 3 | `passages` | 48 | $2.72 | $6.00 |
| 3 | `drafts` | 24 | $2.94 | $6.00 |
| 3 | `judge` | 72 or 32, batch | $0.86 (passages), $0.59 (drafts) | $4.00 |

All amounts are estimates: 3.5 characters per token and an assumed answer length per arm (`output` in the suite), thinking included. The report shows the real usage values of the API and the cost they add up to by the app's price table. Your bill in the Claude Console is what counts.

**The limit is a reserve, not the expected bill.** It is checked before anything is sent, against the most a request could cost: 2.5 characters per token, everything written to the cache, and an answer that fills `max_tokens`, which stays as the app sets it. A batch is paid as a whole, so one that could exceed the limit is split and the next part waits for the real cost of the last. A higher limit means fewer batches and less waiting, not a higher cost. Only the `cache` suite cuts its answers short: nobody reads them, it counts cache tokens.

**Errors.** The SDK does not repeat requests here. After an overload or a lost connection the tool waits and tries again, shows it, and stops after five errors in a row. Attempts are counted from the start of each `run` or `resume`. What can be billed without a result is a direct call that breaks off after Claude has begun to answer: it is booked at its highest possible cost, and repeating it is paid again. A batch is never sent twice. If the connection breaks while one is being sent, the run stops and asks you to look into the Claude Console first (`resume --batch-id`, which you can repeat with another ID after a typing error).

## How it works

- `workspace.py` points the app at a temporary data folder before it reads its settings, and refuses to go on if the folder is, contains or lies in a real one. Every case becomes a project there.
- `wire.py` runs the app's own function (for example `extract_entities`) against a stub of the SDK and keeps the request it builds. The request is sent as it is, only without the fallback to another model, so a refusal shows up as one. The answer is then handed back to the same function, and what the app makes of it is graded. A prompt change is tested as shipped.
- An arm (`arms.py`) replaces model and effort of one call profile in this process. A request that does not carry its arm stops the run.
- Stage 2 grading is plain code (`graders/`), the verdicts are in `scoring.py`.
- Only an answer Claude ended itself is one. Refused, cut off and invalid answers of a candidate count as empty and are listed. Errors of the API are not answers and leave the result "incomplete".
- The approval call also returns the timeline, tracking and relationship parts. If today's arm delivers a timeline or tracking part and a candidate does not, the candidate fails. The parts are in `parts.md` to look through.
- A run keeps hashes of its prompts, cases, graders and pass marks. `resume` refuses to mix prompts, and the report says if cases or marks changed afterwards. Two processes cannot work on one run.

## Where results go

`data/evals/results/<timestamp>-<suite>/` in your data folder, which git ignores: `report.md`, `doubtful.yaml`, every answer with its usage (`answers.jsonl`), what was sent and paid (`events.jsonl`), and for stage 3 the page, your ratings and the key.

## Cases

All cases in `cases/` are invented for this purpose. `c` files are German chapters with planted weaknesses (also used for entities and passages), `t` files have planted contradictions, `k` files are clean, `e` files are English, `p` files are plans without a text. A file serves every suite it has a section for.

To add one, write `<name>.md` (the chapter, 900 to 1,500 words) and `<name>.yaml` next to it. Lower case letters, digits and hyphens in the name. The fields are the models in `cases.py`:

- the book: `title`, `language`, `genre`, `style`, `script`, `bible`, `earlier` (accepted chapters with summary, time and states), `chapter_title`, `brief`, `time_anchor`
- `entities`: `expected` names (any of `names` counts) and `tolerated` ones, which are neither found nor false alarms
- `craft` and `timeline`: `start` and `end` quote the first and last words of the place, each exactly once in the text; `categories` lists every category a careful reader could choose; `subtle: true` marks what is not visible at a glance (about half); `also` names other figures a contradiction could be reported for; `timeline: []` marks a clean chapter. Write the recorded state as short as the app's own proposal would, without a hint at the contradiction
- `approval`: facts with `wordings`, a list of groups. A sentence states the fact if it has one wording of every group. A wording matches the beginning of a word, with `~` in front also the inside. `unless` lists words that make the match doubtful, such as the wrong person before the verb. Add right and wrong summaries for it to `tests/data/evals_summaries.yaml`
- `passage`: the place and the instruction; `plan`: what the plan leaves open; `draft`: the scene plan

Your own chapters go into `data/evals/cases/` in the same form. That folder is only read. Built-in cases also need to keep the numbers of the spec: run `uv run pytest tests/test_evals_cases.py tests/test_evals_summaries.py`.

Changing a case, a prompt or an arm makes older runs incomparable. Fix a pass mark before a run, never after.

## Plugging in the new cache layout

`suites/cache.py` has the list `LAYOUTS`. The arm `new-layout` has no `activate` yet and is reported as "not available". Give it a function that returns a context manager which turns the new layout on (and give `today-layout` one that turns it off, if the new one is the default by then).
