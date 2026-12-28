# Audiobook preparation

Spec for the pronunciation lexicon and the recording script on the Export page. Status and decisions: [roadmap](../roadmap/index.md).

## Lexicon
- `data/projects/<slug>/audiobook.json`: entries with `term` (one word as written), `spoken` (spelled the way it sounds) and `ipa` (without slashes), plus an optional `narrator` for the announcements. One entry per word rather than per Story Bible entry: a text mostly uses parts of a name ("Mara", "Lindqvists"), and words outside the Bible can be listed too.
- The author edits the whole list and saves it (`PUT`).

## Suggestions, only on request
- `POST .../suggest` returns new entries and saves nothing. Candidates are the words of names and aliases of confirmed Bible entries (project and series) that the approved chapters use and the lexicon does not have.
- Words that another volume of the series already has are taken from its lexicon. Volumes that are not on this computer are left out (#496); one that cannot be read is an error. Only for the rest, one Claude call (profile and cost action `audiobook_lexicon`) with the names, not the text; Claude leaves out words everybody pronounces correctly. Entries for other words are dropped. No candidate: `audiobook.nothing_new`, without a call.

## Recording script
- `POST .../export/{ssml|text}`: a ZIP of the approved chapters, built locally by `app/audiobook/script.py`: opening announcement (title, subtitle, author, narrator), one file per chapter starting with its heading, closing announcement, and the pronunciation list as text. Front and back matter of the e-book are left out.
- **SSML 1.0** (`de-DE` or `en-US`): `<p>` per paragraph, a pause after the heading and at `* * *`, `<emphasis>` for italic and bold. Words of the lexicon become `<phoneme alphabet="ipa">`, or `<sub alias>` when only `spoken` is filled in; whole words, case-sensitive, longest first, in German books also with a genitive s. Text is escaped and characters XML does not allow are removed, so every file is well-formed.
- **Text**: paragraphs without Markdown, scene breaks as `* * *`.
- The length is estimated with 155 words a minute.
- BookForge creates no audio itself.

## Code map
- `backend/app/audiobook/` (`models.py`, `service.py`, `script.py`, `call_profiles.py`), prompts and labels `audiobook.yaml`, router `api/audiobook.py`.
- UI: `AudiobookCard` in `ExportTab`, client `audiobookApi.ts`, texts `audiobook.json`.
- Tests: `backend/tests/test_audiobook.py`, offline e2e `frontend/e2e/18-audiobook.spec.ts`.
