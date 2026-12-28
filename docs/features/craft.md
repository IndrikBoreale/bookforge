# Editorial craft review

Spec for M17. Status and decisions: [roadmap](../roadmap/index.md).

## M17 Editorial craft review
- Optional "Editorial" panel in the chapter view, triggered by the author before approval. Nothing runs automatically.
- Computed metrics (`backend/app/craft/metrics.py`, no model calls): dialogue share, sentence and paragraph length, scene breakdown (split at `* * *`), pacing over about ten equal slices of the chapter, estimated point of view per scene (first/third person, viewpoint character from the Story Bible), adverb and filter-word density, repetitions within 40 words and repeated sentence openings.
- Compared with the project's style profile (M2) and the average of the other chapters of the book. Deviations over 25 % are highlighted.
- Every conspicuous passage carries a text offset and is selected in the editor on click, like the M4 check markers.
- Claude's editorial comment (structured JSON): summary, per scene tension 1-10, pacing, goal, conflict and outcome, plus up to 12 findings (tension, show vs. tell, POV slips, pacing, scene goal, dialogue, genre criteria from M9). Each finding quotes a passage, which is anchored in the text tolerant of whitespace and quotation marks.
- The comment comes from the call profile `craft` (role `check`, `BOOKFORGE_MODEL_CHECK`, effort `medium`; [costs](costs.md), "Model and effort per function").
- The last review per chapter is stored in `craft/chapter-<n>.json` in the project folder and marked as outdated when the text changes.
- Findings can be copied individually or all at once into the "rewrite with feedback" field.
- API: `GET /api/projects/{slug}/chapters/{n}/craft` (metrics plus last review), `POST .../craft/review` (Claude).

## Craft reviews of all chapters as a batch (#304)
- On the page "Whole book", one button writes the editorial comment for every chapter with text whose review is missing or stale (`content_hash` differs from the current text). Chapters with a current review are skipped; with none left the start fails with `craft.nothing_to_review`.
- Runs as the server job `craft_reviews` over the Batch API at half the price: one request per chapter with custom ID `ch-<n>`, so the cost is booked per chapter (action `craft_batch`). The request is the same as the single review (`service.review_request`); each answer is stored the same way (`service.store_review`).
- The batch goes through `book/review_batch.answers` with the phase `_craft` (`book_review_batch_craft.json`): a cancelled or restarted run of the same texts goes on with the submitted batch instead of paying twice, and so does the next run if Claude refused chapters or the budget was used up ([refused parts](costs.md#refused-parts-of-a-batch)).
- A failed result is left out and does not stop the others; a chapter whose text changed while the batch ran is not stored. Both stay open for the next run. The finished job's `done` is the number of stored reviews.
- Estimate `craft_batch` from the real prompt sizes, at the batch price.
- API: `POST /api/projects/{slug}/craft/job` (start), `GET` (state, `ServerJob` or null), `POST .../craft/job/cancel`.
- Code: `backend/app/craft/batch.py` (`todo`, `run`, estimator), `jobs/server.py` `start_craft_reviews`, route `api/craft_batch.py`; UI `CraftBatchSection.tsx` in `BookTab`; tests `test_craft_batch.py`, e2e `10-craft-batch.spec.ts`.
