"""Shared pieces of the tests for a changed list of volumes: what every volume sees."""

import pytest

from app.series import bible as series_bible
from app.series import store as series_store
from app.series.models import OverrideInput, SeriesEntityCreate
from tests.helpers.variants import add_rows

type View = dict[str, tuple[str, dict[str, str]]]


def view(series: str, slug: str) -> View:
    """Name -> description and attributes of what the volume sees."""
    entries = series_bible.volume_entities(series, slug)
    return {e.name: (e.description, e.attributes) for e in entries}


def views(series: str) -> dict[str, View]:
    return {slug: view(series, slug) for slug in series_store.get_series(series).volumes}


def entry(series: str, name: str):
    return next(e for e in series_bible.list_entities(series) if e.name == name)


def add_entry(series: str, name: str, first_volume: int) -> int:
    data = SeriesEntityCreate(type="place", name=name, description="Neu", first_volume=first_volume)
    return series_bible.create_entity(series, data).id


def describe(series: str, name: str, slug: str, text: str, **attributes: str) -> None:
    data = OverrideInput(description=text, attributes=attributes)
    series_bible.set_override(series, entry(series, name).id, slug, data)


def begins(series: str) -> dict[str, str | int]:
    """Name -> the book the entry begins with, or how many volumes are still to come."""
    volumes = series_store.get_series(series).volumes
    return {
        e.name: volumes[n - 1] if (n := e.first_volume) <= len(volumes) else n - len(volumes)
        for e in series_bible.list_entities(series)
    }


def described(series: str) -> set[tuple[str, str, str]]:
    entries = series_bible.list_entities(series)
    return {(e.name, o.volume, o.description) for e in entries for o in e.overrides}


@pytest.fixture
def trilogy(client, three) -> tuple[str, str, str, str]:
    """An entry begins with every volume and one after the last, and descriptions change on the
    way: Mara in each volume, "Riff" only in the volume it begins with, "Hafen" only at first."""
    series, first, second, third = three
    add_entry(series, "Riff", 2)
    add_entry(series, "Hafen", 1)
    add_entry(series, "Erbe", 4)
    describe(series, "Mara Lindqvist", first, "Ein Kind.", Alter="9")
    describe(series, "Mara Lindqvist", third, "Sieht wieder.", Alter="30")
    describe(series, "Hafen", first, "Klein.", Schiffe="2")
    describe(series, "Riff", second, "Tief.")
    # What a volume says of an entry stays with the entry it sees
    for slug in (first, second, third):
        states = [
            {"chapter": 2, "entity_id": -e.id, "location": e.name}
            for e in series_bible.volume_entities(series, slug)
        ]
        add_rows(slug, "entity_states", *states)
    return three
