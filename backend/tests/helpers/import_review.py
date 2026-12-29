"""An imported book whose proposals wait on the review page (M34), and what accepting did."""

import pytest

from app.bible import store as bible
from app.jobs import runner
from app.llm import client as llm
from app.series import bible as series_bible
from app.series.models import SeriesEntityCreate
from tests.helpers.book_import import MARA, STORY, book, fake_llm, upload
from tests.helpers.threads import run_inline

IVO = {"type": "character", "name": "Ivo", "aliases": ["Kapitän"], "description": "Kapitän"}
HAFEN = {"type": "place", "name": "Skarvik", "description": "Hafenstadt"}


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)
    runner._jobs.clear()
    yield
    runner._jobs.clear()


@pytest.fixture
def series(client) -> str:
    response = client.post("/api/series", json={"title": "Küstensaga", "genre": "fantasy"})
    return response.json()["slug"]


@pytest.fixture
def volume(client, series) -> str:
    return imported(client, series)


def imported(client, series, title="Die Nebelküste") -> str:
    llm.set_llm(fake_llm(entities=(MARA, IVO, HAFEN)))
    response = upload(client, series, book(f"Kapitel 1\n\n{STORY}"), title=title)
    assert response.status_code == 201, response.text
    return response.json()["slug"]


def review(client, slug) -> dict:
    response = client.get(f"/api/projects/{slug}/import/review")
    assert response.status_code == 200, response.text
    return response.json()


def ids(client, slug) -> dict[str, int]:
    return {e["name"]: e["id"] for e in review(client, slug)["entries"]}


def send(client, slug, accept=(), reject=()):
    return client.post(
        f"/api/projects/{slug}/import/review/apply",
        json={"accept": list(accept), "reject": list(reject)},
    )


def accept(client, slug, *names, reject=(), **edits) -> dict:
    """Accepts the entries `names`, or all that are not rejected."""
    found = ids(client, slug)
    names = names or [n for n in found if n not in reject]
    choices = [{"id": found[n], **edits.get(n, {})} for n in names]
    response = send(client, slug, choices, [found[n] for n in reject])
    assert response.status_code == 200, response.text
    return response.json()


def in_series(series) -> dict:
    return {e.name: e for e in series_bible.list_entities(series)}


def own(slug) -> dict[str, str]:
    return {e.name: e.status for e in bible.list_entities(slug)}


def seen(series, slug) -> dict[str, str]:
    return {e.name: e.description for e in series_bible.volume_entities(series, slug)}


def stop(monkeypatch, target, name, after=0):
    """The backend stops in the call after the first `after` calls of `name`."""
    real, calls = getattr(target, name), []

    def stopping(*args, **kwargs):
        calls.append(args)
        if len(calls) > after:
            raise RuntimeError("stopped")
        return real(*args, **kwargs)

    monkeypatch.setattr(target, name, stopping)


def existing(series, volume, **values):
    """An entry another volume brought into the series after the import."""
    data = {"type": "character", "first_volume": 1, **values}
    return series_bible.create_entity(series, SeriesEntityCreate(**data))
