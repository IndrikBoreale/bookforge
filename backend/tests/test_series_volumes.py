"""Series (M7): review across volumes, removing volumes, shared glossary and genre mix."""

import json
import shutil

import pytest

from app.chapters import store as chapters
from app.errors import AppError
from app.llm import client as llm
from app.projects import store as projects
from app.series import removal
from tests.helpers import series as series_helpers
from tests.helpers.series import write_book

series = series_helpers.series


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


def test_a_volume_name_never_leads_out_of_the_projects_folder(series, project):
    root = projects.projects_root()
    shutil.copytree(root / project["slug"], root.parent / "outside")
    assert projects.stored("../outside") is None
    with pytest.raises(AppError) as error:
        removal.remove_volume(series["slug"], "../outside")
    assert error.value.detail["code"] == "series.volume_not_found"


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


def test_finished_volumes_count_fully_in_series_progress(client, series, project):
    s, first = series["slug"], project["slug"]
    write_book(first, ["Eins.", "Zwei."], approve=False)
    chapters.mark_approved(first, 1, "Zusammenfassung")
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Band 2"}).json()
    assert second["finished"] is False

    response = client.patch(f"/api/projects/{second['slug']}", json={"finished": True})
    assert response.status_code == 200, response.text
    assert response.json()["finished"] is True
    assert response.json()["series_overrides"] == []

    detail = client.get(f"/api/series/{s}").json()
    assert [v["finished"] for v in detail["volume_info"]] == [False, True]
    assert detail["progress"] == 0.75

    client.patch(f"/api/projects/{second['slug']}", json={"finished": False})
    assert client.get(f"/api/series/{s}").json()["progress"] == 0.25
