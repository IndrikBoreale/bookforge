# Translation

Spec for M6. Status and decisions: [roadmap](../roadmap/index.md).

## M6 Translation
- A translation project is derived from a finished German project.
- Glossary from the Story Bible: per entry, decide whether the name stays or is translated.
- Chapter-by-chapter translation, still approved per chapter, followed by English checks.
- Rules (`create_translation`, #482): a custom genre rule that is exactly the text of a recipe gets the text from the recipe file of the target language (`translate_rules` in `genres/service.py`; both files have the same recipe IDs and as many rules). The author's own genre rules and the naming rules are copied as they are and never sent to Claude for translating. The translation tab names them (`UntranslatedRules.tsx`) as long as they read as in the original: `untranslated_rules` and `untranslated_naming_rules` of the overview compare both projects, nothing is stored. So the note also appears in translations made before, whose rules are not changed.

## Batch translation (`translation/batch.py`)
- One job per run in `translation_jobs`, stored before its empty chapters are created: an empty chapter without a job would look as if nobody translated it. While it is `in_progress`, a second start and the retranslation of its chapters are refused (`translation.job_running`), so nothing is paid twice.
- Every job ends. `ended`: the results are taken over, each part `done` or `failed`. `failed`: the API said that the results are lost (`batch_calls.is_lost`). Either it does not show the batch (`batch.unknown`: a 404 with the API's own `not_found_error`; the batch is deleted or belongs to another workspace than the API key), or the batch has no results any more (`batch.no_results`; the API keeps them for 29 days after creation). The API is always asked first: the age of a job alone, or a 404 of a proxy, gives nothing up. This happens e.g. after restoring a backup made while a batch ran. The whole-book review uses the same rule. The Translation tab and the overview then say that it failed.
- Starting again after `failed` first asks the API for that batch (`_resumed`). If it answers, the job goes on instead of a new batch (`resumed_at`; the Translation tab says so), so nothing is paid twice. It asks without booking (`llm.batch_ask`); the take-over books the usage. The texts are those of the original and glossary as they were sent. Chapters that got a version since the job failed keep it, and so do book details that are filled in. If the batch is still lost, a new one is submitted. Any other error is shown, and nothing is paid.
- Errors that can pass (no connection, overload, a missing or rejected key, an unknown 404) keep the job running.
- A poll stores the state of each chapter right after its text and goes on with the `pending` ones only; if it was stopped between the two, the next one finds the text of this job and does not add it again. So a full disk, a locked file or a crash adds no text twice. Errors of the computer, also a damaged database, are raised, and the next poll tries again; anything else that cannot be stored fails its own part (`translation.not_stored`). An empty book title, or a chapter title that is too long, is left out and the old one stays; the texts are kept (#551).
- Taking over the results does not need the original, only asking again for a refused part does.
