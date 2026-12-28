import shutil

import pytest

from app import jsonfile
from app.bible import store as bible_store
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.generation import context
from app.llm import client as llm
from app.projects import store as projects
from app.series import recap
from tests.helpers import series as series_helpers
from tests.helpers.files import lock_reads
from tests.helpers.long_book import big_bible
from tests.helpers.series import write_book
from tests.workflow import accept

series = series_helpers.series


def test_standalone_project_unchanged(client, project):
    data = client.get(f"/api/projects/{project['slug']}").json()
    assert data["series"] is None and data["volume"] is None
    assert data["series_overrides"] == []
    assert client.get("/api/series").json() == []


def test_create_series_from_project(client, series, project):
    assert series["volumes"] == [project["slug"]]
    assert series["genre"] == "fantasy" and series["language"] == "de"
    assert series["naming_rules"] == ["Nordische Namen"]
    vol = client.get(f"/api/projects/{project['slug']}").json()
    assert vol["series"] == "kuestensaga" and vol["volume"] == 1
    assert series["volume_info"][0]["title"] == "Die Nebelküste"


def test_series_requires_genre_without_project(client):
    response = client.post("/api/series", json={"title": "Leer"})
    assert response.json()["detail"]["code"] == "series.genre_required"
    response = client.post("/api/series", json={"title": "Leer", "genre": "scifi"})
    assert response.status_code == 201
    assert response.json()["volumes"] == []


def test_shared_settings_and_overrides(client, series, project):
    slug = project["slug"]
    client.patch(f"/api/series/{series['slug']}", json={"naming_rules": ["Kurze Namen"]})
    assert client.get(f"/api/projects/{slug}").json()["naming_rules"] == ["Kurze Namen"]

    # A volume that changes a shared field overrides it for itself
    data = client.patch(f"/api/projects/{slug}", json={"naming_rules": ["Eigene"]}).json()
    assert data["naming_rules"] == ["Eigene"]
    assert data["series_overrides"] == ["naming_rules"]
    client.patch(f"/api/series/{series['slug']}", json={"naming_rules": ["Neu"]})
    assert client.get(f"/api/projects/{slug}").json()["naming_rules"] == ["Eigene"]

    # Saving unchanged shared values doesn't create overrides
    style = client.get(f"/api/projects/{slug}").json()["style"]
    assert client.patch(f"/api/projects/{slug}", json={"style": style}).json()[
        "series_overrides"
    ] == ["naming_rules"]

    # Genre and language are fixed by the series
    response = client.patch(f"/api/projects/{slug}", json={"genre": "scifi"})
    assert response.json()["detail"]["code"] == "series.shared_setting"

    # Reset to the series value
    data = client.post(f"/api/series/{series['slug']}/volumes/{slug}/reset", json={}).json()
    assert data["naming_rules"] == ["Neu"] and data["series_overrides"] == []

    # Adopt the volume's own value for the whole series
    client.patch(f"/api/projects/{slug}", json={"naming_rules": ["Für alle"]})
    adopted = client.post(f"/api/series/{series['slug']}/volumes/{slug}/adopt", json={}).json()
    assert adopted["naming_rules"] == ["Für alle"]
    assert adopted["volume_info"][0]["overrides"] == []


def test_add_existing_project_keeps_its_settings(client, series):
    other = client.post("/api/projects", json={"title": "Zweiter Band", "genre": "fantasy"}).json()
    client.patch(f"/api/projects/{other['slug']}", json={"naming_rules": ["Andere"]})
    detail = client.post(
        f"/api/series/{series['slug']}/volumes", json={"project": other["slug"]}
    ).json()
    assert detail["volumes"][1] == other["slug"]
    assert detail["volume_info"][1]["overrides"] == ["naming_rules"]
    vol = client.get(f"/api/projects/{other['slug']}").json()
    assert vol["volume"] == 2 and vol["naming_rules"] == ["Andere"]

    # Not twice, no other genre, no translation
    again = client.post(f"/api/series/{series['slug']}/volumes", json={"project": other["slug"]})
    assert again.json()["detail"]["code"] == "series.already_volume"
    scifi = client.post("/api/projects", json={"title": "SF", "genre": "scifi"}).json()
    response = client.post(f"/api/series/{series['slug']}/volumes", json={"project": scifi["slug"]})
    assert response.json()["detail"]["code"] == "series.genre_mismatch"


def test_reorder_volumes(client, series):
    second = client.post(
        f"/api/series/{series['slug']}/volumes/next", json={"title": "Band Zwei"}
    ).json()
    order = [second["slug"], series["volumes"][0]]
    detail = client.patch(f"/api/series/{series['slug']}", json={"volumes": order}).json()
    assert detail["volumes"] == order
    bad = client.patch(f"/api/series/{series['slug']}", json={"volumes": ["x"]})
    assert bad.json()["detail"]["code"] == "series.volumes_mismatch"


def test_series_bible_promotion_and_overrides(client, series, project):
    first = project["slug"]
    s = series["slug"]
    # Promote volume 1's entry into the series Bible
    result = client.post(f"/api/series/{s}/volumes/{first}/promote").json()
    assert result == {"promoted": ["Mara Lindqvist"], "conflicts": []}
    assert client.get(f"/api/projects/{first}/bible").json() == []
    entries = client.get(f"/api/series/{s}/bible").json()
    assert entries[0]["name"] == "Mara Lindqvist" and entries[0]["first_volume"] == 1
    mara = entries[0]["id"]

    # Start volume 2 from volume 1; volume 1 recap is generated on the way
    llm.set_llm(lambda **kw: "Rückblick auf Band 1.")
    write_book(first, ["Mara zündet das Licht an."])
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Das Nebelmeer"}).json()
    assert second["volume"] == 2 and second["genre"] == "fantasy"
    detail = client.get(f"/api/series/{s}").json()
    assert detail["volume_info"][0]["summary"] == "Rückblick auf Band 1."
    assert detail["volume_info"][0]["summary_generated"] is True

    # Series names are known in volume 2 and can't be created twice
    assert "Mara" in bible_store.known_names(second["slug"])
    dup = client.post(
        f"/api/projects/{second['slug']}/bible", json={"type": "character", "name": "Mara"}
    )
    assert dup.json()["detail"]["code"] == "series.name_conflict"

    # Volume 2 overrides Mara's description for its time
    client.put(
        f"/api/series/{s}/bible/{mara}/overrides/{second['slug']}",
        json={"description": "Hat ihr Augenlicht verloren."},
    )
    v1 = client.get(f"/api/series/{s}/volumes/{first}/bible").json()
    v2 = client.get(f"/api/series/{s}/volumes/{second['slug']}/bible").json()
    assert v1[0]["description"] == "" and v1[0]["override_from"] is None
    assert v2[0]["description"] == "Hat ihr Augenlicht verloren."
    assert v2[0]["override_from"] == second["slug"]

    # A volume 2 entry is not visible in volume 1
    client.post(
        f"/api/series/{s}/bible", json={"type": "place", "name": "Nebelmeer", "first_volume": 2}
    )
    assert [e["name"] for e in client.get(f"/api/series/{s}/volumes/{first}/bible").json()] == [
        "Mara Lindqvist"
    ]

    # Context for volume 2: recap of volume 1 and the series Bible with the override
    project2 = projects.get_project(second["slug"])
    system = context.system_prompt(project2)
    assert "Band 2 der Reihe „Küstensaga“" in system
    assert "Rückblick auf Band 1." in system
    assert "Mara Lindqvist" in system and "Hat ihr Augenlicht verloren." in system
    assert "Nebelmeer" in system
    # Volume 1 sees no recap
    assert "Rückblick" not in context.system_prompt(projects.get_project(first))


def test_always_include_series_entries_go_into_every_chapter_prompt(client, series, project):
    slug = project["slug"]
    s = series["slug"]
    # The flag travels with an entry promoted from the volume Bible
    mara = client.get(f"/api/projects/{slug}/bible").json()[0]
    client.patch(f"/api/projects/{slug}/bible/{mara['id']}", json={"always_include": True})
    client.post(f"/api/series/{s}/volumes/{slug}/promote")
    assert client.get(f"/api/series/{s}/bible").json()[0]["always_include"] is True
    # Create and patch round trip
    rule = client.post(
        f"/api/series/{s}/bible", json={"type": "term", "name": "Nebelpakt", "always_include": True}
    ).json()
    assert rule["always_include"] is True
    url = f"/api/series/{s}/bible/{rule['id']}"
    assert client.patch(url, json={"always_include": False}).json()["always_include"] is False
    assert client.patch(url, json={"always_include": True}).json()["always_include"] is True
    # A long Bible: a chapter whose plan names neither still gets both
    big_bible(slug)
    chapters.create_chapter(slug, ChapterCreate(brief="Figur07 wartet am Hafen."))
    text = context.chapter_bible_text(projects.get_project(slug), 1)
    assert "**Nebelpakt**" in text and "**Mara Lindqvist**" in text and "**Figur07**" in text
    assert "**Figur08**" not in text


def test_chapter_approval_promotes_entities(client, series, project):
    s = series["slug"]
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate(title="Eins"))
    chapters.add_version(slug, 1, "Jonas wartet am Hafen von Skarvik.", "generated")
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "place", "name": "Skarvik", "first_chapter": 1, "status": "proposed"},
    )
    llm.set_llm(lambda **kw: "Kapitelzusammenfassung.")
    response = accept(client, slug, 1)
    assert response.status_code == 200, response.text
    names = [e["name"] for e in client.get(f"/api/series/{s}/bible").json()]
    assert "Skarvik" in names
    assert [e["name"] for e in client.get(f"/api/projects/{slug}/bible").json()] == [
        "Mara Lindqvist"
    ]


def test_recap_fallback_and_manual_summary(client, series, project):
    s = series["slug"]
    write_book(project["slug"], ["Text eins."])
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Band 2"}).json()
    # Without an API key generating fails; the recap falls back to chapter summaries
    system = context.system_prompt(projects.get_project(second["slug"]))
    assert f"Zusammenfassung {project['slug']} 1" in system

    detail = client.put(
        f"/api/series/{s}/volumes/{project['slug']}/summary", json={"summary": "Eigener Text."}
    ).json()
    assert detail["volume_info"][0]["summary"] == "Eigener Text."
    assert detail["volume_info"][0]["summary_outdated"] is False
    assert "Eigener Text." in context.system_prompt(projects.get_project(second["slug"]))


# --- Files that are gone or cannot be read ------------------------------------------------


@pytest.fixture
def two_series(client) -> tuple[str, str]:
    made = [client.post("/api/series", json={"title": t, "genre": "fantasy"}) for t in "AB"]
    return tuple(response.json()["slug"] for response in made)


def _delete_before_read(monkeypatch, slug: str) -> None:
    """Another request deletes the series at the moment its file is to be read."""
    real = jsonfile.read_text

    def read_text(path):
        if path.parent.name == slug:
            shutil.rmtree(path.parent, ignore_errors=True)
        return real(path)

    monkeypatch.setattr(jsonfile, "read_text", read_text)


def test_listing_leaves_out_a_series_deleted_meanwhile(client, two_series, monkeypatch):
    gone, kept = two_series
    _delete_before_read(monkeypatch, gone)
    assert [s["slug"] for s in client.get("/api/series").json()] == [kept]


def test_a_series_deleted_meanwhile_is_not_found(client, two_series, monkeypatch):
    gone, _kept = two_series
    _delete_before_read(monkeypatch, gone)
    response = client.get(f"/api/series/{gone}")
    assert response.status_code == 404
    assert response.json()["detail"] == {"code": "series.not_found", "params": {"slug": gone}}


@pytest.mark.parametrize("url", ["/api/series", "/api/series/{slug}"])
def test_a_series_that_cannot_be_read_is_an_error(client, two_series, monkeypatch, url):
    """Neither "not found" nor silently missing from the list."""
    lock_reads(monkeypatch, "series.yaml", times=float("inf"))
    with pytest.raises(PermissionError):
        client.get(url.format(slug=two_series[0]))


def test_the_series_page_leaves_out_only_a_missing_volume(client, series, project, monkeypatch):
    s, slug = series["slug"], project["slug"]
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Band 2"}).json()["slug"]
    shutil.rmtree(projects.project_dir(slug))
    [volume] = client.get(f"/api/series/{s}").json()["volume_info"]
    assert (volume["slug"], volume["number"]) == (second, 2)
    lock_reads(monkeypatch, "project.yaml", times=float("inf"))
    found = client.get(f"/api/series/{s}").json()
    # Named as "cannot be opened", never as gone
    assert found["volume_info"] == []
    assert {"number": 2, "slug": second, "files_here": True} in found["missing_volumes"]


def test_the_series_page_leaves_out_a_volume_that_goes_away_meanwhile(
    client, series, project, monkeypatch
):
    """An import replaces it at this moment."""
    real = jsonfile.read_text

    def read_text(path):
        if path.name == "project.yaml":
            raise FileNotFoundError(path)
        return real(path)

    monkeypatch.setattr(jsonfile, "read_text", read_text)
    assert client.get(f"/api/series/{series['slug']}").json()["volume_info"] == []


@pytest.mark.parametrize("error", ["missing", "unreadable"])
def test_a_volume_left_out_of_the_recap_is_logged(
    client, series, project, monkeypatch, caplog, error
):
    s, slug = series["slug"], project["slug"]
    write_book(slug, ["Text eins."])
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Band 2"}).json()["slug"]
    volume = projects.get_project(second)
    caplog.clear()
    if error == "missing":
        shutil.rmtree(projects.project_dir(slug))
    else:
        lock_reads(monkeypatch, "project.yaml", times=float("inf"))
    assert f"Zusammenfassung {slug} 1" not in recap.recap_text(volume)
    [record] = [r for r in caplog.records if r.name == "app.series.recap"]
    assert slug in record.getMessage()
    assert (record.levelname == "ERROR") == (error == "unreadable") == bool(record.exc_info)
