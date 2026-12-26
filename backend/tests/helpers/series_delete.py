"""Shared pieces of the tests for deleting a series: volumes with data, and what must stay."""

import pytest

from app.bible import store as bible
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import store as series_store
from tests.helpers.variants import add_rows, files, rows, series_dump

STATES = "SELECT entity_id, location FROM entity_states"


@pytest.fixture
def busy(client, saga) -> tuple[str, str, str]:
    """Both volumes have data about Mara, an entry of the series, and settings of their own."""
    series, *volumes = saga
    [mara] = series_bible.list_entities(series)
    for slug in volumes:
        client.post(f"/api/projects/{slug}/chapters", json={"title": "Eins"})
        add_rows(slug, "entity_states", {"chapter": 1, "entity_id": -mara.id, "location": slug})
        client.patch(f"/api/projects/{slug}", json={"naming_rules": [f"Nur {slug}"]})
    return saga


def content(slug: str) -> tuple:
    """Without the counters of SQLite: an entry added and removed again may use up an ID."""
    entries = [e.model_dump() for e in bible.list_entities(slug)]
    texts = {k: v for k, v in files(slug).items() if not k.startswith("project.db")}
    return entries, rows(slug, STATES), texts, projects.stored(slug)


def everything(saga) -> tuple:
    series, *volumes = saga
    folder = series_store.series_dir(series)
    return (
        (folder / "series.yaml").read_text("utf-8"),
        series_dump(series),
        [content(slug) for slug in volumes],
    )


def staging() -> list[str]:
    return [p.name for p in (projects.projects_root().parent / ".restore").glob("*")]


def delete(client, series: str):
    return client.delete(f"/api/series/{series}")


def standalone(client, series: str, *volumes: str) -> None:
    """The series is gone, and its volumes kept their settings, Mara and what they say of her."""
    assert client.get("/api/series").json() == []
    assert not (series_store.series_root() / series).exists()
    for slug in volumes:
        project = projects.get_project(slug)
        assert (project.series, project.naming_rules) == (None, [f"Nur {slug}"])
        [mara] = bible.list_entities(slug)
        assert rows(slug, STATES) == [(mara.id, slug)]


def refused(client, busy, code: str = "series.in_use", status: int = 409) -> None:
    response = delete(client, busy[0])
    assert response.status_code == status, response.text
    assert response.json()["detail"]["code"] == code
