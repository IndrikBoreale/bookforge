"""The author's rules in a translation (#482): those of a genre recipe arrive in English, the
author's own stay as they are and are named until they are translated."""

import pytest

from app.genres import service as genres

OWN = "Magie heißt „das Weben“."
NAMING = "Nordische Namen"


def recipe_rule(language: str) -> str:
    [rule] = next(r for r in genres.recipes(language) if r.id == "reverse_harem").settings.custom
    return rule


@pytest.fixture
def original(client) -> str:
    """A German reverse harem project with a rule of the recipe and one of the author."""
    settings = {"subgenre": "contemporary", "custom": [recipe_rule("de"), OWN], "disabled": ["hea"]}
    data = {"title": "Drei Herzen", "genre": "romance", "genre_settings": settings}
    slug = client.post("/api/projects", json=data).json()["slug"]
    client.patch(f"/api/projects/{slug}", json={"naming_rules": [NAMING]})
    return slug


def translate(client, slug: str) -> dict:
    response = client.post(f"/api/projects/{slug}/translations")
    assert response.status_code == 201, response.text
    return response.json()


def left(client, slug: str) -> tuple[list[str], list[str]]:
    overview = client.get(f"/api/projects/{slug}/translation").json()
    return overview["untranslated_rules"], overview["untranslated_naming_rules"]


def test_a_rule_of_a_recipe_arrives_in_the_language_of_the_translation(client, original):
    """No Claude call: without a key it would be an error."""
    before = client.get(f"/api/projects/{original}").json()
    project = translate(client, original)
    settings = project["genre_settings"]
    assert settings["custom"] == [recipe_rule("en"), OWN]
    assert settings == {**before["genre_settings"], "custom": settings["custom"]}
    assert client.get(f"/api/projects/{original}").json() == before


def test_the_rules_of_the_author_are_named_until_they_are_translated(client, original):
    project = translate(client, original)
    slug, settings = project["slug"], project["genre_settings"]
    assert left(client, slug) == ([OWN], [NAMING])
    settings["custom"] = [recipe_rule("en"), "Magic is called weaving."]
    client.patch(f"/api/projects/{slug}", json={"genre_settings": settings})
    assert left(client, slug) == ([], [NAMING])
    client.patch(f"/api/projects/{slug}", json={"naming_rules": []})
    assert left(client, slug) == ([], [])


def test_a_recipe_rule_the_author_changed_is_their_own(client, original):
    changed = recipe_rule("de") + " Und niemand stirbt."
    settings = {"subgenre": "contemporary", "custom": [changed]}
    client.patch(f"/api/projects/{original}", json={"genre_settings": settings})
    project = translate(client, original)
    assert project["genre_settings"]["custom"] == [changed]
    assert left(client, project["slug"])[0] == [changed]


def test_the_rules_of_a_series_come_along_too(client, original):
    """A volume has the rules of its series; the translation has them as its own."""
    client.post("/api/series", json={"title": "Herzen", "from_project": original})
    project = translate(client, original)
    assert project["genre_settings"]["custom"] == [recipe_rule("en"), OWN]
    assert left(client, project["slug"]) == ([OWN], [NAMING])
