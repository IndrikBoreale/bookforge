"""Creating a plot variant (M31): what is copied, what starts empty and which IDs it uses."""

import json
import shutil
import sqlite3

import pytest

from app.backup import auto
from app.costs import tracker
from app.migrations import ID_RANGE, id_tables, last_id, migrate
from app.outline import store as outline
from app.outline.models import OutlineEntryInput
from app.projects import store as projects
from app.projects.db import MIGRATIONS
from app.projects.db import connect as project_connect
from app.variants import shared
from tests.helpers import series as series_helpers
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, rows

series = series_helpers.series


def make(client, slug, branch_from=3, title="Mara flieht"):
    response = client.post(
        f"/api/projects/{slug}/variants", json={"title": title, "branch_from": branch_from}
    )
    assert response.status_code == 201, response.text
    return response.json()


def dump(slug: str) -> list[str]:
    with project_connect(slug) as conn:
        return list(conn.iterdump())


def tree(slug: str) -> set[str]:
    root = projects.project_dir(slug)
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def novel(client, project):
    """Four approved chapters, one planned, and rows of every kind before and after chapter 3."""
    slug = project["slug"]
    outline.save_outline(
        slug, [OutlineEntryInput(title=f"Plan {n}", goal=f"Ziel {n}") for n in range(1, 7)]
    )
    write_book(slug, [f"Text {n}." for n in range(1, 5)])
    client.post(f"/api/projects/{slug}/chapters", json={"title": "T5", "brief": "Notiz 5"})
    with project_connect(slug) as conn:
        conn.execute("UPDATE chapters SET beats = '1. Szene', brief = 'Notiz ' || number")
    for table in ("chapter_timeline", "beta_recaps"):
        extra = {"text_hash": "h", "recap": "r"} if table == "beta_recaps" else {}
        add_rows(slug, table, *({"chapter": n, **extra} for n in (2, 3)))
    add_rows(slug, "entity_states", *({"chapter": n, "entity_id": 1} for n in (2, 4)))
    pair = {"a_id": 1, "b_id": 2, "kind": "love"}
    add_rows(slug, "relations", {"chapter": 1, **pair}, {"chapter": 3, **pair})
    add_rows(slug, "chapter_questions", *({"chapter": n, "question": "?"} for n in (2, 3)))
    add_rows(
        slug, "story_recaps", *({"through": n, "fingerprint": "f", "text": "t"} for n in (2, 3))
    )
    issue = {"category": "logic", "severity": "high"}
    issues = add_rows(
        slug,
        "chapter_issues",
        {"chapters": "[1, 2]", **issue},
        {"chapters": "[2, 3]", **issue},
    )
    add_rows(slug, "issue_fixes", *({"issue_id": i, "status": "ready"} for i in issues))
    add_rows(slug, "translation_jobs", {"batch_id": "b", "status": "in_progress", "chapters": "[]"})
    add_rows(slug, "autofix_jobs", {"batch_id": "b", "status": "in_progress"})
    beta = {"status": "in_progress", "phase": "read", "scope": "book", "model": "m"}
    add_rows(slug, "beta_jobs", {"batch_id": "b", **beta})
    add_rows(slug, "book_reports", {"data": "{}"})
    add_rows(slug, "activity_events", {"kind": "chapter_drafted"})
    return slug


def test_keeps_the_shared_part_and_the_plan(client, novel):
    before, files = dump(novel), tree(novel)
    made = make(client, novel)
    slug = made["slug"]
    assert (made["title"], made["variant_of"], made["branch_from"]) == ("Mara flieht", novel, 3)
    assert projects.get_project(slug).branched_at.tzinfo is not None
    # The original is only read
    assert dump(novel) == before and tree(novel) == files

    sql = "SELECT number, title, brief, beats, summary, status FROM chapters ORDER BY number"
    chapters = rows(slug, sql)
    assert chapters[:2] == rows(novel, sql)[:2]
    assert chapters[2:] == [(n, f"T{n}", f"Notiz {n}", "", "", "planned") for n in (3, 4, 5)]
    assert rows(slug, "SELECT chapter, content FROM chapter_versions") == [
        (1, "Text 1."),
        (2, "Text 2."),
    ]
    assert rows(slug, "SELECT * FROM outline_entries") == rows(
        novel, "SELECT * FROM outline_entries"
    )
    for table, column in {
        "chapter_timeline": "chapter",
        "beta_recaps": "chapter",
        "entity_states": "chapter",
        "relations": "chapter",
        "chapter_questions": "chapter",
        "story_recaps": "through",
    }.items():
        assert all(n < 3 for (n,) in rows(slug, f"SELECT {column} FROM {table}")), table
        assert len(rows(slug, f"SELECT 1 FROM {table}")) == 1, table
    assert rows(slug, "SELECT chapters FROM chapter_issues") == [("[1, 2]",)]
    assert len(rows(slug, "SELECT 1 FROM issue_fixes")) == 1


def test_never_copies_jobs_reports_or_runs(client, novel):
    root = projects.project_dir(novel)
    skipped = (
        "jobs/book_review.json",
        "book_review_batch.json",
        "book_review_batch_parts.json",
        "autopilot/chapter-1.json",
        "beta_readers/report.json",
        "editor_import.json",
        "import_source.json",
        "export/buch.docx",
        "craft/chapter-3.json",
    )
    copied = ("autopilot/settings.json", "craft/chapter-1.json", "appendix.json", "script/plot.md")
    for name in (*skipped, *copied):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text("{}", "utf-8")
    rating = {"content_hash": "h", "rated_at": "2026-01-01T00:00:00Z"}
    ratings = {n: {"chapter": n, **rating} for n in (1, 3)}
    (root / "content_notes.json").write_text(json.dumps({"ratings": ratings, "text": "T"}))

    slug = make(client, novel)["slug"]
    names = tree(slug)
    assert names == {
        *copied,
        "project.yaml",
        "project.db",
        "variant.json",
        "content_notes.json",
        "chapters/01-t1.md",
        "chapters/02-t2.md",
    }
    notes = json.loads((projects.project_dir(slug) / "content_notes.json").read_text("utf-8"))
    assert set(notes["ratings"]) == {"1"} and notes["text"] == "T"
    jobs = ("translation_jobs", "autofix_jobs", "beta_jobs", "book_reports", "activity_events")
    for table in jobs:
        assert rows(slug, f"SELECT 1 FROM {table}") == [], table


def test_threads_and_setups_go_back_to_the_plan(client, novel):
    def event(chapter, kind):
        return {"chapter": chapter, "kind": kind, "note": "", "auto": True}

    def thread(title, status, *events, proposed=0):
        data = {"title": title, "status": status, "proposed": proposed}
        return {**data, "events": json.dumps(events)}

    ids = add_rows(
        novel,
        "plot_threads",
        thread("Erbe", "resolved", event(1, "opened"), event(4, "resolved")),
        thread("Orden", "opened", event(3, "opened"), proposed=1),
        thread("Von Hand", "resolved", event(1, "opened")),
        thread("Geplant", "opened", proposed=1),
    )
    add_rows(
        novel,
        "setups",
        {"description": "Lampe", "planted_chapter": 1, "status": "paid_off", "resolved_chapter": 4},
        {"description": "Brief", "planted_chapter": 1, "status": "paid_off", "resolved_chapter": 2},
        {"description": "Aus Text", "planted_chapter": 3, "proposed": 1},
        {"description": "Planung", "planted_chapter": 5, "proposed": 1},
        {"description": "Waise", "planted_chapter": 4, "thread_id": ids[1]},
    )
    slug = make(client, novel)["slug"]
    threads = {t.title: t for t in outline.list_threads(slug)}
    assert set(threads) == {"Erbe", "Von Hand", "Geplant"}
    assert threads["Erbe"].status == "opened" and threads["Erbe"].chapters == [1]
    assert threads["Von Hand"].status == "resolved"  # nothing of it was removed
    setups = {s.description: s for s in outline.list_setups(slug)}
    assert set(setups) == {"Lampe", "Brief", "Planung", "Waise"}
    assert (setups["Lampe"].status, setups["Lampe"].resolved_chapter) == ("planted", None)
    assert (setups["Brief"].status, setups["Brief"].resolved_chapter) == ("paid_off", 2)
    assert setups["Waise"].thread_id is None


def test_threads_and_setups_exactly(client, novel):
    """Row by row, also where deleting a chapter decides otherwise (test_outline_delete.py)."""

    def events(*items):
        return json.dumps([{"chapter": c, "kind": k, "note": "", "auto": True} for c, k in items])

    add_rows(
        novel,
        "plot_threads",
        {"title": "A", "status": "resolved", "events": events((1, "opened"), (4, "developed"))},
        {"title": "B", "status": "opened", "events": events((1, "resolved"), (3, "developed"))},
        {"title": "C", "proposed": 1, "status": "developed", "events": events((3, "developed"))},
        {"title": "D", "status": "resolved", "events": events((3, "opened"), (4, "resolved"))},
        {"title": "E", "proposed": 1, "events": events((2, "opened"), (3, "developed"))},
    )
    paid = {"status": "paid_off", "planted_chapter": 1}
    add_rows(
        novel,
        "setups",
        {"description": "F", **paid, "resolved_chapter": 3},
        {"description": "G", **paid, "status": "dropped", "resolved_chapter": 3},
        {"description": "H", **paid},
        {"description": "I", "planted_chapter": 4, "proposed": 1},
        {"description": "J", "planted_chapter": 4},
        {"description": "K", "planted_chapter": 5, "proposed": 1},
        {"description": "L", "proposed": 1},
    )
    slug = make(client, novel)["slug"]
    threads = "SELECT title, status, events, proposed, updated_at FROM plot_threads"
    assert rows(slug, threads) == [
        ("A", "opened", events((1, "opened")), 0, "2026-01-01"),
        ("B", "resolved", events((1, "resolved")), 0, "2026-01-01"),
        ("D", "opened", "[]", 0, "2026-01-01"),
        ("E", "opened", events((2, "opened")), 1, "2026-01-01"),
    ]
    setups = "SELECT description, status, planted_chapter, resolved_chapter FROM setups"
    assert rows(slug, setups) == [
        ("F", "planted", 1, None),
        ("G", "dropped", 1, 3),
        ("H", "paid_off", 1, None),
        ("J", "planted", 4, None),
        ("K", "planted", 5, None),
        ("L", "planted", None, None),
    ]
    assert rows(slug, "SELECT DISTINCT updated_at FROM setups") == [("2026-01-01",)]


def test_bible_is_whole_without_later_proposals(client, novel):
    entry = {"type": "term"}
    add_rows(
        novel,
        "entities",
        {"name": "Spät", "first_chapter": 4, "status": "confirmed", **entry},
        {"name": "Offen", "first_chapter": 4, "status": "proposed", **entry},
        {"name": "Früh", "first_chapter": 1, "status": "proposed", **entry},
        {"name": "Script", "first_chapter": None, "status": "proposed", **entry},
    )
    slug = make(client, novel)["slug"]
    assert {n for (n,) in rows(slug, "SELECT name FROM entities")} == {"Spät", "Früh", "Script"}


def test_versions_never_share_a_new_id(client, novel):
    first, second = make(client, novel)["slug"], make(client, novel, 1, "Zweite")["slug"]
    versions = (novel, first, second)
    with project_connect(first) as conn:
        tables = id_tables(conn)
        assert {"plot_threads", "chapter_versions", "relations", "entities"} <= set(tables)
        counters = dict(conn.execute("SELECT name, seq FROM sqlite_sequence").fetchall())
        assert set(counters) == set(tables) and len(set(counters.values())) == 1
    new = [add_rows(v, "plot_threads", {"title": "Neu"}, {"title": "Neu"}) for v in versions]
    assert len({i for ids in new for i in ids}) == 6
    assert len({ids[0] // ID_RANGE for ids in new}) == 3
    # Exact in JavaScript for as long as anybody uses this
    assert max(new[2]) < 2**53 / 1000


def test_a_later_table_starts_in_the_variants_range(client, novel):
    slug = make(client, novel)["slug"]
    with project_connect(slug) as conn:
        start = last_id(conn)
    conn = sqlite3.connect(projects.project_dir(slug) / "project.db")
    step = type(MIGRATIONS[0])(
        "209901010000_later", "CREATE TABLE later (id INTEGER PRIMARY KEY AUTOINCREMENT, a TEXT);"
    )
    migrate(conn, [*MIGRATIONS, step])
    assert conn.execute("INSERT INTO later (a) VALUES ('x')").lastrowid == start + 1
    conn.close()


def test_remembers_the_shared_part(client, novel):
    slug = make(client, novel)["slug"]
    stored = shared.store.load(slug).fingerprints
    assert set(stored) == {1, 2} and stored[1] != stored[2]
    with project_connect(novel) as conn:
        assert shared.fingerprints(conn, 3) == stored
        conn.execute("UPDATE outline_entries SET goal = 'Anders' WHERE number = 1")
        conn.execute("UPDATE chapters SET summary = 'Neu' WHERE number = 2")
        changed = shared.fingerprints(conn, 3)
    assert changed[1] != stored[1] and changed[2] == stored[2]


@pytest.mark.parametrize(("branch_from", "status"), [(1, 201), (5, 201), (6, 400), (0, 422)])
def test_branch_needs_approved_chapters_before_it(client, novel, branch_from, status):
    data = {"title": "V", "branch_from": branch_from}
    response = client.post(f"/api/projects/{novel}/variants", json=data)
    assert response.status_code == status
    if status == 400:
        assert response.json()["detail"] == {
            "code": "variants.invalid_branch",
            "params": {"last": 5},
        }


def test_no_variants_of_variants_or_translations(client, novel, project):
    variant = make(client, novel)["slug"]
    other = client.post("/api/projects", json={"title": "Fog", "genre": "fantasy"}).json()["slug"]
    projects.set_translation_of(other, novel)
    for slug, code in ((variant, "no_nesting"), (other, "translation")):
        data = {"title": "V", "branch_from": 1}
        response = client.post(f"/api/projects/{slug}/variants", json=data)
        assert response.json()["detail"]["code"] == f"variants.{code}"


def test_a_failed_copy_leaves_nothing(client, novel, monkeypatch):
    from app.variants import reset

    def fail(*args):
        raise RuntimeError

    monkeypatch.setattr(reset, "from_chapter", fail)
    with pytest.raises(RuntimeError):
        make(client, novel)
    assert [p.slug for p in projects.list_projects(variants=True)] == [novel]


def test_slug_of_a_discarded_variant_is_not_reused(client, novel):
    first = make(client, novel)["slug"]
    ctx = tracker.UsageContext(project=first, chapter=3, action="draft")
    tracker.record("claude-opus-4-8", {"input_tokens": 1000, "output_tokens": 10}, ctx=ctx)
    second = make(client, novel)["slug"]
    auto.create_backup(second)
    shutil.rmtree(projects.project_dir(first))
    shutil.rmtree(projects.project_dir(second))
    assert make(client, novel)["slug"] not in (first, second)


def test_overview_is_the_same_for_every_version(client, novel):
    slug = make(client, novel)["slug"]
    ctx = tracker.UsageContext(project=slug, chapter=3, action="draft")
    cost = tracker.record("claude-opus-4-8", {"input_tokens": 1000, "output_tokens": 10}, ctx=ctx)
    data = client.get(f"/api/projects/{novel}/variants").json()
    assert data == client.get(f"/api/projects/{slug}/variants").json()
    assert (data["original"], data["original_title"]) == (novel, "Die Nebelküste")
    assert data["last_branch"] == 5
    [info] = data["variants"]
    assert (info["chapters"], info["approved"], info["words"]) == (3, 0, 0)
    assert info["cost_usd"] == pytest.approx(cost)
    assert client.get("/api/projects/gibt-es-nicht/variants").status_code == 404
    shutil.rmtree(projects.project_dir(novel))
    assert client.get(f"/api/projects/{slug}/variants").json()["original_title"] is None


def test_variant_of_a_volume_reads_its_series(client, series, novel_volume):
    made = make(client, novel_volume, 2)
    assert (made["series"], made["volume"]) == (series["slug"], 1)
    assert made["naming_rules"] == ["Nordische Namen"] and made["series_overrides"] == []
    # The shared settings are stored too, for the case that the original is missing
    assert projects.stored(made["slug"]).naming_rules == ["Nordische Namen"]


@pytest.fixture
def novel_volume(project, series):
    write_book(project["slug"], ["Eins."])
    return project["slug"]


@pytest.mark.parametrize("backwards", [False, True])
def test_a_restored_copy_follows_its_variant(client, novel, monkeypatch, backwards):
    """Both have the same creation time; the order of the folders must not matter."""
    slug = make(client, novel)["slug"]
    name = auto.create_backup(slug).name
    copy = client.post(f"/api/projects/{slug}/backups/{name}/restore", json={"mode": "copy"})
    found = sorted(projects._all_stored(), key=lambda p: p.slug, reverse=backwards)
    monkeypatch.setattr(projects, "_all_stored", lambda: found)
    slugs = [v.slug for v in projects.variants_of(novel)]
    assert slugs == [slug, copy.json()["project"]["slug"]]
