# Review an imported book in one step (M34)

Status and decisions: [roadmap](../roadmap/m34-import-review.md). Builds on the book import in [series](series.md).

## Goal
A finished book is imported as a volume so that later volumes, written with BookForge, can build on it. Today that takes a lot of manual work, and part of the knowledge never arrives:
- The import approves every chapter but leaves the Story Bible entries `proposed`. Later volumes see them only after the author confirmed them **and** moved them to the series Bible. The approval of a chapter written in BookForge does both by itself.
- Each chapter yields only new names. A description stays at the entry's first appearance, and duplicates ("Ivo", "Captain Ivo") stay side by side.
- Timeline, character states, relationships and plot threads are not filled. The timeline can only be confirmed chapter by chapter.
- These areas belong to their own volume. Later volumes learn about them only from the recap, which is written from the chapter summaries alone.

**Done when** the author imports a book, waits, opens one page for the whole book, deselects what does not fit and clicks once; the next volume then knows the characters, the places and the state at the end of the book.

**Not a goal:** voice profiles (one call per character, they stay on a click); importing a book without a series; accepting without a look.

**Would be a failure:** wrong or duplicate entries reach later volumes unseen, or entries the author confirmed or edited are lost.

## Approaches
| Approach | Trade-off |
|---|---|
| **A: one review page for the whole book (chosen by the owner)** | One look and one click; nothing reaches the series unseen |
| B: accept everything during the import | No click, but wrong and duplicate entries go into the context of later volumes |
| C: a choice in the import form | Both of the above, but two ways to maintain and explain |

Also decided by the owner: one more Claude call per book merges duplicates and writes the descriptions as of the end of the book; relationships, timeline with states and plot threads are filled too.

## The page
**Review import** (*Import prüfen*, route `import-review`, area Plan) is shown for imported books with something to review. The series page, the note after an import and the overview's list of what is waiting link to it.

- Groups with their number, folded except the first: characters, places, organisations, items, terms, changes to series entries (old and new description), relationships, timeline (one checkbox per chapter), plot threads and setups, "probably minor".
- Everything is selected except "probably minor". Each group has "all" and "none". Name, aliases and description can be edited in place; of a series entry only the description.
- A merged entry names the proposals it was made of and can be taken apart and merged again. If the author decided about one of them before they were merged, they stay apart until the author merges them again: the decision was not about the whole entry.
- One button accepts the selection and says how many entries it holds. What is deselected is rejected; the page says so before the click.
- A book imported earlier works too, with the proposals it has. "Analyse the book completely" adds the merge and the missing areas, only on a click, because it costs money. It is offered while there is no result, or the last run failed ("Try again"), and something is left to analyse. It is refused while an imported chapter is not approved.

## Accepting
1. Refused while the import is running.
2. The automatic project backup runs first.
3. Edits and merges are applied and the selection is confirmed. Deselected Bible entries are deleted and their names remembered as rejected (`delete_entity` with `remember_rejection`); other deselected proposals are deleted.
4. Confirmed entries move to the series Bible (`promote_all`).
   - If the series already has an entry with that name, the new description becomes its description from this volume on (`set_override`). The answer names these entries.
   - A series entry that begins only with a later volume begins with this one from then on. Its own description applies here, and the later volume keeps the description and attributes it had (as an override of its own). A voice profile applies to the whole series.
   - The series notes which volumes had an entry of their own for it (`entity_holders` in `series.db`). If the volumes are put in another order afterwards, which is usual after an import, such a volume keeps the entry, also ahead of the book it began with, and the first of them and that book see what they saw (`series/beginning.py`). The note comes back with a volume restored from a backup, and goes for the volumes before it if the author sets **From volume** higher.
   - If an alias clashes, the entry stays in the volume, and the answer names it. So does one whose name belongs to an entry of another type, or that would overwrite something: a description the author wrote for this volume (also the entry's own one if it begins here), a voice profile, or data the volume stores for both entries (e.g. two states in one chapter).

5. New descriptions of series entries apply from this volume on (`into_series.describe_anew`), after everything else, so the volume's own entries go first. Only entries nobody described for this volume qualify: an entry that begins with this volume, or has a description of its own here, is neither sent to Claude nor changed. If the volume sees another text than Claude did (edited, or the volumes were reordered), the change is dropped. The volume is noted in `entity_holders`, so after a reordering it and the book the entry began with see what they saw. An entry of its own that stayed in the volume under the same name stays apart from it when a plot variant is adopted (`joined` in `series/beginning.py`).

The page also sends when the analysis it shows was made (`analysed_at`). If there is a newer one, nothing is accepted (`book_import.analysis_changed`). With `read_at`, when it was loaded, a deselected proposal that was changed since is kept and named: "probably minor" is deselected by Claude, not by the author. Accepting and starting an import or an analysis exclude each other.

Accepting can be repeated: what is gone or already confirmed is skipped, so a second click finishes an interrupted run. Only proposals are edited or deleted, never what the author confirmed; confirmed entries of the volume move to the series as well. The page sends the selected and the deselected entries, so a proposal it did not show stays one, and only the changed fields, so a change made in the Story Bible meanwhile is kept. If an edited or deselected entry was confirmed or removed elsewhere meanwhile, the page names it.

## Merging (Claude)
- Runs after the last chapter: one structured call, profile `import_consolidate` (role `review`, effort `medium`). It reads the open proposals with their IDs, the series entries the volume sees and all chapter summaries.
- An entry of the answer takes about 120 tokens, and thinking counts towards the ceiling of 64,000. A call therefore takes at most 200 proposals. A longer book is split by type, as duplicates have the same type; a single type with more is shown to each of its calls as a whole, and each answers for its share, so duplicates across the shares are still found. The calls share the chapter summaries through the prompt cache. The answer is streamed, so no timeout applies to its length.
- Answer per entry: source IDs, name, description as of the end of the book (empty: what the entries say stays), minor or not; also new descriptions for series entries that changed in this book. It has no aliases: every name and alias of the sources stays, so none is lost and the answer is shorter.
- Checked in code: only known IDs, each at most once, one type and at most one voice profile per entry, the name only from the sources. An entry Claude leaves out stays as it is and selected.
- The result is `import_review.json` in the project folder. It names series entries by name, not by ID, so a restored backup needs no mapping. A plot variant does not copy it. The Bible does not change before the author accepts.
- Each proposal is noted with the time of its last change. One that was edited, confirmed or deleted since is no longer part of the suggestion: an edited one stands on its own with the author's text, and the rest stays merged. If that happens while the page is open, the page names it after accepting.
- When a duplicate is merged, everything stored for it follows to the entry that stays. A plain `remap` is not enough: `entity_states` allows one row per chapter and entry, so two states of one chapter are joined field by field. What the author confirmed wins over a proposal, which then only fills empty fields. A relationship of an entry with itself is dropped, and of two of one pair in one chapter one stays (a confirmed one first) with both labels; two confirmed ones of different kinds both stay for the author to decide. Two texts in the appendix are joined. In a translation the second English name becomes an alias, and the two entries of its Story Bible become one. All in one transaction of `project.db` (`merging.py`); `appendix.json` and the glossary are changed within it and give the same result if it is repeated.
- If the call fails, the import still counts as done; the page shows the proposals unmerged, or the result of an earlier run, and offers "Try again". Answers a longer book already got are kept and not paid again. A file that cannot be read counts as a failed run.
- The run on a click is the server job `book_import` too, so it and an import exclude each other. Both book it to the project with the action `import_consolidate`; `costs/estimate.py` knows it, and a used-up budget is asked about before it starts.
- Not in a plot variant: its original has the same proposals, and adopting the variant could not follow a merge. If the original merges two entries after the branch, adopting brings back the variant's own one as a proposal with a number ("Ivo (2)"), as after merging them by hand; nothing is lost.
- A proposal that means an entry the series has under another name is not merged into it; it is listed as an entry of its own.

## Filling the other areas
- For each chapter the import uses the shared call of the approval (`generation/approval.py`) instead of the summary call. Its one answer holds the summary, the timeline with states, the relationships and the plot tracking. After the chapter is approved, the timeline, relations and tracking features store their share as proposals. The learning hooks stay out, as before.
- Analysed chapters are recorded. So "Resume" also catches a chapter that was approved but not analysed when the run stopped, and "Analyse the book completely" adds to older imports without approving their chapters again.
- The recap of a volume also gets the states at the end of the book, the current relationships and the open threads. This is how these areas reach later volumes.

## Tests that decide
- Import volume 1, accept, start volume 2: its system prompt holds the accepted entries and the recap, whose prompt had the state at the end of volume 1.
- Accept twice; accept after an interrupted run; a name the series already has; merging two entries with states in the same chapter; unknown or repeated IDs in Claude's answer; a failed merge call; a book imported before this feature.

## Code map
- Backend `book_import/`: `review.py` (page and accepting), `into_series.py` (the way into the series Bible, names it already has, new descriptions), `consolidate.py` (Claude's call and its checks), `analysis.py` (`import_review.json` and what of it still holds), `merging.py` (what is stored for a merged entry), `review_models.py`; prompts `book_import.yaml`; routes in `api/book_import.py`.
- UI: `ImportReviewTab`, `ImportReviewEntry`, `ImportReviewAnalysis` (the offer to analyse), `useImportReview` (the author's decisions), texts `bookImport.json`; the links are in `ImportProgress`, `SeriesImportForm` and `OverviewLists`.
- Tests: `test_import_review`, `test_import_review_series`, `test_import_merge`, `test_import_merge_accept`, `test_import_merge_series` (helpers in `tests/helpers/import_review.py`), e2e `41-import-review`.

## Slices
A slice starts from `main` once everything in "Depends on" is merged. Slices 1 to 3 delete or rewrite data, so each needs the independent review of the `multi-pr` skill.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 0 | Spec | this file, roadmap file | – | claude/import-review-0-spec |
| 1 | Review page and accepting | page with the Bible groups, editing, routes `GET .../import/review` and `POST .../import/review/apply`, series conflicts, links from series page, import note and overview (~500 LoC) | 0 | claude/import-review-1-page |
| 2 | Merging | `book_import/consolidate.py`, prompts, `import_review.json`, merging entries with what is stored for them, groups "changes to series entries" and "probably minor", "Analyse the book completely" with the merge only (~550 LoC) | 1 | claude/import-review-2-merge |
| 3 | Other areas | shared approval call in the import, record of analysed chapters, recap with the end state, groups for relationships, timeline and threads, catching up on older imports (~600 LoC) | 2 | claude/import-review-3-areas |

`series/bible.py` and `overview/service.py` are close to the 15 KB limit: new logic goes into modules of its own under `book_import/`.
