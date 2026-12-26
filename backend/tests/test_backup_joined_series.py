"""An import that made the project a volume and is then not finished: with the old project comes
back what it was, no volume of that series. A series the import made goes with it."""

import errno

import pytest

from app.backup import swap
from app.projects import store as projects
from tests.helpers import backup as backup_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.variants import dump, files

saga = backup_helpers.saga


def _state(slug: str) -> tuple:
    return dump(slug), files(slug)


def _import(client, data: bytes, **form):
    return _upload(client, "/api/backup/import", data, **form)


class StoppedLate(BaseException):
    pass


def _stop_after_joining(client, slug: str, data: bytes, monkeypatch) -> None:
    """The project and its series are in place, but the replacement is not finished."""

    def stop(old) -> None:
        raise StoppedLate

    with monkeypatch.context() as patch:
        patch.setattr(swap, "_finish", stop)
        patch.setattr(swap, "_put_back", lambda *args: None)
        with pytest.raises(StoppedLate):
            _import(client, data, replace=True)
    assert slug in [v for s in client.get("/api/series").json() for v in s["volumes"]]


@pytest.fixture
def left(client, saga) -> tuple[str, str, bytes, tuple]:
    """A book that is no volume any more, and its archive from when it was one."""
    series, slug, _second = saga
    data = _export(client, slug)
    client.delete(f"/api/series/{series}")
    client.patch(f"/api/projects/{slug}", json={"title": "Inzwischen anders"})
    return series, slug, data, _state(slug)


def test_a_series_made_by_an_unfinished_import_goes_with_it(client, left, monkeypatch):
    _series, slug, data, before = left
    _stop_after_joining(client, slug, data, monkeypatch)
    swap.recover()
    assert _state(slug) == before and client.get("/api/series").json() == []
    assert projects.get_project(slug).series is None
    kept = [path.name for path in (projects.projects_root().parent / ".restore").iterdir()]
    assert len(kept) == 2 and all(name.startswith(swap.DISPLACED) for name in kept)


def test_a_series_another_volume_came_to_stays_without_the_book(client, saga, monkeypatch):
    """The author went on in the meantime: the other volume keeps its series."""
    series, slug, second = saga
    data, other = _export(client, slug), _export(client, second)
    client.delete(f"/api/series/{series}")
    before = _state(slug)
    _stop_after_joining(client, slug, data, monkeypatch)
    assert _import(client, other, replace=True, other_book=True).status_code == 201
    swap.recover()
    assert _state(slug) == before
    assert [s["volumes"] for s in client.get("/api/series").json()] == [[second]]


def test_an_existing_series_no_longer_lists_a_book_that_came_back(client, saga, monkeypatch):
    series, slug, second = saga
    data = _export(client, slug)
    client.delete(f"/api/series/{series}/volumes/{slug}")
    before = _state(slug)
    _stop_after_joining(client, slug, data, monkeypatch)
    swap.recover()
    assert _state(slug) == before
    assert [s["volumes"] for s in client.get("/api/series").json()] == [[second]]


def test_a_damaged_series_does_not_keep_the_project_away(client, left, monkeypatch, caplog):
    series, slug, data, before = left
    _stop_after_joining(client, slug, data, monkeypatch)
    file = projects.projects_root().parent / "series" / series / "series.yaml"
    file.write_text("volumes: 3", "utf-8")
    swap.recover()
    file.unlink()
    assert _state(slug) == before and "may still be a volume" in caplog.text


def test_an_import_that_cannot_be_finished_takes_its_series_back(client, left, monkeypatch):
    """The same without a stop: neither the marker nor the old project can go."""
    _series, slug, data, before = left

    def fail(old) -> None:
        raise PermissionError(errno.EACCES, "in use")

    monkeypatch.setattr(swap, "_finish", fail)
    response = _import(client, data, replace=True)
    assert response.json()["detail"]["code"] == "backup.in_use"
    assert _state(slug) == before and client.get("/api/series").json() == []
