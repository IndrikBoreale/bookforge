# Mistakes that came back

Each class below cost several correction PRs, because one place was fixed at a time. Go through it before a feature is called done; the reviewer (`multi-pr` skill, section 5) goes through it again. Ask each question that fits the change, answer it with a test where one is possible.

| Class (`--class`) | Ask | Use |
|---|---|---|
| `unsaved-input` | Is typed text kept or asked about when the author leaves the page, goes back, reloads, a save fails, Claude's answer or another action replaces it, or another tab changes the same thing? | `useEdits`, `useUnsavedInput`, `useSavedOnBlur`, `useLoss` (`frontend/CLAUDE.md`) |
| `batch-job` | Does a double click or second tab pay twice? What if the API no longer has the batch, the connection breaks while results are read, or BookForge stops between paying and storing? Is only paid for what is used? | `BatchJob`, `Busy`, `batch_calls.is_lost` |
| `late-answer` | Is the chapter, text or project still the same when Claude's answer is stored? It may be deleted, approved or rewritten meanwhile. | `app/chapters/reading.py`, one transaction |
| `file-safety` | What if a file is damaged, locked (Windows), half written, or its folder is missing? "Cannot be read" must not look like "empty". | `app/jsonfile.py`, `write_model` |
| `series-ids` | Do IDs of Story Bible entries and chapter numbers still fit after a volume is moved, removed, imported, restored, copied as a variant or translated, or is not on this computer? | `app/story_data.py` |
| `flaky-test` | Does the test pass alone, repeated and on a slow machine? No fixed waits, no reliance on another test or on which answer comes first, no limit of a few seconds for something that must happen. | `pollUntil` in `e2e/fixtures.ts`, `PATIENCE` and `HOLD` in `tests/helpers/threads.py` |

Also: is an empty, cut off or refused answer of Claude handled, and is a paid call never repeated on its own?

A new class: a third issue of the same kind. Add it here and to `CLASSES` in `scripts/followup.py`, and create its label.
