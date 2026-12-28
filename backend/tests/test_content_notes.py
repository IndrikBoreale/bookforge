"""Content notes and age recommendation (content_notes/, server job over the Batch API)."""

import pytest

from app.book import review_batch
from app.content_notes import rating, service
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
        "notes": [{"category": "violence", "note": "eine Schlacht mit Schwerverletzten"}]
        if "violence" in levels
        else [],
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


def _notes(client, slug, levels, *notes):
    """Rates chapter 1 this way and returns the notes the card shows."""
    answer = {
        "levels": [{"category": c, "level": v} for c, v in levels.items()],
        "notes": [{"category": c, "note": n} for c, n in notes],
    }
    empty = {"levels": [], "notes": []}
    FakeBatch(lambda custom_id, _params: answer if custom_id == "ch-1" else empty).install()
    client.post(_url(slug, "/job"))
    return client.get(_url(slug)).json()["chapters"][0]["rating"]["notes"]


def test_only_what_the_chapter_shows_gets_a_note(client, book):
    """Notes on absent or mild content explain the rating instead of warning a reader."""
    assert _notes(
        client,
        book,
        {"violence": 3, "sexual": 0, "horror": 1},
        ("violence", "ein Messerkampf"),
        ("sexual", "keine sexuellen Inhalte"),
        ("horror", "Angst nur angedeutet"),
        ("death", "kein Tod gezeigt"),
        ("violence", "noch ein Kampf"),
    ) == ["ein Messerkampf"]


def test_a_chapter_with_only_a_heading_gets_no_notes(client, book):
    client.put(f"/api/projects/{book}/chapters/1/content", json={"content": "# Vorwort"})
    remark = ("violence", "Es wurde kein Kapiteltext übermittelt.")
    assert _notes(client, book, {"violence": 0}, remark) == []


def _entity(client, slug, type_, name, *aliases):
    data = {"type": type_, "name": name, "aliases": list(aliases)}
    assert client.post(f"/api/projects/{slug}/bible", json=data).status_code in (200, 201)


@pytest.mark.parametrize(
    "note",
    ["Mara Lindqvist stirbt", "Tod durch Lindqvists Messer", "Maras Tod", "Mord an der Wölfin"],
)
def test_a_note_with_a_name_is_dropped(client, book, note):
    _entity(client, book, "character", "Mara Lindqvist", "Wölfin")

    assert _notes(client, book, {"death": 3}, ("death", note)) == []


def test_words_that_only_resemble_a_name_stay(client, book):
    _entity(client, book, "character", "Tod von Ulm")
    _entity(client, book, "place", "Haus am Meer")
    kept = ["Brand in einem Haus", "Todesfall von Angehörigen"]

    assert (
        _notes(client, book, {"violence": 2, "death": 2}, ("violence", kept[0]), ("death", kept[1]))
        == kept
    )


def test_everyday_words_in_the_bible_are_no_names(client, book):
    """Seen on a real book: aliases such as "Siedlung", items and terms such as "Beil"."""
    _entity(client, book, "organization", "Lager am Fjord", "Siedlung")
    _entity(client, book, "item", "Beil")
    kept = ["Angriff auf eine Siedlung", "Mord mit einem Beil"]

    assert (
        _notes(client, book, {"violence": 2, "death": 2}, ("violence", kept[0]), ("death", kept[1]))
        == kept
    )
    assert _notes(client, book, {}) == kept  # Nothing left to rate


def test_a_place_or_group_is_named_by_its_name(client, book):
    _entity(client, book, "place", "Skarvik")
    _entity(client, book, "organization", "Hafenwache")

    assert (
        _notes(
            client,
            book,
            {"violence": 2, "death": 2},
            ("violence", "Brand in Skarvik"),
            ("death", "Mord durch die Hafenwache"),
        )
        == []
    )


def test_older_ratings_are_cleaned_when_shown(client, book):
    """Ratings from before #527 are current, so the button does not make them again."""
    _entity(client, book, "character", "Mara")
    FakeBatch(_answer).install()
    client.post(_url(book, "/job"))
    stored = service.store.load(book)
    stored.ratings[1].notes = ["Bitte den Text einfügen"]
    stored.ratings[2].notes = ["Mara stirbt", "eine Schlacht"]
    service.store.save(book, stored)

    shown = [c["rating"]["notes"] for c in client.get(_url(book)).json()["chapters"][:2]]
    assert shown == [[], ["eine Schlacht"]]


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
