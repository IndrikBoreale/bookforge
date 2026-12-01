import json

import pytest

from app.bible import store as bible_store
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.generation import context
from app.llm import client as llm
from app.projects import store as projects
from tests.workflow import accept


def write_book(slug, texts, approve=True):
    for i, text in enumerate(texts, start=1):
        chapters.create_chapter(slug, ChapterCreate(title=f"T{i}"))
        chapters.add_version(slug, i, text, "generated")
        if approve:
            chapters.mark_approved(slug, i, f"Zusammenfassung {slug} {i}")


@pytest.fixture
def series(client, project):
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"naming_rules": ["Nordische Namen"]})
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    )
    response = client.post("/api/series", json={"title": "Küstensaga", "from_project": slug})
    assert response.status_code == 201, response.text
    return response.json()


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


def test_review_checks_earlier_volumes(client, series, project):
    s = series["slug"]
    write_book(project["slug"], ["Mara verliert den Schlüssel."])
    client.put(
        f"/api/series/{s}/volumes/{project['slug']}/summary", json={"summary": "Mara ist blind."}
    )
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Band 2"}).json()
    write_book(second["slug"], ["Mara sieht das Meer."])
    prompts = []

    def fake(**kw):
        prompts.append(kw["prompt"])
        return json.dumps(
            {
                "findings": [
                    {
                        "category": "earlier_volume",
                        "severity": "high",
                        "chapters": [1],
                        "quote": "Mara sieht das Meer.",
                        "explanation": "In Band 1 erblindet.",
                        "suggestion": "Anpassen.",
                    }
                ]
            }
        )

    llm.set_llm(fake)
    report = client.post(
        f"/api/projects/{second['slug']}/book/review", json={"continuity": True}
    ).json()
    assert report["continuity"][0]["category"] == "earlier_volume"
    assert "Mara ist blind." in prompts[0] and "earlier_volume" in prompts[0]


def test_remove_volume_and_delete_series(client, series, project):
    s = series["slug"]
    slug = project["slug"]
    client.post(f"/api/series/{s}/volumes/{slug}/promote")
    client.patch(f"/api/series/{s}", json={"naming_rules": ["Seriell"]})
    assert client.delete(f"/api/series/{s}/volumes/{slug}").status_code == 204
    data = client.get(f"/api/projects/{slug}").json()
    assert data["series"] is None
    # Keeps the effective settings and the series entries it could see
    assert data["naming_rules"] == ["Seriell"]
    assert [e["name"] for e in client.get(f"/api/projects/{slug}/bible").json()] == [
        "Mara Lindqvist"
    ]
    assert client.delete(f"/api/series/{s}").status_code == 204
    assert client.get(f"/api/series/{s}").json()["detail"]["code"] == "series.not_found"


def test_translation_glossary_shared_across_series(client, series, project):
    s = series["slug"]
    first = project["slug"]
    client.post(f"/api/series/{s}/volumes/{first}/promote")
    client.post(f"/api/projects/{first}/bible", json={"type": "place", "name": "Schwarzwald"})
    write_book(first, ["Mara im Schwarzwald."])
    client.put(f"/api/series/{s}/volumes/{first}/summary", json={"summary": "x"})
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Band 2"}).json()
    write_book(second["slug"], ["Mara am Meer."])

    def fake(**kw):
        entries = []
        for line in kw["prompt"].splitlines():
            if line.startswith("- source_id"):
                sid = int(line.split()[2])
                name = line.split(" | ")[2].split(" (")[0].split(":")[0]
                entries.append(
                    {
                        "source_id": sid,
                        "name": "Mara L." if name == "Mara Lindqvist" else name,
                        "aliases": [],
                        "description": "",
                        "keep": False,
                        "reason": "",
                    }
                )
        fake.prompts.append(kw["prompt"])
        return json.dumps({"entries": entries})

    fake.prompts = []
    llm.set_llm(fake)
    t1 = client.post(f"/api/projects/{first}/translations").json()["slug"]
    glossary = client.post(f"/api/projects/{t1}/translation/glossary").json()
    mara = next(e for e in glossary if e["source_name"] == "Mara Lindqvist")
    assert mara["source_id"] < 0
    client.patch(
        f"/api/projects/{t1}/translation/glossary/{mara['source_id']}",
        json={"name": "Mara Lindquist", "status": "confirmed"},
    )

    t2 = client.post(f"/api/projects/{second['slug']}/translations").json()["slug"]
    glossary2 = client.post(f"/api/projects/{t2}/translation/glossary").json()
    mara2 = next(e for e in glossary2 if e["source_name"] == "Mara Lindqvist")
    assert mara2["name"] == "Mara Lindquist" and mara2["status"] == "confirmed"
    # Claude wasn't asked about Mara again
    assert len(fake.prompts) == 1


def test_genre_mix_is_shared_and_overridable(client):
    mixed = client.post(
        "/api/projects", json={"title": "LitRPG", "genre": "fantasy", "extra_genres": ["scifi"]}
    ).json()
    series = client.post(
        "/api/series", json={"title": "Systemsaga", "from_project": mixed["slug"]}
    ).json()
    assert series["extra_genres"] == ["scifi"]
    second = client.post(
        f"/api/series/{series['slug']}/volumes/next", json={"title": "Level Zwei"}
    ).json()
    assert second["extra_genres"] == ["scifi"]

    data = client.patch(f"/api/projects/{second['slug']}", json={"extra_genres": []}).json()
    assert data["extra_genres"] == [] and data["series_overrides"] == ["extra_genres"]
    assert client.get(f"/api/projects/{mixed['slug']}").json()["extra_genres"] == ["scifi"]
    # The main genre is dropped from the mix of the series
    updated = client.patch(
        f"/api/series/{series['slug']}", json={"extra_genres": ["fantasy", "scifi"]}
    ).json()
    assert updated["extra_genres"] == ["scifi"]
