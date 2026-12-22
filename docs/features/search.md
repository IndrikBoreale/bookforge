# Book-wide search, replace and rename

Spec for the search tab and the Story Bible rename. Status and decisions: [roadmap](../roadmap/index.md).

## Search and replace
- Searches the current text (latest version) of every chapter. The search text is always taken literally (`re.escape`), never as a regular expression, so no input can slow the server down. Options: whole words only (default on), match case (default off).
- A result lists every hit (up to 500) with about 60 characters of context, grouped by chapter, with the chapter's status; each hit opens the chapter at exactly that place (`?q=` with the offset `at=`; if the text changed since, at the first match).
- Replace works on the chapters ticked in the result (default: all with a hit). The replacement is inserted literally. Every changed chapter gets a new version of kind `replace` with the feedback `old → new`.
- Approved chapters are changed too, but lose their approval like an auto-fix (`unlock_for_fix`) and have to be checked and approved again. The UI names them before the confirmation.
- Chapters with a running generation are refused with `chapter.busy` (`chapter_guard`); nothing is changed then.
- Runs locally: no Claude call, no cost.

## Rename a Story Bible entry
- "Rename" on a Bible entry sets the new name (name conflicts are checked first, before any text changes) and optionally keeps the old name as an alias. Other aliases stay.
- The old name is replaced as a whole word, case-sensitive, with a German genitive ending (`Maras`, `Mara's`, `Hans'`) that follows the new name (`s`, or only an apostrophe after s, ß, x, z or ce; an apostrophe-s stays), in every chapter text (as for replace, approved chapters lose their approval) and in the book data: chapter titles, notes, scene plans and summaries, outline entries, plot threads and their events, setups, the timeline (time, duration, events), character states and the descriptions and attributes of all Bible entries. JSON columns are walked so only string values change. Texts stored elsewhere change too (`own_texts.py`): the author's appendix lines and "Previously", the content notes page, the KDP texts, the script timeline and the project description.
- Not changed: aliases, acknowledgements, about the author and the author bio (they name real people), the script, the library, other projects of a series, the series Bible and translation glossaries.

## Learning
- Version kind `replace` counts like a passage rewrite in `chapters/history.py`: the mechanical change is never learned as the author's correction (M7, M8), and its feedback note is ignored by learning.

## Code map
- `backend/app/search/` (`models.py`, `service.py`, `own_texts.py`), router `backend/app/api/search.py`: `POST /api/projects/{slug}/search`, `POST /api/projects/{slug}/search/replace`, `POST /api/projects/{slug}/bible/{id}/rename`.
- UI: `SearchTab` (tab **Search**, group Write, palette action "Search the book"), `RenameEntityForm` in `BibleTab`; texts `search.json`; client `searchApi.ts`.
- Tests: `backend/tests/test_search.py`.
