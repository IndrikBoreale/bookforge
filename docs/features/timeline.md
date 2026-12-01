# Timeline and character state

Spec for M12. Status and decisions: [ROADMAP](../ROADMAP.md).

## M12 Timeline and character state
- Every chapter gets an in-story time anchor (free text, so fantasy and sci-fi calendars work), a duration and key events.
- Per chapter and Story Bible entity, a state snapshot records what changed: location, condition (injuries etc.), knowledge and secrets, possessions, relationships, and magic/tech state. Empty fields mean "unchanged"; the state as of chapter N is the fold over all snapshots up to N.
- After each approval, Claude proposes timeline and state changes in the background. The author confirms, edits or deletes them in the new Timeline tab (re-proposing never overwrites confirmed entries).
- The state as of the previous chapter, the last time anchors and the author's time anchor for the new chapter are part of the chapter context for scene plan and draft.
- Per-chapter check against that state (knowledge, location, travel time, injuries, possessions, timeline), in the chapter view and the Timeline tab.
- Timeline tab: per-chapter view with the merged state at each chapter's end, and a per-entity view of all changes.
- Storage: tables `chapter_timeline` and `entity_states` in `project.db`, created by `backend/app/timeline/store.py`.
