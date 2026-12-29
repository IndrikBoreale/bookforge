import json

import pytest

from app.book_import.split import split_book
from app.chapters import store as chapters
from app.errors import AppError
from app.jobs import runner
from app.llm import client as llm
from app.marketing import service as marketing
from app.prefill import service as prefill
from app.prefill import store as prefill_store
from app.prefill.models import PrefillSource
from app.projects import store as projects
from tests.helpers.threads import run_inline

STORY = " ".join(["Die Wellen schlugen an die Klippen."] * 20)
THANKS = "Ich danke meiner Familie."
ABOUT = "Lena Berg lebt an der Küste."


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    """The book import processes its chapters in a server job: run it inline."""
    run_inline(monkeypatch)
    runner._jobs.clear()
    yield
    runner._jobs.clear()


ANSWER = {
    "author": "Lena Berg",
    "subtitle": "Roman",
    "copyright_year": 2024,
    "imprint": "© 2024 Lena Berg\nMusterweg 1, 12345 Musterstadt",
    "acknowledgements": None,
    "about_author": None,
    "description": "Eine Fischerin gegen den Sturm.",
}


def fake_llm(calls=None, prefill_fails=False):
    def fake(**kw):
        if calls is not None:
            calls.append(kw)
        properties = kw.get("schema", {}).get("properties", {})
        if "copyright_year" in properties:
            if prefill_fails:
                raise AppError(502, "llm.unavailable")
            return json.dumps(ANSWER)
        if "blurb" in properties:
            return json.dumps({"blurb": "<p>Klappentext</p>", "tagline": "Sturm"})
        if properties:
            return json.dumps({"entities": []})
        return "Zusammenfassung."

    return fake


def full_book() -> str:
    return "\n\n".join(
        [
            "Die Nebelküste\n\nRoman\n\n# Impressum\n\n© 2024 Lena Berg",
            f"Kapitel 1\n\n{STORY}",
            f"Kapitel 2\n\n{STORY}",
            f"Danksagung\n\n{THANKS}",
            f"## Über die Autorin\n\n{ABOUT}",
        ]
    )


@pytest.fixture
def series(client):
    response = client.post("/api/series", json={"title": "Küstensaga", "genre": "fantasy"})
    return response.json()["slug"]


def upload(client, series, text):
    return client.post(
        f"/api/series/{series}/volumes/import",
        files={"file": ("band1.md", text.encode("utf-8"), "text/markdown")},
        data={"title": "Die Nebelküste"},
    )


# --- Splitting ---------------------------------------------------------------------


def test_split_keeps_front_and_back_matter_apart():
    split = split_book(full_book())
    assert [p.title for p in split.parts] == ["", ""]
    assert split.parts[-1].text == STORY
    assert split.front == "Die Nebelküste\n\nRoman"
    assert split.matter == {
        "imprint": "© 2024 Lena Berg",
        "acknowledgements": THANKS,
        "about_author": ABOUT,
    }


def test_split_without_chapter_headings_ignores_matter():
    split = split_book(f"Danksagung\n\n{STORY}")
    assert split.matter == {} and "Danksagung" in split.parts[0].text


# --- Import ----------------------------------------------------------------------


def test_import_suggests_book_info_and_drafts_marketing(client, series):
    calls: list = []
    llm.set_llm(fake_llm(calls))
    slug = upload(client, series, full_book()).json()["slug"]

    assert [c.title for c in chapters.list_chapters(slug)] == ["", ""]
    suggestions = client.get(f"/api/projects/{slug}/prefill").json()
    assert suggestions["source"] == "import"
    fields = suggestions["fields"]
    # Matter found by heading wins over Claude's answer and is taken verbatim.
    assert fields["imprint"] == "© 2024 Lena Berg"
    assert fields["acknowledgements"] == THANKS
    assert fields["about_author"] == ABOUT
    assert fields["author"] == "Lena Berg" and fields["copyright_year"] == 2024
    assert fields["description"] == "Eine Fischerin gegen den Sturm."

    prefill_call = next(
        c for c in calls if "copyright_year" in c.get("schema", {}).get("properties", {})
    )
    assert "Zusammenfassung." in prefill_call["prompt"]
    marketing_call = next(c for c in calls if "blurb" in c.get("schema", {}).get("properties", {}))
    assert "author_bio" not in marketing_call["schema"]["properties"]
    assert marketing.get_texts(slug).tagline == "Sturm"
    assert not (projects.project_dir(slug) / "import_source.json").exists()


def test_failed_suggestions_do_not_break_the_import(client, series):
    llm.set_llm(fake_llm(prefill_fails=True))
    slug = upload(client, series, full_book()).json()["slug"]
    status = client.get(f"/api/projects/{slug}/import").json()
    assert (status["total"], status["done"], status["error"]) == (2, 2, None)
    assert not status["running"] and not status["interrupted"]
    # The matter found by heading is still suggested.
    fields = client.get(f"/api/projects/{slug}/prefill").json()["fields"]
    assert set(fields) == {"imprint", "acknowledgements", "about_author"}


# --- Collect, accept, dismiss ------------------------------------------------------


def test_values_already_in_the_project_are_not_suggested(client, project):
    llm.set_llm(fake_llm())
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"book": {"author": "Lena Berg"}})
    result = prefill.collect(slug, PrefillSource(head="Titelseite"), "script")
    assert result is not None and "author" not in result.fields


def test_accept_writes_chosen_fields_and_keeps_the_rest(client, project):
    llm.set_llm(fake_llm())
    slug = project["slug"]
    prefill.collect(slug, PrefillSource(head="Titelseite"), "script")

    response = client.post(
        f"/api/projects/{slug}/prefill/accept", json={"fields": ["author", "description"]}
    )
    assert response.status_code == 200, response.text
    assert response.json()["book"]["author"] == "Lena Berg"
    assert response.json()["description"] == "Eine Fischerin gegen den Sturm."
    rest = client.get(f"/api/projects/{slug}/prefill").json()["fields"]
    assert set(rest) == {"subtitle", "copyright_year", "imprint"}

    client.post(f"/api/projects/{slug}/prefill/accept", json={"fields": list(rest)})
    assert projects.get_project(slug).book.copyright_year == 2024
    assert client.get(f"/api/projects/{slug}/prefill").json() is None


def test_dismiss_removes_the_suggestions(client, project):
    llm.set_llm(fake_llm())
    slug = project["slug"]
    prefill.collect(slug, PrefillSource(head="Titelseite"), "script")
    assert client.delete(f"/api/projects/{slug}/prefill").status_code == 204
    assert prefill_store.get(slug) is None
    assert projects.get_project(slug).book.author == ""


def test_script_upload_collects_suggestions(client, project):
    llm.set_llm(fake_llm())
    slug = project["slug"]
    text = f"Die Nebelküste\n\nRoman\n\nKapitel 1\n\n{STORY}"
    response = client.post(
        f"/api/projects/{slug}/script",
        files=[("files", ("entwurf.md", text.encode("utf-8"), "text/markdown"))],
    )
    assert response.status_code == 201, response.text
    suggestions = client.get(f"/api/projects/{slug}/prefill").json()
    assert suggestions["source"] == "script"
    assert suggestions["fields"]["subtitle"] == "Roman"
