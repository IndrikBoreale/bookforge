"""Every table of `project.db` is declared in `app/story_data.py`, and the features do what is
declared: nothing of a deleted chapter or of an old entry ID is left. The tests run over the
declaration, so a new table is covered as soon as it is declared there."""

import json
import re
import sqlite3
from functools import reduce

import pytest

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.migrations import migrate
from app.projects.db import MIGRATIONS, connect
from app.series import bible as series_bible
from app.story_data import ENTRIES, TABLES
from app.variants import reset, transfer
from tests.helpers.variants import add_rows

HELP = "Declare it in app/story_data.py (what the fields mean is explained there)."

# --- The declaration and the real tables ----------------------------------------------------

# IDs that are not IDs of Story Bible entries
OTHER_IDS = {"batch_id", "issue_id", "job_id", "persona_id", "thread_id"}
CHAPTER_NAME = re.compile(r"chapter|^number$|^through$")


@pytest.fixture(scope="module")
def schema() -> dict[str, list[sqlite3.Row]]:
    """Table -> columns, as the migrations build them."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    migrate(conn, MIGRATIONS)
    names = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    result = {n: conn.execute(f"PRAGMA table_info({n})").fetchall() for (n,) in names}
    conn.close()
    return result


def _column(place: str) -> str:
    return re.split(r"\W", place)[0]


def _chapter_places(name: str) -> list[str]:
    table = TABLES[name]
    return [p for p in (table.row, *table.chapters) if p]


def test_every_table_is_declared(schema):
    assert schema.keys() - TABLES.keys() == set(), f"New table. {HELP}"
    assert TABLES.keys() - schema.keys() == set(), "Declared, but not in project.db"


@pytest.mark.parametrize("name", TABLES)
def test_every_column_is_declared(schema, name):
    table, columns = TABLES[name], {c["name"]: c for c in schema[name]}
    chapters = {_column(p) for p in (*_chapter_places(name), *table.planned)}
    entries, plain_json = {_column(p) for p in table.entries}, set(table.json)
    assert chapters | entries | plain_json <= columns.keys(), "Declared, but not in the table"

    looks_like_chapter = {c for c in columns if CHAPTER_NAME.search(c)}
    assert looks_like_chapter - chapters == set(), f"Looks like chapter numbers. {HELP}"
    ids = {c for c in columns if c.endswith("_id")}
    assert ids - entries - OTHER_IDS == set(), (
        f"Looks like IDs of Story Bible entries. {HELP} Other IDs go into OTHER_IDS here."
    )
    is_json = {c for c, info in columns.items() if (info["dflt_value"] or "")[:2] in ("'[", "'{")}
    assert is_json - chapters - entries - plain_json == set(), (
        f"JSON column: name the places with chapter numbers or entry IDs, or list it in `json`."
        f" {HELP}"
    )
    assert bool(table.neither) != bool(chapters | entries), (
        "Name the chapters or entries, or say in `neither` why there are none"
    )


def test_variants_and_backups_follow_every_entry():
    """They read plain columns, and variants only those in rows of a chapter. The glossary
    belongs to translations, which have no variants, and has `app.backup.glossary_ids`."""
    assert ENTRIES.keys() - transfer.ENTRY_COLUMNS.keys() == {"glossary"}
    assert [p for places in ENTRIES.values() for p in places if _column(p) != p] == []


# --- Test data for every declared table -------------------------------------------------------

# What the models need besides the declared places
VALID = {
    "chapter_issues": lambda n: {"quotes": json.dumps([{"chapter": n, "quote": "x"}])},
    "entities": lambda n: {"type": "character"},
    "glossary": lambda n: {"type": "character"},
    "plot_threads": lambda n: {"events": json.dumps([{"chapter": n, "kind": "opened"}])},
    "relations": lambda n: {"kind": "love", "proposed": 1},
    "setups": lambda n: {"status": "paid_off"},
}


def _steps(place: str) -> list[str]:
    return re.findall(r"\w+|\[\]|\{\}", place)


def _nested(steps: list[str], number: int):
    if not steps:
        return number
    inner = _nested(steps[1:], number)
    if steps[0] == "[]":
        return [inner]
    return {str(number) if steps[0] == "{}" else steps[0]: inner}


def _merge(a: dict, b: dict) -> dict:
    return a | b | {key: _merge(a[key], b[key]) for key in a.keys() & b.keys()}


def _find(steps: list[str], value) -> set[int]:
    """The numbers at a place."""
    if value is None:
        return set()
    if not steps:
        return {value}
    if steps == ["{}"]:
        return {int(key) for key in value if key.lstrip("-").isdigit()}
    if steps[0] == "[]":
        parts = value
    else:
        parts = value.values() if steps[0] == "{}" else [value.get(steps[0])]
    return set().union(*(_find(steps[1:], part) for part in parts))


def _fill(slug: str, names, number: int, entry: int) -> None:
    """One row per table that names chapter `number` and the entry in every declared place."""
    for name in sorted(names, key=lambda n: n != "chapters"):  # versions need their chapter
        places = dict.fromkeys((*_chapter_places(name), *TABLES[name].planned), number)
        places |= dict.fromkeys(TABLES[name].entries, entry)
        data = reduce(_merge, (_nested(_steps(p), value) for p, value in places.items()), {})
        with connect(slug) as conn:
            columns = conn.execute(f"PRAGMA table_info({name})").fetchall()
        needed = [c for c in columns if c["notnull"] and c["dflt_value"] is None]
        row = {c["name"]: number if c["type"] == "INTEGER" else "2026-01-01" for c in needed}
        row |= {k: json.dumps(v) if isinstance(v, dict | list) else v for k, v in data.items()}
        add_rows(slug, name, row | VALID.get(name, lambda n: {})(number))


def _rows(slug: str, name: str) -> list[dict]:
    with connect(slug) as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM {name} ORDER BY rowid")]


def _numbers(slug: str, name: str, place: str) -> set[int]:
    column, *steps = _steps(place)
    values = [row[column] for row in _rows(slug, name)]
    return set().union(*(_find(steps, json.loads(v) if steps and v else v) for v in values))


# --- A chapter is deleted ---------------------------------------------------------------------

CHAPTER_TABLES = [n for n, t in TABLES.items() if t.row or t.chapters or t.planned]
CHAPTER_TABLES.remove("marketing")  # has a single row, which `stays`
# Forgotten today: the plan keeps what the deleted text did. A thread counts as developed or
# resolved, a setup as paid off by a chapter that no longer exists. Remove a line when it is
# fixed.
KNOWN_GAPS = {("plot_threads", "events[].chapter"), ("setups", "resolved_chapter")}


@pytest.fixture
def filled(project) -> str:
    slug = project["slug"]
    for number in (1, 2):
        _fill(slug, CHAPTER_TABLES, number, entry=70 + number)
    places = [(n, p) for n in CHAPTER_TABLES for p in (*_chapter_places(n), *TABLES[n].planned)]
    assert [p for p in places if _numbers(slug, *p) != {1, 2}] == []
    return slug


def _left(slug: str, tables) -> set[tuple[str, str]]:
    return {(n, p) for n in tables for p in _chapter_places(n) if 2 in _numbers(slug, n, p)}


def test_nothing_of_a_deleted_chapter_is_left(client, filled, caplog):
    before = {name: _rows(filled, name) for name in CHAPTER_TABLES}
    assert client.delete(f"/api/projects/{filled}/chapters/2").status_code == 204
    assert caplog.messages == [], "A failing hook is only logged"

    must_go = [n for n in CHAPTER_TABLES if not (TABLES[n].history or TABLES[n].stays)]
    assert _left(filled, must_go) == KNOWN_GAPS, "Left of chapter 2, or a gap that is fixed"
    changed = [n for n, rows in before.items() if rows[0] not in _rows(filled, n)]
    assert changed == [], "Data of chapter 1"


def test_a_variant_starts_without_the_chapters_from_its_branch_on(filled):
    with connect(filled) as conn:
        reset.from_chapter(conn, 2)
    # The plan and the Story Bible are copied whole
    kept = {("chapters", "number"), ("entities", "first_chapter")}
    assert _left(filled, CHAPTER_TABLES) == kept


# --- An entry gets another ID -----------------------------------------------------------------

# The entry of the translation's own Bible, which never joins a series
OWN_ENTRY = ("glossary", "target_entity_id")
ENTRY_PLACES = [(name, place) for name, places in ENTRIES.items() for place in places]


def _fill_entries(client, slug: str, *entries: int):
    """Rows for each entry; the glossary is one of the book's translation. Returns a function
    for the entries at a place."""
    response = client.post(f"/api/projects/{slug}/translations", json={})
    assert response.status_code == 201, response.text
    home = dict.fromkeys(ENTRIES, slug) | {"glossary": response.json()["slug"]}
    for number, entry in enumerate(entries, start=1):
        for name in ENTRIES:
            _fill(home[name], [name], number, entry)

    def found() -> dict[tuple[str, str], set[int]]:
        return {(name, place): _numbers(home[name], name, place) for name, place in ENTRY_PLACES}

    assert found() == dict.fromkeys(ENTRY_PLACES, set(entries))
    return found


def _series(client, slug: str) -> str:
    response = client.post("/api/series", json={"title": "Saga", "from_project": slug})
    assert response.status_code == 201, response.text
    return response.json()["slug"]


def test_everything_follows_an_entry_into_the_series(client, project):
    slug = project["slug"]
    series = _series(client, slug)
    mara, jon = (
        bible.create_entity(slug, EntityCreate(type="character", name=name)).id
        for name in ("Mara", "Jon")
    )
    found = _fill_entries(client, slug, mara, jon)
    new = -series_bible.promote(series, slug, mara).id
    expected = dict.fromkeys(ENTRY_PLACES, {new, jon}) | {OWN_ENTRY: {mara, jon}}
    assert found() == expected


def test_nothing_of_a_former_series_reaches_the_next(client, project):
    found = _fill_entries(client, project["slug"], -1, 7)
    _series(client, project["slug"])
    assert found() == dict.fromkeys(ENTRY_PLACES, {7})
