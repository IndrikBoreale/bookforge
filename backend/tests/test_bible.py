def _create(client, slug, **data):
    return client.post(f"/api/projects/{slug}/bible", json=data)


def test_crud_entity(client, project):
    slug = project["slug"]
    created = _create(
        client,
        slug,
        type="character",
        name="  Mara   Lindqvist ",
        aliases=["Mara", "mara", ""],
        attributes={"Alter": "34"},
    )
    assert created.status_code == 201
    entity = created.json()
    assert entity["name"] == "Mara Lindqvist"
    assert entity["aliases"] == ["Mara"]
    assert entity["status"] == "confirmed"

    updated = client.patch(
        f"/api/projects/{slug}/bible/{entity['id']}", json={"description": "Leuchtturmwärterin"}
    ).json()
    assert updated["description"] == "Leuchtturmwärterin"
    assert updated["aliases"] == ["Mara"]

    _create(client, slug, type="place", name="Skarvik", status="proposed")
    places = client.get(f"/api/projects/{slug}/bible", params={"type": "place"}).json()
    assert [p["name"] for p in places] == ["Skarvik"]
    assert places[0]["status"] == "proposed"

    assert client.delete(f"/api/projects/{slug}/bible/{entity['id']}").status_code == 204
    assert client.get(f"/api/projects/{slug}/bible").json()[0]["name"] == "Skarvik"


def test_name_conflicts_across_names_and_aliases(client, project):
    slug = project["slug"]
    mara = _create(client, slug, type="character", name="Mara Lindqvist", aliases=["Mara"]).json()

    clash = _create(client, slug, type="place", name="mara")
    assert clash.status_code == 409
    detail = clash.json()["detail"]
    assert detail["code"] == "bible.name_conflict"
    assert detail["params"]["entity"] == "Mara Lindqvist"

    other = _create(client, slug, type="character", name="Jonas").json()
    renamed = client.patch(
        f"/api/projects/{slug}/bible/{other['id']}", json={"aliases": ["MARA LINDQVIST"]}
    )
    assert renamed.status_code == 409

    # Eigene Namen dürfen beim Update bleiben
    same = client.patch(f"/api/projects/{slug}/bible/{mara['id']}", json={"aliases": ["Mara"]})
    assert same.status_code == 200


def test_known_names(client, project):
    from app.bible.store import known_names

    slug = project["slug"]
    _create(client, slug, type="character", name="Mara Lindqvist", aliases=["Mara"])
    _create(client, slug, type="place", name="Skarvik")
    assert known_names(slug) == ["Mara", "Mara Lindqvist", "Skarvik"]
