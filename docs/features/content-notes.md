# Content notes and age recommendation

Spec for the content notes card on the page "Book info". Status and decisions: [roadmap](../roadmap/index.md).

## Rating
- Only on the author's request: the button "Rate N chapters" starts a server job (`content_notes`) that sends one Batch API request per chapter with text whose rating is missing or stale (`ch-<n>`, fast model, profile `content_notes`, cost action `content_notes` with an estimate before the start). Nothing runs after approval, in the autopilot or on export.
- Claude rates nine categories from 0 (none) to 3 (strong): violence, sexual, language, substances, self_harm, abuse, death, horror, discrimination, and names at most five short spoiler-free notes for levels of 2 or more. Levels are clamped to 0..3; missing categories count as 0.
- A rating keeps the content hash of the text it was made for; a changed chapter shows "outdated" and is sent again on the next run. A result whose chapter changed while the batch ran is dropped. Cancelled or interrupted runs pick up the same batch (`review_batch.answers`, phase `_content_notes`), and so does the next run if Claude refused chapters or the budget was used up. A refused chapter is asked again on the review model, because Haiku has no fallback ([refused parts](costs.md#refused-parts-of-a-batch)).

## Age recommendation (local)
- The highest level per category over all rated chapters gives a minimum age from a fixed table (`content_notes/rating.py`), loosely following the German youth protection steps 0, 6, 12, 16, 18, and the categories that set it. It is shown as a recommendation, not an official rating.
- Children's and YA projects (genre or mixed-in genre `youth` with subgenre children 6+, middle grade 9+, young adult 13+) get a warning when the recommendation is above the target readers' age.
- The KDP texts tab shows the recommendation next to the listing fields and passes it to the blurb prompt ([KDP listing texts](marketing.md)).

## Export page
- Optional "Content notes" page before the first chapter (before the "Previously" appendix). Its text is the author's own, else "This book contains: …" built from the categories rated 2 or more, in the book language (`prompts/<lang>/content_notes.yaml`).

## Storage and API
- `data/projects/<slug>/content_notes.json` (`StoredNotes`: ratings per chapter, export switch, own page text) through `JsonDoc`; saves are serialized.
- `GET`/`PUT /api/projects/{slug}/content-notes`; job `POST /api/projects/{slug}/content-notes/job`, `GET .../job`, `POST .../job/cancel`; listed in the job tray.

## Code map
- `backend/app/content_notes/` (`models.py`, `rating.py`, `service.py`, `call_profiles.py`), router `api/content_notes.py`, job kind in `jobs/runner.py` and `jobs/models.py`, cost action in `costs/estimate.py` and `costs/context.py`; `export/book.py` puts the page into the front matter.
- UI: `ContentNotesCard` in `BookInfoTab`, client `contentNotesApi.ts`, texts `contentNotes.json`.
- Tests: `backend/tests/test_content_notes.py`, offline e2e `frontend/e2e/12-content-notes.spec.ts`.
