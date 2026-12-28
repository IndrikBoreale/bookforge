"""Overview (M33): a part of the book that cannot be read. The page still opens with all chapters,
says so, and never claims that something is done."""

import sqlite3

import pytest

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.config import get_settings
from app.overview import service
from app.projects import store as projects
from app.projects.db import connect
from tests.helpers import overview as helper
from tests.helpers.overview import (
    add_chapter,
    add_finding,
    add_outline,
    add_report,
    add_script,
    analyze,
    overview,
)
from tests.helpers.variants import make_variant

slug, translation = helper.slug, helper.translation

TITLE = "Die Nebelküste"
BROKEN = ['{"events": [', '{"events": 3, "fields": 3, "decisions": 3}']


def damage(slug: str, name: str, text: str = BROKEN[0]) -> None:
    (projects.project_dir(slug) / name).write_text(text, "utf-8")


def named(slug: str, name: str) -> dict:
    """The original as the step names it: by its slug if its title cannot be read. Its settings do
    not open then either."""
    opens = name != "project.yaml"
    return {"slug": slug, "title": TITLE if opens else slug, "opens": opens}


def waiting(found: dict) -> dict:
    return {row["kind"]: row["count"] for row in found["waiting"]}


@pytest.fixture
def ready(slug) -> str:
    """Everything is done: the next step is the export."""
    add_chapter(slug)
    add_report(slug, 1)
    return slug


@pytest.mark.parametrize("text", BROKEN)
@pytest.mark.parametrize(
    ("name", "kind"), [("prefill.json", "book_info"), ("script_timeline.json", "timeline")]
)
def test_suggestions_that_cannot_be_read(client, ready, caplog, name, kind, text):
    bible.create_entity(ready, EntityCreate(type="place", name="Skarvik", status="proposed"))
    damage(ready, name, text)
    found = overview(client, ready)
    assert (found["step"]["code"], len(found["chapters"])) == ("export", 1)
    assert waiting(found) == {"bible": 1, kind: None}  # The others are still counted
    assert ready in caplog.text and "Traceback" in caplog.text


@pytest.mark.parametrize("text", BROKEN)
def test_a_script_review_that_cannot_be_read(client, ready, text):
    damage(ready, "script_review.json", text)
    found = overview(client, ready)
    assert (found["step"]["code"], len(found["chapters"])) == ("unreadable", 1)
    # The chapters are known: an open one still is the next step
    add_chapter(ready, "review_pending")
    found = overview(client, ready)["step"]
    assert (found["code"], found["chapter"]) == ("chapter_check", 2)


def test_a_script_review_that_cannot_be_read_in_a_new_book(client, slug):
    damage(slug, "script_review.json")
    assert overview(client, slug)["step"]["code"] == "unreadable"


def test_a_script_timeline_that_cannot_be_read_is_no_timeline(client, slug):
    add_outline(slug, 1)
    add_script(client, slug)
    analyze(client, slug)
    bible.create_entity(slug, EntityCreate(type="character", name="Mara"))
    damage(slug, "script_timeline.json")
    assert overview(client, slug)["step"]["code"] == "fill_timeline"
    assert client.get(f"/api/projects/{slug}/chapters/planning").status_code == 200


@pytest.mark.parametrize("data", ["{", "{}"])
def test_a_report_that_cannot_be_read_is_no_review(client, ready, data):
    with connect(ready) as conn:
        conn.execute("UPDATE book_reports SET data = ?", (data,))
    found = overview(client, ready)
    assert (found["step"]["code"], len(found["chapters"])) == ("review_book", 1)
    assert found["step"]["report_unreadable"]  # The page says why it suggests a paid step


def test_a_missing_or_old_report_can_be_read(client, slug):
    add_chapter(slug)
    assert not overview(client, slug)["step"]["report_unreadable"]
    add_report(slug, 1)
    add_chapter(slug)
    found = overview(client, slug)["step"]
    assert (found["code"], found["report_unreadable"]) == ("review_book", False)


@pytest.mark.parametrize("value", ["[1", "3", "null", "[[1]]"])
def test_chapters_of_a_finding_that_cannot_be_read(client, ready, caplog, value):
    """The number of findings is part of the chapter list."""
    add_finding(ready, 1)
    add_finding(ready, 1, 2)
    with connect(ready) as conn:
        conn.execute("UPDATE chapter_issues SET chapters = ? WHERE id = 1", (value,))
    found = overview(client, ready)
    assert (found["step"]["code"], waiting(found)) == ("unreadable", {"findings": None})
    assert [c["open_issues"] for c in found["chapters"]] == [1]  # The other finding still counts
    assert "chapter_issues" in caplog.text
    assert client.get(f"/api/projects/{ready}/chapters").status_code == 200


def test_a_series_database_that_cannot_be_read(client, ready):
    """The planning of a volume reads the series Bible."""
    data = {"title": "Küstensaga", "from_project": ready}
    series = client.post("/api/series", json=data).json()["slug"]
    (get_settings().bookforge_data / "series" / series / "series.db").write_text("x" * 4000)
    found = overview(client, ready)
    assert (found["step"]["code"], len(found["chapters"])) == ("unreadable", 1)
    add_chapter(ready, "review_pending")
    assert overview(client, ready)["step"]["code"] == "chapter_check"


def test_findings_that_cannot_be_read_are_not_none(client, ready):
    add_finding(ready, 1)
    with connect(ready) as conn:
        conn.execute("UPDATE chapter_issues SET quotes = '3'")
    found = overview(client, ready)
    assert (found["step"]["code"], waiting(found)) == ("unreadable", {"findings": None})


@pytest.mark.parametrize("name", ["project.db", "project.yaml"])
def test_an_original_that_cannot_be_read(client, slug, translation, name):
    chapters.ensure_chapter(translation, 1)
    chapters.add_version(translation, 1, "Mara kept the light.", "translated")
    chapters.mark_approved(translation, 1, "Summary")
    assert overview(client, translation)["step"]["code"] == "export"
    damage(slug, name, "title: [" * 400)
    found = overview(client, translation)
    # New chapters of the original may be missing here. The translation itself is fine
    assert (found["step"]["code"], len(found["chapters"])) == ("original_unreadable", 1)
    assert found["step"]["original"] == named(slug, name)


@pytest.mark.parametrize("name", ["project.db", "project.yaml"])
def test_nothing_is_translated_from_an_original_that_cannot_be_read(
    client, slug, translation, name
):
    damage(slug, name, "title: [" * 400)
    found = overview(client, translation)["step"]
    assert (found["code"], found["original"]) == ("original_unreadable", named(slug, name))


@pytest.mark.parametrize("name", ["project.db", "project.yaml"])
def test_an_original_of_a_variant_that_cannot_be_read(client, ready, name):
    variant = make_variant(ready).slug
    assert overview(client, variant)["step"]["original"] is None
    damage(ready, name, "title: [" * 400)
    found = overview(client, variant)["step"]
    assert (found["code"], found["original"]) == ("original_unreadable", named(ready, name))


def test_a_translation_job_that_cannot_be_read(client, translation):
    chapters.ensure_chapter(translation, 1)
    with connect(translation) as conn:
        conn.execute(
            "INSERT INTO translation_jobs (status, batch_id, chapters, results, counts, created_at)"
            " VALUES ('in_progress', 'b', '[', '{}', '{}', '')"
        )
    found = overview(client, translation)
    # The chapter may be on its way: no second translation is suggested
    assert (found["step"]["code"], len(found["chapters"])) == ("unreadable", 1)


@pytest.mark.parametrize("kind", ["translation", "variant"])
def test_the_overview_creates_nothing_in_the_original(client, slug, kind):
    add_chapter(slug)
    add_report(slug, 1)
    if kind == "variant":
        book = make_variant(slug).slug
    else:
        book = client.post(f"/api/projects/{slug}/translations").json()["slug"]
        chapters.ensure_chapter(book, 1)
        chapters.add_version(book, 1, "Mara kept the light.", "translated")
        chapters.mark_approved(book, 1, "Summary")
    db = projects.project_dir(slug) / "project.db"
    before = db.read_bytes()
    overview(client, book)
    assert db.read_bytes() == before
    db.unlink()
    assert overview(client, book)["step"]["code"] == "original_unreadable"
    assert not db.exists()
    db.touch()  # Empty: no chapters either
    assert overview(client, book)["step"]["code"] == "original_unreadable"
    assert db.stat().st_size == 0


@pytest.mark.parametrize(
    "error",
    [
        sqlite3.ProgrammingError("Incorrect number of bindings supplied"),
        sqlite3.OperationalError("no such column: chapterz"),
        sqlite3.OperationalError('near "SELCT": syntax error'),
    ],
)
def test_wrong_sql_is_not_hidden(slug, monkeypatch, error):
    def wrong(_slug):
        raise error

    monkeypatch.setattr(service.planning, "status", wrong)
    with pytest.raises(type(error)):
        service.get(slug)


def test_a_locked_database_is_not_called_damaged(client, slug, monkeypatch):
    def locked(_slug):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(service.planning, "status", locked)
    response = client.get(f"/api/projects/{slug}/overview")
    assert (response.status_code, response.json()["detail"]["code"]) == (503, "overview.busy")


def test_an_error_in_the_program_is_not_hidden(slug, monkeypatch):
    def wrong(_slug):
        raise TypeError("wrong call")

    monkeypatch.setattr(service.prefill, "get", wrong)
    with pytest.raises(TypeError):
        service.get(slug)
