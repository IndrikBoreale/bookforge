# Project backup and restore

Spec for M14. Status and decisions: [roadmap](../roadmap/index.md). User guide: [sync.md](../sync.md#moving-projects-to-another-device).

## M14 Project backup and restore
- Problem: the context sync (M10) deliberately leaves projects on one device. M14 makes a whole project portable and recoverable.
- Archive: one `.bookforge.zip` with `manifest.json` (format `bookforge-project`, `format_version`, app version, device, statistics, row count per table, style sources, SHA-256 per file) and `project/` (the complete `data/projects/<slug>/` folder; `project.db` as a consistent SQLite backup snapshot). The database is copied as a whole, so chapters with all versions, Story Bible, checks, glossary and translation data, plus tables added by later milestones, are included without extra code. Reference books and model weights live outside the project folder and are never included.
- Import as a new project, or replace an existing one after confirmation (a `pre-restore` backup of the current state is taken first). IDs inside the project database stay unchanged; remapped are the slug and the style profile's library sources (via sync ID or text fingerprint, like style templates). Missing sources and a missing original of a translation are reported as warnings.
- Checks: archives with a newer `format_version` are rejected, file paths and checksums are verified, the database gets an integrity check and the current schema. Nothing is left behind when an import fails.
- Series (M18): the archive of a volume also contains its series folder (`series.yaml`, snapshot of `series.db` with series Bible, overrides, volume recaps, shared glossary). Imported under its original slug, the volume rejoins its series; a series missing on this device is created from the archive with its full volume list, so volume numbers stay right while the other volumes are imported one by one. An existing series is never overwritten (shared with other volumes, usually newer). Imported under another slug, the book becomes standalone and keeps the series settings.
- Automatic backup after every chapter approval into a configurable folder (e.g. a cloud-synced one), newest N per project are kept. Settings in `data/backup.json`, editable in the project settings.
- UI: import on the start page, export, backup list with restore (replace or as copy) and backup settings in the project's settings tab.
- Code: `backend/app/backup/` (`archive.py` format and restore, `auto.py` automatic backups and settings), API `backend/app/api/backup.py`, UI `ImportCard` (Dashboard) and `BackupCard` (project settings), tests `backend/tests/test_backup.py`.

