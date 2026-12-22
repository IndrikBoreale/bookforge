# Editor round trip

Spec for importing the Word file a human editor returned with tracked changes and comments. Status and decisions: [roadmap](../roadmap/index.md).

## Import
- Only when the author uploads a file (`POST /api/projects/{slug}/editor-import`, multipart `file`, at most 30 MB); local, no Claude call. The file must come from BookForge's own Word export ("Export for Kindle Create").
- `app/editor_import/docx_changes.py` reads `word/document.xml` (no DTDs, entities or network) twice: before the changes (deleted text kept, inserted text left out) and after them. An inserted paragraph mark ends a paragraph only in the "after" view, a deleted mark only in the "before" view; a joined paragraph takes the style of the later paragraph, empty paragraphs are dropped. Moved text counts as deletion plus insertion; formatting-only changes are ignored. Runs keep bold and italic.
- Chapters are found by their "Heading 1" paragraphs whose first line is the export label ("Kapitel N" / "Chapter N"); other headings end a chapter (front and back matter are ignored).
- A chapter matches when its stored paragraphs (Markdown stripped, typography normalized like the export, whitespace collapsed) equal the "before" paragraphs of the file. Otherwise it is `stale` and none of its changes are placed.
- For a matching chapter, `difflib.SequenceMatcher` over the "before" and "after" paragraphs gives the changes: each replaces stored paragraphs `start`..`end` with new paragraphs, rebuilt as Markdown from the runs (`**bold**`, `*italic*`). Untouched paragraphs keep their exact stored form.
- Every comment becomes an open issue of its chapter: source `editor`, category `editor_comment`, quote = the commented text after the changes, explanation = "author: comment"; a second import of the same comment updates it instead of adding it again (fingerprint). Comments of stale chapters are imported too. The issues show up in the chapter's findings and editor marks (M28) and can be fixed with auto-fix (M20).
- The result is stored in `data/projects/<slug>/editor_import.json`; a new import replaces it.

## Accept
- Per chapter: `POST /api/projects/{slug}/editor-import/chapters/{n}` with the accepted change IDs. The chapter text must still have the hash it had at import time, else it becomes `stale` (`editor.chapter_changed`). Accepted changes are applied in order as one new version of kind `editor` (feedback "Lektorat: <file> (accepted/total)"); an approved chapter loses its approval like an auto-fix. Accepting none closes the chapter as `discarded`.
- Version kind `editor` counts as a human edit: learning (M7) and the fine-tuning dataset (M8) learn from it like from the author's own edits.

## Code map
- `backend/app/editor_import/` (`docx_changes.py`, `service.py`, `models.py`), router `api/editor_import.py`; UI `EditorImportCard` in `BookTab`, client `editorImportApi.ts`, texts `editorImport.json`; tests `backend/tests/test_editor_import.py` with `tests/helpers/docx_edits.py`, offline e2e `frontend/e2e/15-editor-import.spec.ts`.
