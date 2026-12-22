"""Project archives: one zip with a manifest and the complete project folder.

Layout:
    manifest.json        format, version, project summary, style sources, file checksums
    project/project.yaml project settings, Bible-independent metadata, style profile, genre
    project/project.db   consistent snapshot of the project database (chapters with all
                         versions, Story Bible, checks, glossary, translation jobs, ...)
    project/series_entries.json  only for a plot variant (M31) or the translation of a volume:
                         the series entries its IDs refer to; removed once they are mapped
                         on import
    project/...          every other file of data/projects/<slug>/ (script, chapters, export)
    series/...           only for a volume of a series (M18): the series folder
                         data/series/<slug>/ with series.yaml and a snapshot of series.db

The project database is copied as a whole, so its internal IDs (chapter numbers,
entity IDs, glossary source IDs) stay consistent. Only references to things outside
the project are remapped on import: the project slug and the library items of the
style profile (resolved via sync ID or text fingerprint, like style templates).
Reference books and model weights live outside the project folder and are never
included.

Series: imported with its original slug, a volume rejoins its series. If the series does
not exist on this device, it is created from the archive with its full volume list, so
volume numbers stay right; missing volumes keep their place until they are imported too.
An existing series is never overwritten: it is shared with other volumes and usually
newer. Its entries may have other IDs than in the archive, so what the volume stores for a
series entry (timeline states, relationships, appendix texts) follows the entry to its ID here;
an entry missing here is copied into the volume's own Bible (`app.backup.series_ids`).
Imported under another slug, the project becomes a standalone book that keeps the series
settings it had and the series entries it could see, in its own Bible.
"""

# Split into sub-modules: layout (names, limits), pack (export), unpack (import).
from app.backup.layout import (
    DB_FILE,
    MANIFEST,
    MAX_UNPACKED_BYTES,
    PREFIX,
    SERIES_DB,
    SERIES_FILE,
    SERIES_PREFIX,
    SKIP_SUFFIXES,
    SLUG_RE,
    _staging_root,
)
from app.backup.pack import (
    _db_summary,
    _file_list,
    _folder_entries,
    _series_entries,
    _sha256,
    _snapshot_db,
    _style_sources,
    write_archive,
)
from app.backup.unpack import (
    _attach_series,
    _check_db,
    _extract,
    _manifest,
    _open,
    _prepare_project,
    _prepare_series,
    _read_yaml,
    _remap_sources,
    _safe_member,
    _write_yaml,
    after_restore,
    free_slug,
    inspect,
    read_manifest,
    restore,
)

__all__ = [
    "DB_FILE",
    "MANIFEST",
    "MAX_UNPACKED_BYTES",
    "PREFIX",
    "SERIES_DB",
    "SERIES_FILE",
    "SERIES_PREFIX",
    "SKIP_SUFFIXES",
    "SLUG_RE",
    "_staging_root",
    "_db_summary",
    "_file_list",
    "_folder_entries",
    "_series_entries",
    "_sha256",
    "_snapshot_db",
    "_style_sources",
    "write_archive",
    "_attach_series",
    "_check_db",
    "_extract",
    "_manifest",
    "_open",
    "_prepare_project",
    "_prepare_series",
    "_read_yaml",
    "_remap_sources",
    "_safe_member",
    "_write_yaml",
    "after_restore",
    "free_slug",
    "inspect",
    "read_manifest",
    "restore",
]
