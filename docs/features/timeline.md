# Timeline and character state

Spec for M12. Status and decisions: [roadmap](../roadmap/index.md).

## M12 Timeline and character state
- Every chapter gets an in-story time anchor (free text, so fantasy and sci-fi calendars work), a duration and key events.
- Per chapter and Story Bible entity, a state snapshot records what changed: location, condition (injuries etc.), knowledge and secrets, possessions, relationships, and magic/tech state. Empty fields mean "unchanged"; the state as of chapter N is the fold over all snapshots up to N.
- After each approval, Claude proposes timeline and state changes in the background (from the approval's shared call, [chapters](chapters.md); its own call only as fallback), and only while the chapter is still approved with the text Claude read (`chapters/reading.py`). "Create proposal" also works for a draft; its answer is dropped only if the chapter was deleted meanwhile. The author confirms, edits or deletes them in the new Timeline tab (re-proposing never overwrites confirmed entries).
- The state as of the previous chapter, the last time anchors and the author's time anchor for the new chapter are part of the chapter context for scene plan and draft.
- Per-chapter check against that state (knowledge, location, travel time, injuries, possessions, timeline), in the chapter view and the Timeline tab. Call profile `timeline_check` (role `check`, `BOOKFORGE_MODEL_CHECK`, effort `medium`).
- Timeline tab: per-chapter view with the merged state at each chapter's end, and a per-entity view of all changes.
- In a volume of a series the states also cover the series Bible entries the volume sees (`bible.visible_entities`, negative IDs). When an entry moves to the series Bible or back, `timeline.store.remap` gives its states the new ID, so they stay in the timeline, the story matrix, the briefing and the prompts. A state belongs to its volume's book; other volumes do not see it.
- States recorded before this was in place kept the ID of the deleted volume entry. Nothing in the database says which series entry that was, so they are not reconnected; "Create proposal" writes a chapter's states anew.
- Storage: tables `chapter_timeline` and `entity_states` in `project.db`, created by `backend/app/timeline/store.py`.

## Timeline from the script (extends M12)
- The Timeline tab has a "Timeline from the script" section above the per-chapter timeline. Claude orders the script's events chronologically in the story world (time anchor, event, chapter if known, using the outline) and states whether the script has enough time information. If not, the UI says so and shows what is missing.
- The author edits, reorders, adds, deletes and confirms events. A regeneration replaces only proposals; confirmed events keep their text and are placed in Claude's chronology (by index in the prompt, matched by id), any left out are appended.
- Events with a chapter number become proposed time anchors of existing chapters that have no confirmed anchor yet.
- Storage: `data/projects/<slug>/script_timeline.json`, marked as outdated when the script fingerprint changes. Code: `backend/app/timeline/script.py`, API `/api/projects/{slug}/script-timeline` (`GET`, `PUT`, `POST /generate`, `POST /confirm`).
