"""Recipes that switch off or add rules, criteria linked to a rule, a subgenre's own version."""

import pytest

from app.generation.context import system_prompt
from app.genres import service
from app.projects.models import GENRES, Project
from app.projects.store import get_project

PRICE = "Every use of magic has a tangible price"
SOFT_PRICE = "Only a wonder that changes the course of the story"
PRICE_CHECK = "does any use of magic come without a tangible price"
SOFT_PRICE_CHECK = "does a wonder that changes the course of the story come without"
HAPPY_END = "The ending is happy"
HAPPY_END_CHECK = "keep moving toward a happy ending"


def _project(genre="fantasy", extras=(), **settings):
    return Project(
        slug="x",
        title="X",
        language="en",
        genre=genre,
        extra_genres=list(extras),
        genre_settings=settings,
    )


def _create(client, recipe_id, language="en"):
    """A project made from a recipe the way the new-project form does it."""
    listed = client.get("/api/genres/recipes", params={"language": language}).json()
    recipe = next(r for r in listed if r["id"] == recipe_id)
    settings = {k: v for k, v in recipe["settings"].items() if v is not None}
    body = {
        "title": recipe_id,
        "language": language,
        "genre": recipe["genre"],
        "extra_genres": list(recipe["extras"]),
        "genre_settings": {
            "subgenre": recipe["subgenre"],
            "extra_subgenres": {g: s for g, s in recipe["extras"].items() if s},
            **settings,
        },
    }
    created = client.post("/api/projects", json=body)
    assert created.status_code == 201, created.text
    return get_project(created.json()["slug"])


# --- Recipes ---------------------------------------------------------------


def test_erotica_needs_no_happy_end_until_the_author_wants_it(client):
    project = _create(client, "erotica")
    assert project.genre_settings.disabled == ["hea"]
    assert HAPPY_END not in system_prompt(project)
    assert HAPPY_END_CHECK not in service.review_section(project)
    # Consent is never tied to a rule that can be switched off
    assert "Consent:" in service.review_section(project)
    client.patch(f"/api/projects/{project.slug}", json={"genre_settings": {"disabled": []}})
    project = get_project(project.slug)
    assert HAPPY_END in system_prompt(project)
    assert HAPPY_END_CHECK in service.review_section(project)


def test_magical_realism_needs_no_price_of_magic(client):
    project = _create(client, "magical_realism")
    # Fantasy is mixed in, so its rules carry the genre in their key
    assert project.genre_settings.disabled == ["fantasy:magic_cost"]
    prompt, review = system_prompt(project), service.review_section(project)
    assert PRICE not in prompt and SOFT_PRICE not in prompt
    assert PRICE_CHECK not in review and SOFT_PRICE_CHECK not in review
    # The rules in the Story Bible still count
    assert "Magic consistency:" in review


@pytest.mark.parametrize(
    ("language", "rule"), [("de", "Mehrere Love Interests"), ("en", "Several love interests")]
)
def test_reverse_harem_is_contemporary_with_a_rule_for_several(client, language, rule):
    project = _create(client, "reverse_harem", language)
    assert project.genre_settings.subgenre == "contemporary"
    assert [c.startswith(rule) for c in project.genre_settings.custom] == [True]
    assert rule in system_prompt(project)


@pytest.mark.parametrize("language", service.LANGUAGES)
def test_recipes_only_switch_off_rules_they_bring(language):
    for r in service.recipes(language):
        project = _project(r.genre, r.extras, subgenre=r.subgenre)
        project.genre_settings.extra_subgenres = {g: s for g, s in r.extras.items() if s}
        keys = {
            service.disabled_key(project, genre, item.id)
            for genre, item in service._merged(project, "guidelines")
        }
        assert set(r.settings.disabled) <= keys, r.id


# --- Criteria linked to a rule -----------------------------------------------


@pytest.mark.parametrize("genre", GENRES)
def test_linked_criteria_name_an_existing_rule(genre):
    de, en = service.load(genre, "de"), service.load(genre, "en")
    for a, b in [(de, en), *zip(de.subgenres, en.subgenres, strict=True)]:
        links = [(c.id, c.rule, c.replaces) for c in a.review_criteria]
        assert links == [(c.id, c.rule, c.replaces) for c in b.review_criteria]
        assert [(g.id, g.replaces) for g in a.guidelines] == [
            (g.id, g.replaces) for g in b.guidelines
        ]
        rules = {g.id for g in a.guidelines}
        assert {rule for _, rule, _ in links if rule} <= rules
        assert not any(g.rule for g in a.guidelines)


def test_a_criterion_counts_only_while_its_rule_is_on():
    on = _project("romance")
    off = _project("romance", disabled=["hea"])
    assert HAPPY_END_CHECK in service.review_section(on)
    assert HAPPY_END_CHECK not in service.review_section(off)
    assert len(service.active_criteria(on)) == len(service.active_criteria(off)) + 1


def test_a_criterion_of_a_mixed_in_genre_follows_the_key_with_the_genre():
    mixed = _project("drama", ["romance"], disabled=["romance:hea"])
    assert HAPPY_END_CHECK not in service.review_section(mixed)
    # The plain key belongs to the main genre and switches off nothing of romance
    assert HAPPY_END_CHECK in service.review_section(
        _project("drama", ["romance"], disabled=["hea"])
    )


def test_a_subgenre_criterion_follows_the_rule_of_its_subgenre():
    on = _project(subgenre="litrpg")
    off = _project(subgenre="litrpg", disabled=["litrpg.quests_drive"])
    assert "Quest progress:" in service.review_section(on)
    assert "Quest progress:" not in service.review_section(off)


def test_the_same_criterion_of_another_genre_takes_over():
    """Both genres bring `info_dump`; without the rule of the first, that of the second counts."""
    project = _project("crime", ["fantasy"], disabled=["info_dosing"])
    review = service.review_section(project)
    assert "without conflict or questioning" not in review
    fantasy = next(c for c in service.load("fantasy", "en").review_criteria if c.id == "info_dump")
    assert fantasy.text.split("{")[0] in review


def test_no_review_section_without_criteria():
    rules = [g.id for g in service.load("historical", "en").guidelines]
    assert service.review_section(_project("historical", disabled=rules)) == ""


# --- A subgenre's own version of a rule ----------------------------------------


def test_mythic_fantasy_has_a_softer_price_of_magic():
    general, mythic = _project(subgenre="epic"), _project(subgenre="mythic")
    guidelines = service.active_guidelines(mythic)
    assert len(guidelines) == len(service.active_guidelines(general))
    assert any(SOFT_PRICE in g for g in guidelines)
    assert not any(PRICE in g for g in guidelines)
    review = service.review_section(mythic)
    assert SOFT_PRICE_CHECK in review and PRICE_CHECK not in review
    assert PRICE_CHECK in service.review_section(general)


@pytest.mark.parametrize(
    ("genre", "settings"),
    [
        ("fantasy", {"subgenre": "mythic", "disabled": ["magic_cost"]}),
        ("drama", {"extra_subgenres": {"fantasy": "mythic"}, "disabled": ["fantasy:magic_cost"]}),
    ],
)
def test_the_softer_price_is_switched_off_with_the_same_key(genre, settings):
    project = _project(genre, ["fantasy"], **settings)
    assert SOFT_PRICE not in service.prompt_section(project)
    assert PRICE not in service.prompt_section(project)
    assert SOFT_PRICE_CHECK not in service.review_section(project)
    assert PRICE_CHECK not in service.review_section(project)
