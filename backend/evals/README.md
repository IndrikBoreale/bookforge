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
- **FAIL**: clearly on the wrong side.
- **look by hand**: the mark lies inside the interval, or it hangs on questions you have not answered. This is the normal outcome of a close result. The report says whether the mark itself was reached.
- **incomplete**: answers are missing, or today's arm has no usable answer for three or more chapters.
- **decides nothing**: only some cases (`--only`) or your own ones. The pass marks were fixed for the full built-in set.

Marks that count these very cases are decided by the plain count, as the spec words them: at most 1 false alarm on the clean timeline chapters, 19 of 20 valid answers in `json`, 9 of 12 passages, 6 of 8 drafts, the error box, and in the approval suite both marks once you have answered. The interval next to them is only information.

If today's arm has an answer that cannot be used (refused, cut off, invalid), counting it as empty would lower the bar for the candidate. That chapter is therefore left out of the comparisons with today's arm, for both arms, and the report says so. `resume` asks for such an answer once more if the limit allows.

The interval (95 %) comes from drawing the cases again at random. The case is the unit: three runs of one chapter show how much an answer varies, but they are not three chapters. If all cases agree the interval has no width. Even then a problem in up to 22 % of all chapters can go unseen with 12 cases, and in up to 39 % with 6.

How sharp that is, from a simulation with made-up hit rates (60 comparisons each) for the recall mark of `craft` and `timeline` at 5 points (since 2026-12-28 it is 10): a candidate 30 points worse always failed, one 15 points worse failed in about every second case and never passed, and one that is exactly as good as today passed in only 30 % (`craft`) and 10 % (`timeline`) of the comparisons. The rest was "look by hand". So a pass means something, and its absence does not mean that a model is worse.

All texts are invented, by the same author as the graders and the expected results, and shorter than real chapters. Every craft chapter has planted weaknesses, so the set cannot show how often a model finds fault with a clean one; the timeline suite has four clean chapters for that. Read a few answers yourself before you switch anything.

## Your part: questions and summaries

What a grader cannot decide goes into `doubtful.yaml` in the folder of the run, without the name of the model. Write `yes` or `no` after `answer:` and run `score`. A yes counts as found, a no as missed, and in the craft, timeline and entities suites also as a false alarm. As long as questions are open, `report.md` only gives their number, so that it cannot influence your answers. Answers are kept when a question is not asked for a while. After a change to the case or to what is expected in it the question is asked anew.

**The approval suite is decided by you.** Its grader only compares words, and a false sentence can have all the right ones. So a fact it does not find is a question and never a fail, and what it does find has to be confirmed. Read every summary in `approval.md` against the list of facts printed above it (54 summaries of about 200 words in a full run). For each one `doubtful.yaml` has a question: answer `yes` if everything marked as found is there and right, or name the facts that are not, for example `ilja-fliegt, funken`. Until all questions about an arm are answered its result is "look by hand". Only an answer the app could not use at all, or a missing timeline or tracking part, fails a candidate without you.

## Suites and costs

| Stage | Suite | Requests | Expected | Default limit |
|---|---|---|---|---|
| 1 | `cache` | 10 per layout | $0.56 per layout | $1.50 |
| 1 | `json` | 20 | $1.30 | $2.00 |
| 2 | `entities` | 96, batch | $0.57 | $2.50 |
| 2 | `craft` | 72, batch | $2.91 | $6.00 |
| 2 | `timeline` | 96, batch | $2.00 | $6.00 |
| 2 | `approval` | 54, batch | $1.32 | $5.00 |
| 3 | `passages` | 48 | $3.14 | $6.00 |
| 3 | `drafts` | 24 | $3.10 | $6.00 |
| 3 | `judge` | 72 or 32, batch | about $1.00 (passages), $0.80 (drafts) | $4.00 |

All amounts are estimates: 2.0 characters per token (measured on 2026-12-27 with 16 German prompts on Claude Opus 5.5: 1.97 to 2.05; the few English cases have more, so theirs is slightly too high) and an assumed answer length per arm (`output` in the suite), thinking included. The report shows the real usage values of the API and the cost they add up to by the app's price table. Your bill in the Claude Console is what counts.

**The limit is a reserve, not the expected bill.** It is checked before anything is sent, against the most a request could cost: 1.6 characters per token, everything written to the cache, and an answer that fills `max_tokens`, which stays as the app sets it. A batch is paid as a whole, so one that could exceed the limit is split and the next part waits for the real cost of the last. A higher limit means fewer batches and less waiting, not a higher cost. Only the `cache` suite cuts its answers short: nobody reads them, it counts cache tokens.

**Errors.** The SDK does not repeat requests here. After an overload or a lost connection the tool waits and tries again, shows it, and stops after five errors in a row. Attempts are counted from the start of each `run` or `resume`. What can be billed without a result is a direct call that breaks off after Claude has begun to answer: it is booked at its highest possible cost, and repeating it is paid again. A batch is never sent twice. If the connection breaks while one is being sent, the run stops and asks you to look into the Claude Console first (`resume --batch-id`, which you can repeat with another ID after a typing error).

## How it works

- `workspace.py` points the app at a temporary data folder before it reads its settings, and refuses to go on if the folder is, contains or lies in a real one. Every case becomes a project there.
- `wire.py` runs the app's own function (for example `extract_entities`) against a stub of the SDK and keeps the request it builds. The request is sent as it is, only without the fallback to another model, so a refusal shows up as one. The answer is then handed back to the same function, and what the app makes of it is graded. A prompt change is tested as shipped.
- An arm (`arms.py`) replaces model and effort of one call profile in this process. A request that does not carry its arm stops the run.
- Stage 2 grading is plain code (`graders/`), the verdicts are in `scoring.py`. The bounds of the pass marks are constants at the top of each suite file, and the names of the marks follow them. `FALSE_ALARMS_DECIDE` in `suites/craft.py` says whether the false alarms of the craft suite decide; they are only shown since 2026-12-28.
- Only an answer Claude ended itself is one. Refused, cut off and invalid answers of a candidate count as empty and are listed; those of today's arm take the chapter out of the comparison. Errors of the API are not answers and leave the result "incomplete".
- The approval call also returns the timeline, tracking and relationship parts. If today's arm delivers a timeline or tracking part and a candidate does not, the candidate fails. The parts are in `parts.md` to look through.
- A run keeps hashes of its prompts, cases, graders and pass marks. `resume` refuses to mix prompts, and the report says if cases or marks changed afterwards. Two processes cannot work on one run.

## Where results go

`data/evals/results/<timestamp>-<suite>/` in your data folder, which git ignores: `report.md`, `doubtful.yaml`, for the approval suite `approval.md` and `parts.md`, every answer with its usage (`answers.jsonl`), what was sent and paid (`events.jsonl`), and for stage 3 the page, your ratings and the key.

## Cases

All cases in `cases/` are invented for this purpose. `c` files are German chapters with planted weaknesses (also used for entities and passages), `t` files have planted contradictions, `k` files are clean, `e` files are English, `p` files are plans without a text. A file serves every suite it has a section for.

To add one, write `<name>.md` (the chapter, 900 to 1,500 words) and `<name>.yaml` next to it. Lower case letters, digits and hyphens in the name. The fields are the models in `cases.py`:

- the book: `title`, `language`, `genre`, `style`, `script`, `bible`, `earlier` (accepted chapters with summary, time and states), `chapter_title`, `brief`, `time_anchor`
- `entities`: `expected` names (any of `names` counts) and `tolerated` ones, which are neither found nor false alarms
- `craft` and `timeline`: `start` and `end` quote the first and last words of the place, each exactly once in the text; `categories` lists every category a careful reader could choose; `subtle: true` marks what is not visible at a glance (about half); `arguable: true` marks what a good editor could let pass: it counts, but misses of it are listed on their own; `also` names other figures a contradiction could be reported for; `timeline: []` marks a clean chapter. Write the recorded state as short as the app's own proposal would, without a hint at the contradiction
- `approval`: facts with `wordings`, a list of groups. A sentence states the fact if it has one wording of every group. A wording matches the beginning of a word, with `~` in front also the inside. `unless` lists words that make the match doubtful, such as the wrong person before the verb. The lists only decide what is asked, so do not refine them for ever. Add right and wrong summaries for it to `tests/data/evals_summaries.yaml`
- `passage`: the place and the instruction; `plan`: what the plan leaves open; `draft`: the scene plan

Your own chapters go into `data/evals/cases/` in the same form. That folder is only read. Built-in cases also need to keep the numbers of the spec: run `uv run pytest tests/test_evals_cases.py tests/test_evals_summaries.py`.

Changing a case, a prompt or an arm makes older runs incomparable. Fix a pass mark before a run, never after.

## Cache layouts

`suites/cache.py` compares the entries of `LAYOUTS`: the app with `BOOKFORGE_PLAN_SHARES_CACHE` off and on, whatever `.env` says. Both send passages the way the app does now, so the first pass mark is the one that tells the layouts apart (today's layout is expected to fail it), and the second one checks that a passage and its second variant read what the draft wrote. Book block and chapter context alone are 97 % of that, so the mark does not notice a Bible block that was written again; the last column of the table in the report names the parts that were read. Another layout is one more entry with a function that returns a context manager. The `json` suite always runs with the switch on.
