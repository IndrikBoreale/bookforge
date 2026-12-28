"""Content notes and age recommendation (content_notes/, server job over the Batch API)."""

import pytest

from app.book import review_batch
from app.content_notes import rating
from app.export import book as export
from app.jobs import runner
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.threads import run_inline

TEXTS = {
    1: "Mara stieg zum Leuchtturm. Der Sturm tobte.",
    2: "Die Schlacht am Hafen forderte viele Verletzte.",
}

LEVELS = {
    "ch-1": {"horror": 1},
    "ch-2": {"violence": 3, "death": 2, "language": 7},
}


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)
    monkeypatch.setattr(review_batch, "POLL_SECONDS", 0)
    runner._jobs.clear()
    yield
    runner._jobs.clear()


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    for number, text in TEXTS.items():
        client.post(f"/api/projects/{slug}/chapters", json={"brief": f"Kapitel {number}"})
        client.put(f"/api/projects/{slug}/chapters/{number}/content", json={"content": text})
    # A planned chapter without text is never sent
    client.post(f"/api/projects/{slug}/chapters", json={"brief": "Noch leer"})
    return slug


def _answer(custom_id, params):
    levels = LEVELS[custom_id]
    return {
        "levels": [{"category": c, "level": v} for c, v in levels.items()],
        "notes": ["eine Schlacht mit Schwerverletzten"] if "violence" in levels else [],
    }


def _url(slug, path=""):
    return f"/api/projects/{slug}/content-notes{path}"


def test_nothing_rated_and_no_claude_call_before_the_job(client, book):
    fake = FakeLLM(strict=True).install()
    notes = client.get(_url(book)).json()
    assert notes["todo"] == [1, 2]
    assert notes["min_age"] is None
    assert [c["rating"] for c in notes["chapters"]] == [None, None, None]
    assert fake.calls == []


def test_job_rates_each_chapter_and_recommends_an_age(client, book):
    batch = FakeBatch(_answer).install()
    assert client.post(_url(book, "/job")).status_code == 200
    job = client.get(_url(book, "/job")).json()
    assert job["status"] == "done" and job["done"] == job["total"] == 2
    assert [r["custom_id"] for r in batch.requests] == ["ch-1", "ch-2"]

    notes = client.get(_url(book)).json()
    ch2 = notes["chapters"][1]["rating"]
    # Levels are clamped to 0..3, missing categories are 0
    assert ch2["levels"]["violence"] == 3 and ch2["levels"]["language"] == 3
    assert ch2["levels"]["sexual"] == 0
    assert ch2["notes"] == ["eine Schlacht mit Schwerverletzten"]
    assert notes["book_levels"]["horror"] == 1
    assert notes["min_age"] == 16
    assert notes["age_reasons"][:2] == ["violence", "language"]
    assert notes["todo"] == []
    assert notes["text_default"] == ("Dieses Buch enthält: Gewalt, derbe Sprache, Tod und Trauer.")

    # Nothing left to rate: a second run is refused
    again = client.post(_url(book, "/job"))
    assert again.json()["detail"]["code"] == "content_notes.nothing_to_rate"
    job = next(j for j in client.get("/api/jobs").json()["jobs"] if j["kind"] == "content_notes")
    assert job["link"] == f"/projects/{book}/book-info"


def test_changed_text_marks_the_rating_stale(client, book):
    FakeBatch(_answer).install()
    client.post(_url(book, "/job"))
    client.put(f"/api/projects/{book}/chapters/1/content", json={"content": "Ganz neuer Text."})
    notes = client.get(_url(book)).json()
    assert notes["chapters"][0]["stale"] is True
    assert notes["todo"] == [1]


def test_export_page_before_chapter_one(client, book):
    from app.chapters import store as chapters

    FakeBatch(_answer).install()
    client.post(_url(book, "/job"))
    for number in TEXTS:
        chapters.mark_approved(book, number, "")
    assert "Inhaltshinweise" not in export.build_markdown(export.collect(book))

    client.put(_url(book), json={"export": True})
    text = export.build_markdown(export.collect(book))
    assert "# Inhaltshinweise\n\nDieses Buch enthält: Gewalt" in text
    assert text.index("Inhaltshinweise") < text.index("Der Sturm tobte")

    client.put(_url(book), json={"text": "Eigener Hinweis.\n\nZweiter Absatz."})
    assert "# Inhaltshinweise\n\nEigener Hinweis.\n\nZweiter Absatz." in export.build_markdown(
        export.collect(book)
    )


def test_target_age_from_youth_subgenres(client, project):
    slug = project["slug"]
    client.patch(
        f"/api/projects/{slug}",
        json={
            "extra_genres": ["youth"],
            "genre_settings": {"extra_subgenres": {"youth": "children"}},
        },
    )
    assert client.get(_url(slug)).json()["target_age"] == 6


def test_min_age_rules():
    assert rating.min_age({}) == (0, [])
    assert rating.min_age({"sexual": 2, "violence": 1}) == (16, ["sexual", "violence"])
    assert rating.min_age({"death": 1}) == (0, [])
    assert rating.min_age({"abuse": 3})[0] == 18
