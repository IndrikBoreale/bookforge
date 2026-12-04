"""M9.2: subgenre rules, the romance spice level and the style model family per genre."""

from app.autopilot import review as autopilot_review
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.finetune import dataset
from app.generation.context import system_prompt
from app.genres import service
from app.projects.models import Project
from app.projects.store import get_project


def _litrpg(language="en", **settings):
    gs = {"subgenre": "litrpg", **settings}
    return Project(slug="x", title="X", genre="fantasy", language=language, genre_settings=gs)


def test_subgenre_rules_follow_the_genre_items():
    project = _litrpg()
    guidelines = service.active_guidelines(project)
    fantasy = service.load("fantasy", "en")
    assert len(guidelines) == len(fantasy.guidelines) + 6
    assert any("system message" in g for g in guidelines[len(fantasy.guidelines) :])
    assert "Quest progress" in service.review_section(project)
    assert "Quest log" in service.bible_section(project)
    assert "game terms" in service.prompt_section(project)
    # Without the subgenre none of it applies
    plain = Project(slug="y", title="Y", genre="fantasy", language="en")
    assert len(service.active_guidelines(plain)) == len(fantasy.guidelines)
    assert "Quest log" not in service.bible_section(plain)


def test_subgenre_rules_can_be_disabled():
    project = _litrpg(disabled=["litrpg.system_format", "senses"])
    guidelines = service.active_guidelines(project)
    assert not any("fixed format" in g for g in guidelines)
    assert any("Stats, levels" in g for g in guidelines)


def test_subgenre_rules_of_a_mixed_in_genre(client, project):
    slug = project["slug"]
    patched = client.patch(
        f"/api/projects/{slug}",
        json={
            "extra_genres": ["scifi"],
            "genre_settings": {
                "extra_subgenres": {"scifi": "gamelit"},
                "disabled": ["scifi:gamelit.game_reality"],
            },
        },
    )
    assert patched.status_code == 200
    p = get_project(slug)
    guidelines = service.active_guidelines(p)
    gamelit = next(s for s in service.load("scifi", "de").subgenres if s.id == "gamelit")
    texts = {g.id: g.text for g in gamelit.guidelines}
    assert texts["system_format"] in guidelines
    assert texts["game_reality"] not in guidelines
    assert "Spielregeln und ihre Verbindung" in service.bible_section(p)


def test_spice_level_fills_romance_guidelines(client):
    created = client.post(
        "/api/projects",
        json={"title": "Herzklopfen", "genre": "romance", "genre_settings": {"spice": "clean"}},
    ).json()
    assert created["genre_settings"]["spice"] == "clean"
    p = get_project(created["slug"])
    prompt = system_prompt(p)
    assert "hinter verschlossener Tür" in prompt and "{spice}" not in prompt
    assert "{spice}" not in service.review_section(p)
    explicit = p.model_copy(
        update={"genre_settings": p.genre_settings.model_copy(update={"spice": "explicit"})}
    )
    assert "Explizite Sexszenen" in service.prompt_section(explicit)
    bad = client.patch(
        f"/api/projects/{created['slug']}", json={"genre_settings": {"spice": "extreme"}}
    )
    assert bad.status_code == 422


def test_style_family_per_genre():
    assert service.family_of("fantasy") == "fantasy"
    assert service.family_of("scifi") == "scifi"
    assert service.family_of("crime") is None
    assert service.style_family(Project(slug="x", title="X")) is None
    mixed = Project(slug="y", title="Y", genre="crime", extra_genres=["fantasy"])
    # The main genre decides the family
    assert service.style_family(mixed) is None


def test_genre_without_family_skips_the_style_model(client):
    slug = client.post("/api/projects", json={"title": "Tatort", "genre": "crime"}).json()["slug"]
    response = client.post(f"/api/projects/{slug}/style-rewrite", json={"text": "x"})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "style_model.no_family"
    assert autopilot_review.style_scores(get_project(slug), "Ein Absatz.") is None


def test_dataset_counts_only_projects_of_the_family(client):
    before = "Der Himmel war sehr grau und schwer über dem alten Hafen der Stadt."
    after = "Grau und schwer lag der Himmel über dem alten Hafen der Stadt."
    for title, genre in (("Drachen", "fantasy"), ("Tatort", "crime")):
        slug = client.post("/api/projects", json={"title": title, "genre": genre}).json()["slug"]
        chapters.create_chapter(slug, ChapterCreate())
        chapters.add_version(slug, 1, before, "generated")
        chapters.add_version(slug, 1, after, "edited")
        chapters.mark_approved(slug, 1, "")
    assert len(dataset.correction_pairs("de", "fantasy")) == 1
    assert dataset.correction_pairs("de", "scifi") == []
    # Own texts of a genre without a family count for no style model
    files = [("files", ("eigen.txt", ("Ein Satz über das Meer. " * 200).encode()))]
    item = client.post("/api/library", files=files, data={"kind": "own"}).json()[0]
    client.patch(f"/api/library/{item['id']}", json={"genre": "crime"})
    assert not any(s.item_id == item["id"] for s in dataset.own_sources("de", "fantasy"))
    client.patch(f"/api/library/{item['id']}", json={"genre": "fantasy"})
    assert any(s.item_id == item["id"] for s in dataset.own_sources("de", "fantasy"))
