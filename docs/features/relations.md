# Relationships and places

Spec for the relationship graph and the list of places in the Timeline tab. Status and decisions: [roadmap](../roadmap/index.md).

## Relationships
- An entry (table `relations` in `project.db`) says how two characters stand to each other from a chapter on: `kind` (family, love, friendship, alliance, work, rivalry, enmity, other, ended), a short `label` and `chapter`. At most one entry per pair and chapter, whichever character comes first (`relations.exists`).
- The state at the end of chapter N is, per pair, the latest confirmed entry up to N; `ended` draws no line. A change is a new entry, so the history stays.
- Characters come from the project's and the series Bible (series entries have negative IDs). Entries follow a character into the series Bible and back (`store.remap`); when a book joins a series, entries left over from a former series are deleted; entries of deleted characters are hidden; a rename also changes names in labels. Each volume keeps its own relationships.
- The graph is information for the author. It does not go into prompts; there the character states of the timeline already carry relationships.

## Proposals
- After each approval: a share of the approval's one Claude call ([chapters](chapters.md), `generation/approval.py`), so no call of its own. It gets the characters and the known relationships and returns only new or changed ones. It is left out for translations and while the Bible has fewer than two characters. Only if the shared call has no usable answer, the hook asks on its own (profile `relations_chapter`). Either answer is stored only while the chapter is still approved with the text Claude read (`chapters/reading.py`).
- For a written book: `POST .../relations/suggest`, one call over the summaries of the approved chapters (profile and cost action `relations_book`), only on a click. Entries carry the chapter where a relationship first shows or changes. The answer is stored in one transaction and only for chapters that still exist with the text they had before the call: chapters deleted, rewritten or added meanwhile are left out and keep the proposals they have by then (#456).
- Both store proposals. A run replaces the open proposals of its chapter, or all of them for the whole book, and skips what says nothing new about a pair. Confirmed entries are never changed. Deleting a chapter removes its proposals; a confirmed relationship that starts in it stays, like a confirmed Bible entry.

## Graph
- Plain SVG without a library (`RelationGraph.tsx`, geometry in `relationLayout.ts`). The characters of all confirmed relationships sit on a ring, ordered so that connected ones are neighbours where possible; the order does not depend on the chapter, so nobody moves while stepping through the book.
- Three groups carry the colour: close or allied (blue), in conflict (orange, dashed), work and other (grey). The kind is written at the line when a character is selected, in the tooltip and in the list below, so colour is never the only sign.
- A character can be selected by click or keyboard; everything not connected to them fades.

## Places
- Every confirmed place of the project's and the series Bible with the chapters whose current text names it (name or alias, German genitive included, as in the story matrix) and how often. In the order the book reaches them, places it never names last. Computed on every load, no Claude call.

## API and code map
- `GET/POST /api/projects/{slug}/relations`, `PATCH/DELETE .../{id}`, `POST .../suggest`; `GET` returns chapters, characters, relations and places.
- `backend/app/relations/` (`models.py`, `store.py`, `service.py`, `call_profiles.py`), prompts `relations.yaml`, router `api/relations.py`.
- UI: `RelationsCard`, `RelationGraph`, `PlacesCard` in `TimelineTab`; client `relationsApi.ts`, texts `relations.json`, styles `relations.css`.
- Tests: `backend/tests/test_relations.py`, offline e2e `frontend/e2e/17-relations.spec.ts`.
