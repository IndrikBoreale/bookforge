# Context sync

Spec for M10. Status and decisions: [roadmap](../roadmap/index.md). User guide (setting up the sync repository): [sync.md](../sync.md).

## M10 Context sync
- Learned rules, own texts (including approved chapters) and style templates are additionally stored in a private Git repository and kept in sync across all devices.
- Pull on start, upload via button. Merging happens in the database; per entry the newer change wins, deletions are transferred as tombstones.
- Style templates make a project's style profile reusable for new projects. Sources are resolved via sync ID or text fingerprint.
