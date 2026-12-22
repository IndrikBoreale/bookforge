"""A volume with data for series entries, and a second computer whose copy of the series
numbered its entries differently (#358, #370)."""

import pytest

from app.appendix import service as appendix
from app.appendix.models import StoredAppendix
from app.config import get_settings
from app.relations import store as relations
from app.relations.models import RelationInput
from app.series import bible as series_bible
from app.series.models import SeriesEntityCreate
from app.timeline import store as timeline
from app.timeline.models import StateCreate
from tests.helpers.backup import _upload

SERIES = "kuestensaga"
PLACES = {"Mara": "Leuchtturm", "Jonas": "Hafen", "Runa": "Insel"}
# Swapped (-1 <-> -2), shifted by one (every target is another entry's old ID), far apart
OTHER_IDS = [
    ("Jonas", "Mara", "Runa"),
    ("Tarek", "Mara", "Jonas", "Runa"),
    ("Runa", "Tarek", "Ilse", "Enno", "Jonas", "Mara"),
]


def add_entry(name, **fields) -> int:
    data = {"type": "character", "name": name, **fields}
    return series_bible.create_entity(SERIES, SeriesEntityCreate(**data)).id


def make_series(client, slug: str) -> dict[str, int]:
    """The book as volume 1, with Mara (-1), Jonas (-2) and Runa (-3) in the series Bible."""
    created = client.post(
        "/api/series", json={"title": "Küstensaga", "slug": SERIES, "from_project": slug}
    )
    assert created.status_code == 201, created.text
    ids = {name: -add_entry(name, description=f"{name} von Band 1.") for name in PLACES}
    assert list(ids.values()) == [-1, -2, -3]
    return ids


def add_data(slug: str, ids: dict[str, int]) -> None:
    """A state for each in chapter 1, Mara and Jonas are friends, Runa has an appendix text."""
    for name, place in PLACES.items():
        timeline.create_state(slug, 1, StateCreate(entity_id=ids[name], location=place))
    relations.create(slug, RelationInput(a_id=ids["Mara"], b_id=ids["Jonas"], kind="friendship"))
    appendix.store.save(
        slug, StoredAppendix(texts={ids["Runa"]: "Eine Fischerin."}, excluded=[ids["Jonas"]])
    )


@pytest.fixture
def new_device(client, tmp_path, monkeypatch):
    """Switches to a second, empty computer."""

    def switch():
        monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "other"))
        get_settings.cache_clear()

    return switch


@pytest.fixture
def other_device(client, new_device):
    """A second computer with its own copy of the series; call it with the entries' names."""

    def switch(*names):
        new_device()
        data = {"title": "Küstensaga", "slug": SERIES, "language": "de", "genre": "fantasy"}
        assert client.post("/api/series", json=data).status_code == 201
        return {name: -add_entry(name) for name in names}

    return switch


def import_archive(client, data, **form) -> list[dict]:
    response = _upload(client, "/api/backup/import", data, **form)
    assert response.status_code == 201, response.text
    return response.json()["warnings"]


def places(slug) -> dict[str, str]:
    return {s.name: s.location for s in timeline.state_as_of(slug, 1).states}


def friends(slug) -> list[set[str]]:
    names = {e.id: e.name for e in relations.entities(slug, "character")}
    return [{names[r.a_id], names[r.b_id]} for r in relations.list_relations(slug)]
