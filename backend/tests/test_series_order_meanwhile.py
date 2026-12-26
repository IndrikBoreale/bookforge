"""Something else is at work on a volume or the series Bible while the list of volumes changes
(#491): nothing the author did in between is lost, and no number of the old list is written."""

import threading

import pytest

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.errors import AppError
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import order, removal
from app.series.models import OverrideInput, SeriesEntityUpdate
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete, series_order
from tests.helpers.series_order import begins, entry, view, views
from tests.helpers.variants import add_rows, rows

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three
trilogy = series_order.trilogy


def in_thread(work) -> list:
    """The result or the error of another request."""
    result = []

    def run() -> None:
        try:
            result.append(work())
        except Exception as exc:
            result.append(exc)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join(10)
    assert not thread.is_alive()
    return result


def test_what_happens_to_a_volume_while_it_is_removed_stays(client, trilogy, monkeypatch):
    series, _first, second, third = trilogy
    tower = EntityCreate(type="place", name="Turm", description="Hoch.")
    own = bible.create_entity(second, tower).id
    mara = entry(series, "Mara Lindqvist").id
    before = views(series)
    copy, results = removal.copy_entries, []

    def meanwhile(*args) -> None:
        copy(*args)
        if results:
            return
        title, text = {"title": "Neuer Titel"}, OverrideInput(description="Zu spät.")
        results.extend(
            in_thread(lambda: client.patch(f"/api/projects/{second}", json=title).status_code)
        )
        results.extend(in_thread(lambda: series_bible.promote(series, second, own)))
        results.extend(in_thread(lambda: series_bible.set_override(series, mara, second, text)))
        # Read before the entry was copied, written now
        add_rows(second, "entity_states", {"chapter": 3, "entity_id": -mara, "location": "x"})

    monkeypatch.setattr(removal, "copy_entries", meanwhile)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    assert results[0] == 200 and all(isinstance(r, AppError) for r in results[1:])
    assert projects.stored(second).title == "Neuer Titel"
    kept = {e.name: e for e in bible.list_entities(second)}
    assert kept["Turm"].id == own and "Turm" not in begins(series)
    assert kept["Mara Lindqvist"].description == before[second]["Mara Lindqvist"][0]
    found = rows(second, "SELECT entity_id FROM entity_states WHERE chapter = 3")
    assert found == [(kept["Mara Lindqvist"].id,)]
    assert view(series, third) == before[third]


def test_undoing_keeps_what_was_changed_meanwhile(client, trilogy, monkeypatch):
    """The volume cannot leave the list in the end."""
    series, _first, second, _third = trilogy
    before = views(series)

    def locked(*args) -> None:
        change = {"title": "Neuer Titel", "naming_rules": ["Danach geändert"]}
        assert client.patch(f"/api/projects/{second}", json=change).status_code == 200
        raise PermissionError(13, "in use")

    with monkeypatch.context() as patch:
        patch.setattr(removal, "_leave", locked)
        response = client.delete(f"/api/series/{series}/volumes/{second}")
    assert response.json()["detail"]["code"] == "series.volume_in_use"
    project = projects.get_project(second)
    assert (project.title, project.naming_rules) == ("Neuer Titel", ["Danach geändert"])
    assert views(series) == before and bible.list_entities(second) == []


def test_a_setting_changed_while_a_deletion_fails_stays_in_use(client, trilogy, monkeypatch):
    """The series was away, so nothing had noted that the volume changed it for itself."""
    series, first, second, _third = trilogy
    client.post(f"/api/series/{series}/volumes/{first}/reset", json={"fields": None})
    real, detached = projects.replace_project, []

    def locked(project) -> None:
        if project.slug != second:
            real(project)
            detached.append(project.slug)
            return
        if detached == [first]:
            change = {"naming_rules": ["Danach geändert"]}
            detached.append(client.patch(f"/api/projects/{first}", json=change).status_code)
        raise PermissionError(13, "in use")

    with monkeypatch.context() as patch:
        patch.setattr(projects, "replace_project", locked)
        response = client.delete(f"/api/series/{series}")
    assert response.json()["detail"]["code"] == "series.in_use" and 200 in detached
    project = projects.get_project(first)
    assert (project.series, project.naming_rules) == (series, ["Danach geändert"])


@pytest.mark.parametrize("what", ["promote", "update"])
def test_a_number_is_read_and_written_for_the_same_list(client, trilogy, what, monkeypatch):
    """The first volume leaves between the two."""
    series, first, _second, third = trilogy
    tower = EntityCreate(type="place", name="Turm", description="Hoch.")
    own = bible.create_entity(third, tower).id
    jon = entry(series, "Jon").id
    real, removals = series_bible._check_names, []

    def leave() -> None:
        client.delete(f"/api/series/{series}/volumes/{first}")

    def check(*args, **kwargs):
        if not removals:
            removals.append(threading.Thread(target=leave))
            removals[0].start()
            removals[0].join(0.5)  # It has to wait
        return real(*args, **kwargs)

    monkeypatch.setattr(series_bible, "_check_names", check)
    if what == "promote":
        series_bible.promote(series, third, own)
    else:
        series_bible.update_entity(series, jon, SeriesEntityUpdate(description="Alt"))
    removals[0].join(20)
    assert first not in views(series)
    assert begins(series)["Turm" if what == "promote" else "Jon"] == third
    assert order.lock.acquire(blocking=False)
    order.lock.release()
