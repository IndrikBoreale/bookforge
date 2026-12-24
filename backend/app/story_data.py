"""Which tables of `project.db` belong to chapters and which point to Story Bible entries.

Every table is listed here. Variants (`app/variants`) and backups (`app/backup/series_ids.py`)
read these lists; `tests/test_story_data.py` compares them with the real tables and with what is
left after a chapter is deleted or an entry gets another ID. A feature still cleans up its own
tables: `@on_chapter_deleted` hooks, and `remap` and `forget_series` for entries.

A place is a column, or where in a JSON column the number is: `events[].chapter` in each item of
a list, `items{}.passages` in each value of an object, a last `{}` the keys of an object.

Files hold such data too, outside this list: `appendix.json` (entries), `content_notes.json`,
`editor_import.json`, `chapters/`, `craft/` and `autopilot/` (chapters)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class StoryTable:
    # The whole row belongs to the chapter in this column and goes with it
    row: str = ""
    # Further places with chapter numbers. A deleted chapter must not be left there ...
    chapters: tuple[str, ...] = ()
    # ... nor in `row`, unless this says why it may be
    stays: str = ""
    # Chapters of the plan: the outline keeps its place for a deleted chapter
    planned: tuple[str, ...] = ()
    # Places with IDs of Story Bible entries; those of a series entry are negative
    entries: tuple[str, ...] = ()
    # Jobs, reports and events of one version of the book: a variant starts without them, and
    # what they say about a deleted chapter stays as history
    history: bool = False
    # Why nothing here depends on a chapter or an entry
    neither: str = ""
    # JSON columns without chapter numbers and entry IDs
    json: tuple[str, ...] = ()


TABLES = {
    "activity_events": StoryTable(history=True, chapters=("chapter",), json=("params",)),
    "autofix_jobs": StoryTable(
        history=True,
        chapters=("items{}.passages[].chapter", "items{}.bases{}"),
        json=("states", "errors", "counts"),  # by finding
    ),
    "beta_jobs": StoryTable(
        history=True,
        chapters=("chapters[]", "states{}", "errors{}", "hashes{}{}"),
        json=("personas", "counts"),
    ),
    "beta_personas": StoryTable(
        neither="The test readers read the whole book.", json=("focus", "pet_peeves")
    ),
    "beta_reactions": StoryTable(row="chapter", json=("data",)),
    "beta_recaps": StoryTable(row="chapter"),
    # The report names chapters in many more places
    "book_reports": StoryTable(history=True, chapters=("data.chapters[]",)),
    "chapter_issues": StoryTable(
        chapters=("chapters[]", "quotes[].chapter", "fixed_chapter"), json=("options",)
    ),
    "chapter_questions": StoryTable(row="chapter", entries=("entity_id",), json=("options",)),
    "chapter_timeline": StoryTable(row="chapter", json=("events",)),
    "chapter_versions": StoryTable(row="chapter"),
    "chapters": StoryTable(row="number"),
    "entities": StoryTable(
        chapters=("first_chapter",),
        stays="Only the chapter's proposals go; the author confirmed the other entries.",
        json=("aliases", "attributes", "voice"),
    ),
    "entity_states": StoryTable(row="chapter", entries=("entity_id",)),
    # Of a translation: entries of the original, and of its own Bible. See
    # `app/series/glossary.py` and `app/backup/glossary_ids.py`.
    "glossary": StoryTable(
        entries=("source_id", "target_entity_id"), json=("source_aliases", "aliases")
    ),
    "ignored_issues": StoryTable(neither="A key made from the rule and the text it found."),
    "issue_fixes": StoryTable(
        chapters=("passages[].chapter", "bases{}", "verification.new_problems[].chapter"),
        stays="Decided proposals of a finding that is still about other chapters are history.",
        json=("edits",),
    ),
    "marketing": StoryTable(
        chapters=("data.excerpt_chapter",),
        stays="The excerpt is the author's own copy; the number says where it is from.",
    ),
    "outline_entries": StoryTable(planned=("number",)),
    "outline_meta": StoryTable(neither="Number of chapters wanted and when the outline changed."),
    "plot_threads": StoryTable(
        chapters=("events[].chapter",),
        planned=("planned_open_chapter", "planned_resolve_chapter"),
    ),
    "rejected_names": StoryTable(neither="Names of proposals that never became an entry."),
    "relations": StoryTable(
        row="chapter",
        stays="Only the chapter's proposals go; the author confirmed the other relationships.",
        entries=("a_id", "b_id"),
    ),
    "schema_migrations": StoryTable(neither="The migrations this database has."),
    "setups": StoryTable(
        chapters=("resolved_chapter",), planned=("planted_chapter", "payoff_chapter")
    ),
    # A recap covers every chapter up to its own
    "story_recaps": StoryTable(row="through"),
    "translation_jobs": StoryTable(
        history=True, chapters=("chapters{}", "results{}"), json=("counts",)
    ),
}

# Table -> column of the chapter its rows belong to
ROWS = {name: table.row for name, table in TABLES.items() if table.row}
# Table -> columns with IDs of entries
ENTRIES = {name: table.entries for name, table in TABLES.items() if table.entries}
