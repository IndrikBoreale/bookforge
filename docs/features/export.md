# Whole-book check and export

Spec for M5. Status and decisions: [roadmap](../roadmap/index.md).

## M5 Whole-book check and export
- Logic and continuity across all chapters (contradictions, open plot threads, characters knowing things they shouldn't), style drift, repetitions.
- Batch option for the logic review (`POST .../book/review/job` with `batch: true`, background job only): the request goes over the Batch API at half the price (`app/book/review_batch.py`); the job polls every 30 seconds and keeps its "continuity" step until the batch ends. The submitted batch is kept in `book_review_batch.json`; a cancelled or interrupted run leaves it, and the next batch review of the same prompt polls it instead of paying twice (a changed text submits a new batch). Estimate action `review_batch`.
- DOCX for Kindle Create: chapter titles as Heading 1, page break before every chapter, clean styles, front matter, no headers/footers, correct quotation marks per language.
- Checks before export: empty chapters, missing titles, open spelling errors.
