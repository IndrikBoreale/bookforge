"""The review page of an imported book (M34): accepting what the import proposes."""

from app.backup import auto as backup
from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate
from app.generation import context
from app.projects import store as projects
from app.series import bible as series_bible
from tests.helpers import import_review as import_helpers
from tests.helpers.book_import import MARA
from tests.helpers.import_review import accept, ids, imported, in_series, own, review, send
from tests.helpers.threads import hold

synchronous = import_helpers.synchronous
series = import_helpers.series
volume = import_helpers.volume

# --- The page --------------------------------------------------------------------------------


def test_the_page_lists_the_proposals(client, volume):
    data = review(client, volume)
    assert (data["running"], data["in_series"], data["to_move"]) == (False, True, 0)
    mara = next(e for e in data["entries"] if e["name"] == "Mara")
    assert mara["description"] == "Fischerin" and mara["first_chapter"] == 1
    assert len(data["entries"]) == 3
    assert client.get(f"/api/projects/{volume}/import").json()["to_review"] == 3
    waiting = client.get(f"/api/projects/{volume}/overview").json()["waiting"]
    counts = {row["kind"]: row["count"] for row in waiting}
    assert counts["import_review"] == 3 and "bible" not in counts


def test_only_for_an_imported_book(client, project):
    bible.create_entity(project["slug"], EntityCreate(**MARA, status="proposed"))
    for response in (
        client.get(f"/api/projects/{project['slug']}/import/review"),
        send(client, project["slug"], [{"id": 1}]),
    ):
        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "book_import.not_imported"
    assert own(project["slug"]) == {"Mara": "proposed"}


# --- Accepting -------------------------------------------------------------------------------


def test_the_next_volume_knows_what_was_accepted(client, series, volume):
    result = accept(client, volume)
    assert (result["accepted"], result["rejected"]) == (3, 0)
    assert sorted(result["moved"]) == ["Ivo", "Mara", "Skarvik"]
    assert result["described"] == result["kept"] == []
    assert own(volume) == {}

    second = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band 2"}).json()
    prompt = context.system_prompt(projects.get_project(second["slug"]))
    for text in ("Mara", "Fischerin", "Skarvik", "Hafenstadt", "Zusammenfassung."):
        assert text in prompt


def test_a_deselected_entry_is_not_suggested_again(client, series, volume):
    result = accept(client, volume, reject=["Ivo"])
    assert (result["accepted"], result["rejected"]) == (2, 1)
    assert set(in_series(series)) == {"Mara", "Skarvik"}
    assert own(volume) == {} and bible.rejected_names(volume) == {"ivo"}


def test_what_the_page_did_not_show_stays_a_proposal(client, series, volume):
    accept(client, volume, "Mara")
    assert own(volume) == {"Ivo": "proposed", "Skarvik": "proposed"}


def test_edits_are_applied_and_the_rest_stays(client, series, volume):
    mara = ids(client, volume)["Mara"]
    edit = {"name": "  Mara Lind ", "aliases": ["Mara", " "]}
    # Changed in the Story Bible after the page was loaded
    bible.update_entity(volume, mara, EntityUpdate(description="Lotsin"))
    accept(client, volume, Mara=edit)
    entry = in_series(series)["Mara Lind"]
    assert (entry.aliases, entry.description) == (["Mara"], "Lotsin")


def test_an_edited_name_must_be_free(client, series, volume):
    found = ids(client, volume)
    choices = [{"id": found["Mara"], "name": "kapitän"}, {"id": found["Skarvik"]}]
    response = send(client, volume, choices)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "bible.name_conflict" and detail["params"]["entity"] == "Ivo"
    assert set(own(volume).values()) == {"proposed"} and in_series(series) == {}
    assert backup.list_backups(volume) == []
    # Free once the other one is rejected
    assert send(client, volume, choices, [found["Ivo"]]).status_code == 200
    assert set(in_series(series)) == {"kapitän", "Skarvik"}


def test_an_empty_name_is_refused(client, volume):
    response = send(client, volume, [{"id": ids(client, volume)["Mara"], "name": "  "}])
    assert response.status_code == 422


def test_accepting_twice_changes_nothing(client, series, volume):
    found = ids(client, volume)
    choices, rejected = [{"id": found["Mara"]}, {"id": found["Skarvik"]}], [found["Ivo"]]
    send(client, volume, choices, rejected)
    before = series_bible.list_entities(series)
    again = send(client, volume, choices, rejected).json()
    assert (again["accepted"], again["rejected"], again["moved"]) == (0, 0, [])
    assert series_bible.list_entities(series) == before
    assert len(backup.list_backups(volume)) == 1  # Nothing to do, so no backup is pushed out


def test_what_the_author_confirmed_is_never_rejected_or_edited(client, series, volume):
    found = ids(client, volume)
    for name in ("Mara", "Ivo"):
        bible.update_entity(volume, found[name], EntityUpdate(status="confirmed"))
    edit = {"id": found["Ivo"], "description": "Anders"}
    response = send(client, volume, [edit], [found["Mara"], found["Skarvik"]])
    assert (response.json()["accepted"], response.json()["rejected"]) == (0, 1)
    assert response.json()["skipped"] == [found["Ivo"], found["Mara"]]
    entries = in_series(series)
    assert entries["Mara"].description == "Fischerin" and entries["Ivo"].description == "Kapitän"
    assert bible.rejected_names(volume) == {"skarvik"}


def test_a_backup_is_made_first(client, volume, monkeypatch):
    states = []
    monkeypatch.setattr(backup, "auto_backup_safely", lambda slug: states.append(own(slug)))
    accept(client, volume)
    assert states == [{"Mara": "proposed", "Ivo": "proposed", "Skarvik": "proposed"}]


def test_refused_while_the_import_runs(client, series, monkeypatch):
    pending = hold(monkeypatch)
    slug = imported(client, series)
    bible.create_entity(slug, EntityCreate(**MARA, status="proposed"))
    assert review(client, slug)["running"]
    response = send(client, slug, [{"id": ids(client, slug)["Mara"]}])
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "book_import.running"
    assert own(slug) == {"Mara": "proposed"}
    pending[0]()
    assert not review(client, slug)["running"]
    accept(client, slug)


def test_a_book_without_a_series_keeps_the_entries(client, series, volume):
    client.delete(f"/api/series/{series}/volumes/{volume}")
    assert not review(client, volume)["in_series"]
    result = accept(client, volume, reject=["Ivo"])
    assert (result["accepted"], result["moved"]) == (2, [])
    assert own(volume) == {"Mara": "confirmed", "Skarvik": "confirmed"}
