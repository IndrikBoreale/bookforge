# Appendices: characters, places, glossary, "Previously"

Spec for the appendices of the exported book. Status and decisions: [roadmap](../roadmap/index.md).

## Content
- Three back-matter appendices, each switched on separately and off by default: **characters** (Bible type character), **places** (place) and **glossary** (organization, item, term). They come after the last chapter, before a blurb placed at the back, acknowledgements and about the author.
- **Previously** (front matter, after the copyright page and a front blurb, before chapter 1): only for series volumes from volume 2 on.
- Entries are the confirmed entries of the project's Story Bible and of the series Bible as the volume sees it (series entries have negative IDs; a project entry wins over a series entry with the same name) whose name or an alias occurs as a whole word in an approved chapter. Sorted by name.
- Each entry is rendered as `**Name** – text`; the text is the Bible description unless the author wrote an own text. The author can leave out single entries. An appendix without entries is left out.
- "Previously" uses the author's own text, else the earlier volumes' summaries (series recap, M18) as one bold heading plus text per volume.

## Claude, only on request
- The button "Write spoiler-free with Claude" sends one structured call (profile `appendix`, cost action `appendix`) with the included entries (name, type, current text) and, for a sequel, the earlier volumes' summaries. Claude answers one spoiler-free line per entry ID and a reader-facing "Previously" text; unknown or excluded IDs are ignored. The result is stored as own texts and stays editable.
- Nothing else calls Claude: reading the appendix, changing settings and exporting run locally.

## Storage and API
- `data/projects/<slug>/appendix.json` (`StoredAppendix`: settings, own texts per entry ID, excluded IDs, own "Previously" text), through `JsonDoc`.
- `GET /api/projects/{slug}/appendix`, `PUT` (settings, entries with `text` (null = back to the Bible text) and `include`, `previously`), `POST /api/projects/{slug}/appendix/generate`.

## Code map
- `backend/app/appendix/` (`models.py`, `service.py`, `call_profiles.py`), prompts `app/prompts/<lang>/appendix.yaml`, router `api/appendix.py`; export headings in `prompts/<lang>/export.yaml`; `export/book.py` renders `BookData.front_matter`/`back_matter` in DOCX, Markdown and EPUB.
- UI: `AppendixCard` in `BookTab` (above the export card), client `appendixApi.ts`, texts `appendix.json`.
- Tests: `backend/tests/test_appendix.py`.
