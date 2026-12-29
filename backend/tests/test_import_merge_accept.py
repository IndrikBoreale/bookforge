"""Accepting merged entries of an imported book (M34): what is stored for them, changes made
meanwhile, interruptions and copies of the project."""

from pathlib import Path

import pytest

from app.appendix import service as appendix
from app.appendix.models import StoredAppendix
from app.backup import auto as backup
from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate
from app.book_import import analysis, merging
from app.projects import store as projects
from app.story_data import ENTRIES
from tests.helpers import import_review as import_helpers
from tests.helpers.import_review import (
    END,
    accept_page,
    existing,
    imported,
    in_series,
    own,
    review,
    seen,
    send,
    shown,
    stop,
    together,
)
from tests.helpers.variants import add_rows, branch, rows

synchronous = import_helpers.synchronous
series = import_helpers.series
volume = import_helpers.volume

twice = import_helpers.twice

# --- Accepting -------------------------------------------------------------------------------


def test_accepting_merges_and_the_series_knows_one(client, series, volume, twice):
    page = together(client, volume, twice)
    assert client.get(f"/api/projects/{volume}/import").json()["to_review"] == 3
    waiting = client.get(f"/api/projects/{volume}/overview").json()["waiting"]
    assert {w["kind"]: w["count"] for w in waiting}["import_review"] == 3
    assert len(page["entries"]) == 3
    result = accept_page(client, volume)
    assert (result["accepted"], result["rejected"], result["skipped"]) == (3, 0, [])
    assert own(volume) == {} and bible.rejected_names(volume) == set()
    entry = in_series(series)["Ivo Brandt"]
    assert (entry.description, entry.first_chapter) == (END, 1)
    assert entry.aliases == ["Ivo", "Kapitän", "Käpt'n"]


def test_minor_entries_and_a_merged_one_are_rejected_as_a_whole(client, series, volume, twice):
    page = together(client, volume, twice, minor=True)
    assert shown(page)["Ivo Brandt"]["minor"]
    result = accept_page(client, volume, "Ivo Brandt")
    assert result["accepted"] == 2 and set(in_series(series)) == {"Mara", "Skarvik"}
    assert bible.rejected_names(volume) == {"ivo", "ivo brandt"}


def test_left_unmerged_they_stay_as_they_were(client, series, volume, twice):
    together(client, volume, twice)
    send(client, volume, [{"id": twice["Ivo"]}, {"id": twice["Ivo Brandt"]}])
    entries = in_series(series)
    assert entries["Ivo"].description == "Kapitän"
    assert entries["Ivo Brandt"].description == "Seemann"


def test_edits_of_a_merged_entry_win(client, series, volume, twice):
    together(client, volume, twice)
    choice = {"id": twice["Ivo"], "sources": [twice["Ivo"], twice["Ivo Brandt"]], "name": "Ivar"}
    assert send(client, volume, [choice]).status_code == 200
    assert in_series(series)["Ivar"].description == END


@pytest.mark.parametrize("name", ["Ivo", "Ivo Brandt"])
@pytest.mark.parametrize(
    "change", [{"description": "Vom Autor"}, {"status": "confirmed"}, None], ids=str
)
def test_one_changed_after_the_analysis_is_no_longer_merged(
    client, series, volume, twice, name, change
):
    """Before the page is loaded, and while the author decides on it."""
    together(client, volume, twice)
    sources = [twice["Ivo"], twice["Ivo Brandt"]]
    if change:
        bible.update_entity(volume, twice[name], EntityUpdate(**change))
    else:
        bible.delete_entity(volume, twice[name])
    entries = shown(review(client, volume))
    [other] = {"Ivo", "Ivo Brandt"} - {name}
    assert entries[other]["description"] == END and entries[other]["merged_from"] == []
    assert name not in entries or entries[name]["description"] == "Vom Autor"

    result = send(client, volume, [{"id": twice["Ivo"], "sources": sources}]).json()
    texts = {e.name: e.description for e in bible.list_entities(volume)}
    texts |= {n: e.description for n, e in in_series(series).items()}
    was = {"Ivo": "Kapitän", "Ivo Brandt": "Seemann"}[name]
    expected = change.get("description", was) if change else None
    assert texts.get(name) == expected
    assert other in texts
    still_there = {twice[n] for n in ("Ivo", "Ivo Brandt") if n != name or change}
    assert set(result["skipped"]) == still_there - {twice["Ivo"]}


def test_a_page_from_before_another_analysis_is_refused(client, series, volume, twice):
    old = review(client, volume)["analysed_at"]
    together(client, volume, twice)
    response = send(client, volume, [{"id": twice["Ivo"]}], analysed_at=old)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "book_import.analysis_changed"
    assert set(own(volume).values()) == {"proposed"}


# --- What the volume stores for both ---------------------------------------------------------


def test_everything_stored_follows_and_nothing_is_overwritten(client, series, volume, twice):
    ivo, brandt, mara = (twice[n] for n in ("Ivo", "Ivo Brandt", "Mara"))
    state = {"status": "proposed", "updated_at": "2026-01-01"}
    add_rows(
        volume,
        "entity_states",
        {"chapter": 1, "entity_id": ivo, "location": "Kai", "condition": "müde", **state},
        {"chapter": 1, "entity_id": brandt, "location": "Hafen", "knowledge": "Karte", **state},
        {"chapter": 2, "entity_id": ivo, "location": "Kai", **state},
        {"chapter": 2, "entity_id": brandt, "location": "See", "special": "x", **state}
        | {"status": "confirmed"},
        {"chapter": 3, "entity_id": brandt, "location": "Insel", **state},
    )
    relation = {"kind": "love", "chapter": 1, "proposed": 1}
    add_rows(
        volume,
        "relations",
        {**relation, "a_id": ivo, "b_id": brandt},
        {**relation, "a_id": ivo, "b_id": mara, "label": "alt"},
        {**relation, "a_id": mara, "b_id": brandt, "label": "neu"},
        {**relation, "a_id": brandt, "b_id": mara, "chapter": 2},
    )
    add_rows(volume, "chapter_questions", {"chapter": 1, "question": "?", "entity_id": brandt})
    texts = {ivo: "Kapitän.", brandt: "Seemann.", mara: "Fischerin."}
    appendix.store.save(volume, StoredAppendix(texts=texts, excluded=[mara, brandt]))

    together(client, volume, twice)
    accept_page(client, volume)
    stays, other = -in_series(series)["Ivo Brandt"].id, -in_series(series)["Mara"].id
    fields = "chapter, entity_id, location, condition, knowledge, special, status"
    assert rows(volume, f"SELECT {fields} FROM entity_states ORDER BY chapter") == [
        (1, stays, "Kai; Hafen", "müde", "Karte", "", "proposed"),
        (2, stays, "See", "", "", "x", "confirmed"),
        (3, stays, "Insel", "", "", "", "proposed"),
    ]
    found = rows(volume, "SELECT a_id, b_id, label, chapter FROM relations ORDER BY chapter")
    assert [({a, b}, *rest) for a, b, *rest in found] == [
        ({stays, other}, "alt; neu", 1),
        ({stays, other}, "", 2),
    ]
    assert rows(volume, "SELECT entity_id FROM chapter_questions") == [(stays,)]
    stored = appendix.store.load(volume)
    assert stored.texts == {stays: "Kapitän. Seemann.", other: "Fischerin."}
    assert stored.excluded == [other]


def test_every_place_with_entries_is_covered():
    """A new table with IDs of entries needs a rule here, too."""
    source = Path(merging.__file__).read_text("utf-8")
    assert [t for t in ENTRIES if t not in source] == []


@pytest.mark.parametrize("confirmed", ["Ivo", "Ivo Brandt"])
def test_the_names_in_a_translation_are_joined(client, series, volume, twice, confirmed):
    translation = client.post(f"/api/projects/{volume}/translations").json()["slug"]
    for name, english in (("Ivo", "Ivo"), ("Ivo Brandt", "Ivor")):
        status = "confirmed" if name == confirmed else "proposed"
        row = {"type": "character", "source_name": name, "name": english, "status": status}
        add_rows(translation, "glossary", {"source_id": twice[name], **row})
    together(client, volume, twice)
    accept_page(client, volume)
    [row] = rows(translation, "SELECT source_id, name, aliases, status FROM glossary")
    name, alias = ("Ivo", '["Ivor"]') if confirmed == "Ivo" else ("Ivor", '["Ivo"]')
    assert row == (-in_series(series)["Ivo Brandt"].id, name, alias, "confirmed")


@pytest.mark.parametrize("step", ["_states", "_relations"])
def test_accepting_twice_and_after_an_interruption(
    client, series, volume, twice, monkeypatch, step
):
    texts = {twice["Ivo"]: "Kapitän.", twice["Ivo Brandt"]: "Seemann."}
    appendix.store.save(volume, StoredAppendix(texts=texts))
    together(client, volume, twice)
    with monkeypatch.context() as patch:
        stop(patch, merging, step)
        with pytest.raises(RuntimeError):
            accept_page(client, volume)
    assert set(own(volume).values()) == {"proposed"} and len(own(volume)) == 4
    page = review(client, volume)
    accept_page(client, volume)
    before = in_series(series)
    choice = {"id": twice["Ivo"], "sources": [twice["Ivo"], twice["Ivo Brandt"]]}
    again = send(client, volume, [choice], analysed_at=page["analysed_at"]).json()
    assert (again["accepted"], again["moved"], again["skipped"]) == (0, [], [])
    assert in_series(series) == before
    assert list(appendix.store.load(volume).texts.values()) == ["Kapitän. Seemann."]


# --- Copies of the project -------------------------------------------------------------------


def test_a_plot_variant_does_not_copy_the_analysis(client, volume, twice):
    together(client, volume, twice)
    variant = branch(client, volume, branch_from=2)
    assert not (projects.project_dir(variant) / analysis.FILE).exists()
    assert review(client, variant)["analysed_at"] is None


def test_an_earlier_series_entry_is_untouched_by_the_merge(client, series):
    earlier = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band A"}).json()
    slug = imported(client, series)
    existing(series, slug, name="Runa", description="Alt")
    accept_page(client, slug)
    assert seen(series, earlier["slug"]) == {"Runa": "Alt"}


def test_what_was_edited_after_the_page_was_loaded_is_not_rejected(client, series, volume, twice):
    """Claude's "minor" deselects it, not the author."""
    page = together(client, volume, twice, minor=True)
    bible.update_entity(volume, twice["Ivo"], EntityUpdate(description="Vom Autor"))
    both = [twice["Ivo"], twice["Ivo Brandt"]]
    result = send(client, volume, reject=both, read_at=page["read_at"]).json()
    assert (result["rejected"], result["skipped"]) == (1, [twice["Ivo"]])
    assert bible.get_entity(volume, twice["Ivo"]).description == "Vom Autor"
    # Seen on the page as it is now, it can be
    page = review(client, volume)
    assert send(client, volume, reject=both, read_at=page["read_at"]).json()["rejected"] == 1


def test_two_confirmed_relationships_that_differ_both_stay(client, series, volume, twice):
    ivo, brandt, mara = (twice[n] for n in ("Ivo", "Ivo Brandt", "Mara"))
    add_rows(
        volume,
        "relations",
        {"a_id": ivo, "b_id": mara, "kind": "love", "chapter": 1, "proposed": 0},
        {"a_id": brandt, "b_id": mara, "kind": "enmity", "chapter": 1, "proposed": 0},
        {"a_id": brandt, "b_id": mara, "kind": "work", "chapter": 1, "proposed": 1},
    )
    together(client, volume, twice)
    accept_page(client, volume)
    assert rows(volume, "SELECT kind FROM relations ORDER BY id") == [("love",), ("enmity",)]


def test_the_entries_of_a_translation_become_one_too(client, series, volume, twice):
    translation = client.post(f"/api/projects/{volume}/translations").json()["slug"]
    for name, english in (("Ivo", "Ivo"), ("Ivo Brandt", "Ivor")):
        data = {"type": "character", "name": english, "description": f"{english}."}
        target = bible.create_entity(translation, EntityCreate(**data)).id
        row = {"type": "character", "source_name": name, "name": english, "status": "confirmed"}
        row |= {"source_id": twice[name], "target_entity_id": target, "description": f"{english}."}
        add_rows(translation, "glossary", row)
    together(client, volume, twice)
    accept_page(client, volume)
    [entity] = bible.list_entities(translation)
    assert (entity.name, entity.aliases, entity.description) == ("Ivo", ["Ivor"], "Ivo. Ivor.")
    # A later change of the name reaches the Bible again
    source = -in_series(series)["Ivo Brandt"].id
    url = f"/api/projects/{translation}/translation/glossary/{source}"
    assert client.patch(url, json={"name": "Captain Ivo"}).status_code == 200
    assert bible.list_entities(translation)[0].name == "Captain Ivo"


def test_no_analysis_starts_while_accepting(client, series, volume, twice, monkeypatch):
    together(client, volume, twice)
    held = []
    monkeypatch.setattr(
        backup, "auto_backup_safely", lambda slug: held.append(analysis.deciding.locked())
    )
    accept_page(client, volume)
    assert held == [True]
