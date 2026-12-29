# Plot variants

Spec for M31. Status and decisions: [roadmap](../roadmap/m31-plot-variants.md).

The author branches a book from chapter N, writes another turn of the story with the normal tools, compares both versions and takes one over. Creating, comparing, updating, discarding and adopting never call Claude; writing in a variant costs what it costs in any project.

## Model
- A variant is a project folder of its own, so every tool works in it unchanged. `project.yaml` gets `variant_of` (slug of the original), `branch_from` (N) and `branched_at`.
- N is any chapter whose earlier chapters are all approved, at most one after the last approved chapter; N = 1 is allowed.
- A book can have several variants. There are no variants of variants, no variants of translations and no translations of variants.
- `projects.list_projects()` returns books only. Callers that need variants ask for them explicitly: the job list (batch jobs advance only when polled), the activity feed and the variants of one book. New callers are safe by default.

## Creating
- `project.db` is copied with SQLite's backup API (`backup/pack.py`), the other files one by one from an allow list. `backup.restore` is not used: under another slug it would detach the copy from its series.
- Copied: script, script review, script timeline, prefill, `appendix.json`, `audiobook.json`, autopilot settings, and the chapter files, craft reviews and content ratings of chapters before N.
- The folder is built in the staging area and moved into place. Its slug is `<original>-v<n>`, never one that a discarded variant left costs or backups under; other new projects avoid slugs with backups as well, see [backup](backup.md). `project.yaml` stores the effective settings, so a variant stays complete when its original is missing.
- Never copied: jobs and everything with a batch ID (`jobs/`, `book_review_batch*.json`, rows of `translation_jobs`, `autofix_jobs`, `beta_jobs`), because two projects polling one batch would book it twice; autopilot runs, `editor_import.json`, `import_source.json`, `import_review.json`, `export/`, activity events, book reviews and beta reports.
- From N on the variant keeps the outline and the planned chapters (title, notes) and starts without scene plans, texts, summaries, timeline, states, relationships, questions, findings and reactions. Threads and setups follow the rules of a deleted chapter (`outline/trim.py`, [outline](outline.md)), except that they keep the dates of the original, because adopting compares them: thread events from N on are removed, and a setup paid off from N on is open again. A thread that lost events takes the status its remaining ones say, unless the author had set another status by hand; that one stays. Thread and setup proposals read from a replaced text go; confirmed ones and proposals planned from the script stay. A finding stays only if all its chapters lie before N.
- The Story Bible is copied whole, without the open proposals of chapters from N on. The author removes what does not fit the new turn.
- **ID ranges:** every `AUTOINCREMENT` table of the variant continues in a number range that neither the original nor another variant uses. The same ID therefore always means the same row, and adopting needs no ID mapping. A range holds 100,000 IDs and is numbered by the minute it was given out (`variants/ranges.py`), so a discarded variant restored later never meets a newer range. A table that a later migration adds starts in the database's own range (`migrations`).
- The current state of the shared part (chapters before N: text, plan, outline entry) is remembered as one fingerprint per chapter in `variant.json` (`variants/shared.py`).

## Shared part
- Chapters before N and their outline entries are locked in the variant (`variants.before_branch`): no edit, reopen, fix or approval, and an outline change must not move entries across N. Timeline entries, states and relationships before N are locked too, because adopting would drop such changes.
- Actions on the whole book work from N on: a generated outline keeps the shared entries, search and replace and renaming a Bible entry skip the shared chapters, a located fix of a finding changes only passages from N on, relationship and timeline proposals for shared chapters are left out. A paid action on a shared chapter is refused before the call.
- If the original has no outline entries before N, the variant may add them.
- If the original's shared part changes, the variant shows which chapters differ. One click copies them over with versions, summary, timeline, states, relationships and outline entry; nothing happens by itself.

### Updating it
- `POST /api/projects/{variant}/variants/update`, `variants/update.py`. The overview names the changed chapters of every variant (`changed`); the banner of an open variant and the Variants tab show them.
- Only text, plan and outline entry count as a change, as in the fingerprint. A change of the summary, timeline, states or relationships alone is not shown; it comes along when the chapter is taken over for another reason.
- Only the chapters that differ are replaced, in every table of `reset.CHAPTER_ROWS`, with their exported file, craft review and content rating. Findings that name only shared chapters, one of them replaced, are the original's afterwards. Everything from N on, and the variant's threads, setups and Story Bible, stay.
- **Reopened chapter:** a changed chapter that is not approved in the original blocks the whole update (`variants.shared_open`): the variant could not approve it itself, and a mix of two states of the original would be hard to understand. Reopening alone, without a new text, is no change.
- **Deleted chapter:** it is named as such and blocks the update too, until the original has it again, approved. The variant keeps its copy: a gap before N would stop all writing.
- **Outline entry:** one the original does not have stays in the variant, for the same reason.
- **Story Bible entries** the copied states, relationships and questions refer to: one the original added after the branch comes along under its own ID (with a number behind the name if the variant uses the name for something else), an entry of the same name and type is used instead, and one the original promoted to the series after the branch is the variant's own copy again. An entry the author removed from the variant stays removed, and the states and relationships that need it are left out.
- **Running work:** refused while a job runs or a chapter is being written in the variant or the original (`variants.job_running`), and while the steps after an approval still run there (`variants.follow_up_running`). These steps, the automatic backup and the approval hooks, count as running from the answer to the approval until the last one has ended, also after a failed one (`hooks.follow_up`). The message names them and the chapter: a short wait is enough. `variants/idle.py` holds these checks for updating, adopting and discarding.
- **Missing original:** nothing is shown as changed, and the update answers `variants.original_missing`.
- **Errors:** the database changes in one transaction, and the files are put back if any step or the commit fails, so the variant stays as it was.
- If the original counts in a later ID range than the variant (it was restored from a backup), the variant continues in a new one, because the copied rows would push its counters into the original's.
- `variants/transfer.py` copies chapters, findings and files between any two versions and knows no direction; `ids` translates Story Bible IDs.

## Series
- A variant reads its series through the original: same volume number, shared settings, recap of the earlier volumes and series Bible, with the same negative IDs.
- It never writes there. Approval does not promote entries, manual promotion, overrides, volume summaries, and the series page's actions on a volume's own settings are refused (`variants.series_read_only`), and a clarifying answer about a series entry can only be kept as a chapter note.
- Series entries the original promoted after the branch are hidden in the variant, which still has its own copy of them.
- While a book has variants it cannot join or leave a series, and its series cannot be deleted (`variants.exist`): both would renumber the entries the variants refer to. Restoring a backup cannot put such a book into a series either. A variant cannot become a volume. It can still override shared settings for itself in its own project settings.

## Costs, activity, learning, backup
- `llm_usage` gets a column `book`: the original's slug for a variant, else the project itself. Budgets and totals sum by `book`, so a variant spends the original's budget, also after it was discarded. There is one limit for both: setting it in the variant sets the original's. The original's costs show the variants as rows of their own (`variants` in the usage answer); its chapter rows are only its own chapters. Cache estimates keep using `project`.
- Jobs and activity events carry the variant's name.
- Approvals in a variant create no learned rules, no style examples and no training pairs; learning by hand is refused. After adopting, the chapters belong to the original: style examples are rebuilt (local, free) and training sees them. Learned rules are not derived by themselves, because that calls Claude.
- A variant has its own backups in its own folder. Its archive holds no series folder, only a list of the series entries it sees (`series_entries.json`). The context sync does not transfer projects, so not variants either.
- Restoring a variant keeps it a variant. As a copy it becomes a second variant of the same original. It never takes the place of a book that has variants, its original above all (`backup.variant_over_original`). If the original is missing, a notice says so (`backup.variant_original_missing`) and the link works again once it is imported.
- On a computer whose copy of the series numbered its entries differently, timeline states, relationships, answered questions and appendix texts of a restored variant move to the same entries there, also when the original is imported later; see [backup](backup.md). The series is never written: an entry missing there is copied into the variant's own Bible (`backup.variant_entries_copied`).
- Every restored variant, and every restored book that has variants, continues in a new ID range: an older state would otherwise hand out IDs again that another version already holds.

## Comparing
- From N on, chapter by chapter: outline entries of both versions side by side, chapters only one version has marked as such. On request the texts, and the beta reader reports that already exist. Reading only, no Claude call.
- The chapter number is the only pairing. A version has a chapter if it has an outline entry or a chapter with that number.
- Title and notes of the chapter itself are compared too, because the author changes them there; status and words of each side are shown. The parts that differ are named by the backend (`variants/compare.py`, surrounding whitespace ignored); chapters with the same plan start folded.
- `GET /api/projects/{variant}/variants/comparison` takes the variant's slug, whichever version is open, and answers `variants.original_missing` if the original is not on this device. The Variants tab opens it with `?compare=<variant>`.
- Texts (current version, one chapter at a time) and reports come from the existing routes of each project. Texts stand side by side unmarked; the prose diff is run only when the author asks for it. A missing report is a normal state.

## Discarding
- After a confirmation and a backup of the variant (`pre-discard`), its folder is deleted. Refused while one of its jobs or the steps after an approval run. The original and the series are not touched; the backup stays in the backup folder.
- `POST /api/projects/{variant}/variants/discard`, `variants/discard.py`. Only a project with `variant_of` can be deleted this way.
- If the backup fails, nothing is deleted; the same if the state of a job cannot be read, or if the backup folder lies inside the variant's folder. The backup prunes no older ones.
- The folder is moved to the staging area in one step and deleted there. If a file is still open (Windows), the variant stays whole (`variants.in_use`).
- A chapter being written counts as running work. Jobs and approvals of the original do not matter, and the original may be missing.
- The answer names the backup's path, which the Variants tab shows. After discarding the open variant the author lands on the Variants tab of the original, or on the project list if the original is missing.
- The backup can be imported like any other and becomes the same variant again.

## Adopting
Preview first: chapters to be replaced, words lost, what changed in the original since the branch, series entries that came from replaced chapters, an existing translation. Refused while a job or the steps after an approval run in either project, or an editor import is pending in one of them (`variants.editor_import_pending`; one in the variant would be lost with it).

After the confirmation both projects are backed up (`pre-adopt`, never pruned by this step); if a backup fails, nothing is changed. The new state is built in a staging copy and moved into place, so a crash leaves the original intact.

| Data | Result in the original |
|---|---|
| Chapters, versions, outline entries, timeline, states, relationships, questions, craft reviews, content ratings, beta reactions and recaps from N on | from the variant |
| Findings (`chapter_issues` with their fixes) | those that involve a chapter from N on come from the variant |
| Plot threads, setups | the variant's; what the original added or changed for chapters before N stays, see below |
| Story Bible with voice profiles | merged per entry: the side that changed it since the branch, the variant if both did; entries the original added from N on are dropped and listed |
| Entries the original moved to the series meanwhile | the variant's copy joins the series entry, its references get the negative ID |
| Appendix texts, audiobook lexicon, beta personas, ignored findings, rejected names | merged, the variant wins |
| Book review, beta report | the variant's, otherwise removed: they describe the replaced version |
| Chapters before N, project settings, dictionary, marketing, script | the original's |
| Exported files | removed from `chapters/` and written again from N on; `export/` stays |

In a series, confirmed entries of the adopted chapters are then promoted as after an approval. Series entries of replaced chapters stay, because later volumes may use them; the result lists them. A translation stays as it is and is named in a notice. Finally the variant's folder is deleted.

### How it works
- `GET /api/projects/{variant}/variants/adoption` is the preview, `POST .../variants/adopt` does it. `variants/adopt.py` holds the steps, `combine.py` the table above, `merge.py` the rows both versions may have changed.
- The preview is refused for the same reasons as adopting, before any backup.
- **What changed since the branch** is told by `updated_at` and `created_at` of a row against `branched_at`; deleting a row counts as changing it.
- **Chapters before N** must all be approved in the original (`variants.shared_open`), as when branching: a deleted one would leave a gap, an open one would lie before approved chapters. Unlike for an update, a chapter that was only reopened counts too.
- **Shared chapters the original changed** and the variant never took over are no obstacle, the original's stay. The preview names them, because the variant's chapters were written on the older state.
- **Outline entries before N** that only the variant has fill the gap in the original's outline; without them its later entries would have no place in the numbering. The planned number of chapters is the variant's.
- **Plot threads:** if the original changed a thread since the branch, its events before N are the original's and those from N on the variant's; the status is what these events say. If the author set another one by hand in the variant (or before the branch), it stays, unless the original's chapters before N add an event that goes further. A status set by hand in the original after the branch, without an event, is not taken over: it may belong to the replaced turn. Title, description and planned chapters are always the variant's. A thread the original added stays if it has an event or its planned opening before N, without its later events; a status set by hand stays with it. A thread deleted in the variant stays deleted.
- **Setups:** one planted before N that only the original changed, or that it added, is the original's; if it was paid off from N on, it is open again.
- **Story Bible:** an entry the original added stays unless its first chapter is N or later and no chapter before N uses it. An entry the original deleted comes back if the variant changed it or its chapters from N on use it. An entry removed in the variant goes. Every confirmed entry the original loses is listed. The same name and type added in both versions is one entry, the variant's; a name used for something else gets a number ("Tower (2)").
- **Entries moved to the series** are recognized by name and type. The series entry is not changed; if the author changed the variant's copy, the entry is listed.
- **Appendix, lexicon:** own texts and exclusions of both, the variant's text for the same entry; the settings, the narrator and the text "Previously" are the original's unless empty. **Beta personas** follow the same rule as Bible entries.
- **Also removed:** autopilot runs of chapters from N on and a finished editor import, which describe replaced texts.
- **Exported files** of the adopted chapters are the variant's own, copied in the staging area: they are part of the same step.
- **Style examples** are rebuilt in the background after the answer.
- Afterwards the original continues in a new ID range, so neither a variant that could not be deleted nor one restored from its backup hands out the same IDs.
- **Other variants** are not touched. If they branch later than N, the adopted chapters before their branch show up as changed in the original and can be taken over like any change; as long as some are not approved, updating and adopting those variants waits.

### Errors
| When | Result |
|---|---|
| A backup fails, or its folder lies inside one of the projects | nothing is changed |
| Merging fails | the staging copy is deleted, both versions are as before |
| The steps after an approval still run | refused (`variants.follow_up_running`), nothing is backed up yet |
| One of the two backups was deleted meanwhile | nothing is changed (`variants.backup_gone`) |
| One of the versions was edited meanwhile | refused (`variants.changed_meanwhile`): the edit would be lost and is in no backup |
| The original's folder cannot be replaced (a file is open) | it is put back (`variants.original_in_use`) |
| BookForge is stopped during the replacement | the next start puts the original back (`recover` in `backup/swap.py`) |
| An entry cannot join the series | the adoption stands, the result lists the entry |
| The variant cannot be deleted, or BookForge is stopped before | the adoption stands; the variant remains and can be discarded, or adopted again with the same result |
