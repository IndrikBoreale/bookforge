import json

import pytest

from app.bible import store as bible_store
from app.book_import import service
from app.book_import.models import ImportState
from app.book_import.split import CHUNK_WORDS, split_chapters
from app.busy import Busy
from app.chapters import store as chapters
from app.errors import AppError
from app.generation import context
from app.llm import client as llm
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import recap

STORY = " ".join(["Die Wellen schlugen an die Klippen."] * 20)


def book(*chapters_: str) -> str:
    return "Die Nebelküste\n\nRoman\n\n" + "\n\n".join(chapters_)


# --- Splitting -------------------------------------------------------------------


def test_split_german_headings_with_titles():
    parts = split_chapters(book(f"Kapitel 1: Der Sturm\n\n{STORY}", f"Kapitel 2\n\n{STORY}"))
    assert [p.title for p in parts] == ["Der Sturm", ""]
    assert parts[0].text.startswith("Die Wellen")


def test_split_english_roman_markdown_and_frame():
    text = "\n\n".join(
        [
            f"Prologue\n\n{STORY}",
            f"Chapter One\n\n{STORY}",
            f"## The Harbour\n\n{STORY}",
            f"IV\n\n{STORY}",
            f"Epilog: Danach\n\n{STORY}",
        ]
    )
    assert [p.title for p in split_chapters(text)] == [
        "Prologue",
        "",
        "The Harbour",
        "",
        "Epilog: Danach",
    ]


def test_split_drops_toc_and_short_front_matter_keeps_long_preface():
    toc = "Inhalt\n\nKapitel 1\n\nKapitel 2"
    parts = split_chapters(f"{toc}\n\nKapitel 1\n\n{STORY}\n\nKapitel 2\n\n{STORY}")
    assert len(parts) == 2
    preface = " ".join(["Vorher geschah viel."] * 120)
    parts = split_chapters(f"{preface}\n\nKapitel 1\n\n{STORY}")
    assert len(parts) == 2 and parts[0].title == ""


def test_split_heading_only_at_paragraph_start():
    text = f"Kapitel 1\n\n{STORY}\nKapitel 2\nmitten im Absatz."
    assert len(split_chapters(text)) == 1


def test_split_without_headings_makes_chunks():
    paragraph = " ".join(["Wort"] * 1000)
    parts = split_chapters("\n\n".join([paragraph] * 9))
    assert len(parts) == 3
    assert all(len(p.text.split()) <= CHUNK_WORDS + 1000 for p in parts)


# --- Import ------------------------------------------------------------------------


@pytest.fixture
def series(client):
    response = client.post("/api/series", json={"title": "Küstensaga", "genre": "fantasy"})
    assert response.status_code == 201, response.text
    return response.json()["slug"]


def fake_llm(calls=None, fail_at=None):
    def fake(**kw):
        if calls is not None:
            calls.append(kw)
        if fail_at is not None and len(calls) >= fail_at:
            raise AppError(502, "llm.unavailable")
        if "schema" in kw:
            return json.dumps(
                {"entities": [{"type": "character", "name": "Mara", "description": "Fischerin"}]}
            )
        return "Zusammenfassung."

    return fake


def upload(client, series, text, name="band1.md", title="Die Nebelküste"):
    return client.post(
        f"/api/series/{series}/volumes/import",
        files={"file": (name, text.encode("utf-8"), "text/markdown")},
        data={"title": title},
    )


def test_import_creates_processed_volume(client, series):
    llm.set_llm(fake_llm())
    response = upload(client, series, book(f"Kapitel 1\n\n{STORY}", f"Kapitel 2\n\n{STORY}"))
    assert response.status_code == 201, response.text
    slug = response.json()["slug"]
    assert response.json()["imported"] is True

    detail = client.get(f"/api/series/{series}").json()
    assert detail["volumes"] == [slug]
    assert detail["volume_info"][0]["imported"] is True
    assert detail["volume_info"][0]["approved"] == 2
    assert detail["volume_info"][0]["summary"] == "Zusammenfassung."

    listed = chapters.list_chapters(slug)
    assert [c.status for c in listed] == ["approved", "approved"]
    assert listed[0].summary == "Zusammenfassung."
    assert chapters.list_versions(slug, 1)[0].kind == "imported"

    # Bible suggestions stay proposals of the volume until the author confirms them.
    entities = bible_store.list_entities(slug)
    assert [(e.name, e.status) for e in entities] == [("Mara", "proposed")]
    assert series_bible.list_entities(series) == []

    status = client.get(f"/api/projects/{slug}/import").json()
    assert status == {"total": 2, "done": 2, "running": False, "error": None, "interrupted": False}


def test_next_volume_gets_recap_of_imported_volume(client, series):
    llm.set_llm(fake_llm())
    first = upload(client, series, book(f"Kapitel 1\n\n{STORY}")).json()["slug"]
    second = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band 2"}).json()
    recap_text = recap.recap_text(projects.get_project(second["slug"]))
    assert "Zusammenfassung." in recap_text
    assert first != second["slug"]
    assert "Zusammenfassung." in context.system_prompt(projects.get_project(second["slug"]))


def test_failed_processing_can_be_resumed(client, series):
    calls: list = []
    llm.set_llm(fake_llm(calls, fail_at=3))
    slug = upload(client, series, book(f"Kapitel 1\n\n{STORY}", f"Kapitel 2\n\n{STORY}")).json()[
        "slug"
    ]
    status = client.get(f"/api/projects/{slug}/import").json()
    assert status["done"] == 1 and status["error"] == "llm.unavailable"
    assert not status["running"]

    llm.set_llm(fake_llm())
    status = client.post(f"/api/projects/{slug}/import/resume").json()
    status = client.get(f"/api/projects/{slug}/import").json()
    assert status == {"total": 2, "done": 2, "running": False, "error": None, "interrupted": False}


def test_state_survives_a_restart(client, series, monkeypatch):
    calls: list = []
    llm.set_llm(fake_llm(calls, fail_at=3))
    text = book(f"Kapitel 1\n\n{STORY}", f"Kapitel 2\n\n{STORY}")
    slug = upload(client, series, text).json()["slug"]
    monkeypatch.setattr(service, "_running", Busy())  # restart: the memory is gone
    status = client.get(f"/api/projects/{slug}/import").json()
    assert status["error"] == "llm.unavailable" and not status["interrupted"]

    # A run that was still going when the backend stopped is reported, not resumed
    service._save_state(slug, ImportState(running_since="2026-01-01T00:00:00+00:00"))
    monkeypatch.setattr(service, "_running", Busy())
    calls.clear()
    status = client.get(f"/api/projects/{slug}/import").json()
    assert status["interrupted"] and not status["running"] and status["done"] == 1
    assert calls == []

    llm.set_llm(fake_llm())
    client.post(f"/api/projects/{slug}/import/resume")
    status = client.get(f"/api/projects/{slug}/import").json()
    assert status == {"total": 2, "done": 2, "running": False, "error": None, "interrupted": False}


def test_import_rejects_empty_and_unknown_files(client, series):
    response = upload(client, series, "   ")
    assert response.json()["detail"]["code"] == "book_import.empty"
    response = upload(client, series, "Text", name="band.docx")
    assert response.json()["detail"]["code"] == "script.invalid_type"
    assert client.get(f"/api/series/{series}").json()["volumes"] == []


def test_running_import_is_not_started_twice():
    assert service.claim("doppelt")
    assert not service.claim("doppelt")
    service._running.release("doppelt")
