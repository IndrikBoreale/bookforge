# M32: Lower Claude costs per book

- Status: done
- Spec: [costs](../features/costs.md), section "M32 Lower Claude costs per book"

Cut the Claude API cost of a finished book without losing quality. Priorities when they conflict: text quality and data safety, cost, waiting time, simple code.

## Basis
- `llm_usage` was empty when this was planned (2026-12-27), so every amount below is calculated from a model book, not measured: 30 chapters of 3,000 German words, half of them with the autopilot. About 69 USD per book (51 to 88).
- Output is more than half of the cost, thinking tokens included. Their number is an assumption until slice 1 records real calls.
- Target: 20 % less, about 55 USD (expected 13 to 25 %). To be set again with real numbers after slice 1.

## Decisions
- Six PRs in three rounds instead of smaller slices, also where a PR exceeds the usual size bands (owner's decision). The spec is the first commit of slice 1.
- No model or effort step-down without a passed comparison. The pass mark of each suite is fixed before its run (spec, "Quality comparison").
- Paid comparison runs need the owner's approval per stage, about 21 USD in total.
- Draft, passage rewrite and translation stay on the strongest model until a blind comparison by the owner says otherwise. Claude Sonnet runs only as a test arm for passages.
- Claude Opus 5.6 and Sonnet 5.6 cost the same as 5.5, so they are test arms, not a saving. Opus 5.6 requires 30-day data retention at Anthropic.
- The whole-book review goes through the Batch API by default and can be switched back.
- Choosing model and effort per function is an advanced setting; three presets (economical, balanced, best quality) cover normal use. "Best quality" is exactly the state before M32.
- Not run: the blind comparison of prose (stage 3, `passages` and `drafts`) and the `approval` suite. First real chapters are to be measured; until then the approval call and everything that writes text keep their models.

## Rejected
- Cheaper models for the small one-off calls (`prefill`, `appendix`, `audiobook_lexicon`, `translation_glossary`, `series_recap`, `beta_personas`): together under 0.50 USD per book, less than proving it costs.
- Escalating to a stronger model when Claude "seems unsure": not reliably detectable. Only an invalid answer falls back.
- Trimming the context of writing calls: read from the cache it costs almost nothing, and continuity would suffer.
- Batch API for the approval call and entity extraction: the next chapter needs the result at once.
- Rechecking only changed passages in the autopilot and stopping without progress: already built (M19).
- Effort per message, so that the autopilot's first passage reads the draft's cached chapter context: at most 0.50 USD per book, likely less than half of it because the cache entry has mostly expired by then, for a beta that older models reject (spec, "Cache layout").

## Deferred until real usage is recorded
- Reusing an answer when text, prompt and model are unchanged.
- The learning run after an approval as a batch.
- A one-hour cache for the chapter context: pays off only if most passages are rewritten within an hour of the draft.
