# Translation

Spec for M6. Status and decisions: [roadmap](../roadmap/index.md).

## M6 Translation
- A translation project is derived from a finished German project.
- Glossary from the Story Bible: per entry, decide whether the name stays or is translated.
- Chapter-by-chapter translation, still approved per chapter, followed by English checks.
- Rules (`create_translation`, #482): a custom genre rule that is exactly the text of a recipe gets the text from the recipe file of the target language (`translate_rules` in `genres/service.py`; both files have the same recipe IDs and as many rules). The author's own genre rules and the naming rules are copied as they are and never sent to Claude for translating. The translation tab names them (`UntranslatedRules.tsx`) as long as they read as in the original: `untranslated_rules` and `untranslated_naming_rules` of the overview compare both projects, nothing is stored. So the note also appears in translations made before, whose rules are not changed.

## Batch translation (`translation/batch.py`)
- One job per run in `translation_jobs`, stored before its empty chapters are created: an empty chapter without a job would look as if nobody translated it. While it is `in_progress`, a second start and the retranslation of its chapters are refused (`translation.job_running`), so nothing is paid twice.
- Every job ends. `ended`: the results are taken over, each part `done` or `failed`. `failed`: the API does not have the results any more, because it does not know the batch (`batch_calls.is_unknown`: deleted, or another API key) or because the job is older than 28 days (`batch_calls.expired`; the API keeps results for 29 days). This happens e.g. after restoring a backup made while a batch ran. The whole-book review uses the same two rules. The Translation tab and the overview then say that it failed; the author can start again.
- Errors that can pass (no connection, overload, a missing or rejected key) keep the job running.
- A poll stores the state of each chapter right after its text and goes on with the `pending` ones only, so a poll cut off by a full disk or a locked file adds no text twice. An answer that cannot be stored fails its own part (`llm.invalid_json`). An empty book title, or a chapter title that is too long, is left out and the old one stays; the texts are kept (#551).
- Taking over the results does not need the original, only asking again for a refused part does.
