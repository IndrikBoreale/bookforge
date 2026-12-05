import httpx
import pytest
import yaml

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.errors import AppError
from app.finetune import dataset
from app.generation.context import system_prompt
from app.genres import service
from app.projects.models import Project
from app.projects.store import get_project


def _strip_genre(tmp_path, slug, remove=True):
    """Make the project YAML look like an older project without a genre."""
    path = tmp_path / "data" / "projects" / slug / "project.yaml"
    data = yaml.safe_load(path.read_text("utf-8"))
    if remove:
        del data["genre"], data["genre_settings"]
    else:
        data["genre"] = None
    path.write_text(yaml.safe_dump(data, allow_unicode=True), "utf-8")


def _ids(items):
    return [i.id for i in items]


@pytest.mark.parametrize("genre", service.GENRES)
@pytest.mark.parametrize("language", ["de", "en"])
def test_yaml_file_is_complete(genre, language):
    info = service.load(genre, language)
    assert info.description and info.label
    assert len(info.subgenres) >= 3
    assert len(info.guidelines) >= 10
    assert len(info.review_criteria) >= 6
    assert info.bible_hints and info.language_notes
    assert set(info.anglicisms) == {"low", "medium", "high"}
    lists = [info.subgenres, info.guidelines, info.review_criteria]
    lists += [x for s in info.subgenres for x in (s.guidelines, s.review_criteria)]
    for items in lists:
        assert len(_ids(items)) == len(set(_ids(items)))
    texts = [i.text for items in lists[1:] for i in items]
    for text in texts:
        # Only the known placeholders, so _fill leaves no braces behind
        rest = text.replace("{info_dump_words}", "").replace("{spice}", "")
        assert "{" not in rest and "}" not in rest, text


@pytest.mark.parametrize("genre", service.GENRES)
def test_yaml_files_are_aligned(genre):
    de, en = service.load(genre, "de"), service.load(genre, "en")
    # Same IDs in both languages so project settings fit translations
    assert de.style_family == en.style_family
    assert _ids(de.subgenres) == _ids(en.subgenres)
    assert _ids(de.guidelines) == _ids(en.guidelines)
    assert _ids(de.review_criteria) == _ids(en.review_criteria)
    for sub_de, sub_en in zip(de.subgenres, en.subgenres, strict=True):
        assert _ids(sub_de.guidelines) == _ids(sub_en.guidelines)
        assert _ids(sub_de.review_criteria) == _ids(sub_en.review_criteria)
        assert len(sub_de.bible_hints) == len(sub_en.bible_hints)


def test_genre_is_required_on_create(client):
    assert client.post("/api/projects", json={"title": "Ohne Genre"}).status_code == 422
    bad = client.post("/api/projects", json={"title": "Sachbuch", "genre": "nonfiction"})
    assert bad.status_code == 422


def test_project_defaults_and_genre_api(client, project):
    assert project["genre"] == "fantasy"
    assert project["genre_settings"]["info_dump_words"] == 120
    assert project["genre_settings"]["anglicisms"] == "medium"
    genres = client.get("/api/genres").json()
    assert [g["id"] for g in genres] == list(service.GENRES)
    scifi = client.get("/api/genres/scifi", params={"language": "en"}).json()
    assert scifi["label"] == "Science Fiction"
    assert any(s["id"] == "cyberpunk" for s in scifi["subgenres"])


def test_legacy_project_without_genre_still_loads(client, project, tmp_path):
    slug = project["slug"]
    _strip_genre(tmp_path, slug)
    legacy = client.get(f"/api/projects/{slug}").json()
    assert legacy["genre"] is None
    assert "Genre-Richtlinien" not in system_prompt(get_project(slug))
    # The style model needs a genre
    response = client.post(f"/api/projects/{slug}/style-rewrite", json={"text": "x"})
    assert response.json()["detail"]["code"] == "project.genre_missing"
    fixed = client.patch(f"/api/projects/{slug}", json={"genre": "scifi"}).json()
    assert fixed["genre"] == "scifi"


def test_settings_validation_and_genre_switch(client, project):
    slug = project["slug"]
    bad = client.patch(f"/api/projects/{slug}", json={"genre_settings": {"subgenre": "cyberpunk"}})
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "genre.unknown_subgenre"
    ok = client.patch(
        f"/api/projects/{slug}",
        json={"genre_settings": {"subgenre": "grimdark", "disabled": ["senses"]}},
    ).json()
    assert ok["genre_settings"]["subgenre"] == "grimdark"
    # Changing the genre resets subgenre and deselected guidelines
    switched = client.patch(f"/api/projects/{slug}", json={"genre": "scifi"}).json()
    assert switched["genre_settings"]["subgenre"] is None
    assert switched["genre_settings"]["disabled"] == []
    too_small = client.patch(
        f"/api/projects/{slug}", json={"genre_settings": {"info_dump_words": 5}}
    )
    assert too_small.status_code == 422


def test_prompt_section_respects_settings(client, project):
    slug = project["slug"]
    client.patch(
        f"/api/projects/{slug}",
        json={
            "genre_settings": {
                "subgenre": "grimdark",
                "anglicisms": "low",
                "info_dump_words": 90,
                "disabled": ["senses"],
                "custom": ["Magie heißt in dieser Welt nur „das Weben“."],
            }
        },
    )
    prompt = system_prompt(get_project(slug))
    assert "## Genre-Richtlinien" in prompt
    assert "Grimdark:" in prompt
    assert "über 90 Wörter" in prompt and "{info_dump_words}" not in prompt
    assert "zwei konkreten Sinneseindrücken" not in prompt
    assert "„das Weben“" in prompt
    assert "Anglizismen vermeiden" in prompt
    # The genre section comes before script and Bible (stable cache prefix)
    assert prompt.index("## Genre-Richtlinien") < prompt.index("## Script")


def test_review_and_bible_sections():
    project = Project(slug="x", title="X", genre="scifi")
    assert "Novum-Kohärenz" in service.review_section(project)
    assert "Überlichtregeln" in service.bible_section(project)
    assert service.review_section(Project(slug="y", title="Y")) == ""


def test_translation_needs_genre(client, project, tmp_path):
    _strip_genre(tmp_path, project["slug"], remove=False)
    response = client.post(f"/api/projects/{project['slug']}/translations")
    assert response.json()["detail"]["code"] == "project.genre_missing"


def test_learned_rules_by_genre(client, project):
    def add(text, genre=None):
        body = {"language": "de", "text": text}
        if genre:
            body["genre"] = genre
        return client.post("/api/learning/rules", json=body).json()

    add("Allgemeine Regel.")
    add("Nur für Fantasy.", "fantasy")
    scifi = add("Nur für SciFi.", "scifi")
    prompt = system_prompt(get_project(project["slug"]))
    assert "Allgemeine Regel." in prompt and "Nur für Fantasy." in prompt
    assert "Nur für SciFi." not in prompt
    listed = client.get("/api/learning/rules", params={"genre": "fantasy"}).json()
    assert {r["text"] for r in listed} == {"Allgemeine Regel.", "Nur für Fantasy."}
    general = client.patch(f"/api/learning/rules/{scifi['id']}", json={"genre": "general"})
    assert general.json()["genre"] is None
    assert "Nur für SciFi." in system_prompt(get_project(project["slug"]))


def test_dataset_filters_by_genre(client):
    before = "Der Himmel war sehr grau und schwer über dem alten Hafen der Stadt."
    after = "Grau und schwer lag der Himmel über dem alten Hafen der Stadt."
    for title, genre in (("Drachen", "fantasy"), ("Sterne", "scifi")):
        slug = client.post("/api/projects", json={"title": title, "genre": genre}).json()["slug"]
        chapters.create_chapter(slug, ChapterCreate())
        chapters.add_version(slug, 1, before, "generated")
        chapters.add_version(slug, 1, after, "edited")
        chapters.mark_approved(slug, 1, "")
    assert len(dataset.correction_pairs("de", "fantasy")) == 1
    assert len(dataset.correction_pairs("de", "scifi")) == 1

    # Own texts: with a genre only there, without a genre for both
    files = [("files", ("eigen.txt", ("Ein Satz über das Meer. " * 200).encode()))]
    item = client.post("/api/library", files=files, data={"kind": "own"}).json()[0]
    assert item["genre"] is None
    assert any(s.item_id == item["id"] for s in dataset.own_sources("de", "scifi"))
    client.patch(f"/api/library/{item['id']}", json={"genre": "fantasy"})
    assert not any(s.item_id == item["id"] for s in dataset.own_sources("de", "scifi"))
    assert any(s.item_id == item["id"] for s in dataset.own_sources("de", "fantasy"))
    both = client.patch(f"/api/library/{item['id']}", json={"genre": "both"}).json()
    assert both["genre"] is None


def test_style_model_url_per_genre(client, project, monkeypatch):
    from app.config import get_settings

    monkeypatch.delenv("STYLE_MODEL_URL")
    monkeypatch.setenv("STYLE_MODEL_URL_FANTASY", "http://fantasy.test")
    monkeypatch.setenv("STYLE_MODEL_URL_SCIFI", "http://scifi.test")
    get_settings.cache_clear()
    seen = []

    def fake_get(url, timeout=None, **kw):
        seen.append(url)
        # The sci-fi model is accidentally running on the fantasy port
        return httpx.Response(
            200,
            json={"status": "ok", "language": "de", "genre": "scifi"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    response = client.post(f"/api/projects/{project['slug']}/style-rewrite", json={"text": "x"})
    assert seen == ["http://fantasy.test/health"]
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "style_model.genre_mismatch"
    status = client.get("/api/style-model/de/scifi").json()
    assert status["server_url"] == "http://scifi.test"
    assert status["model"]["genre"] == "scifi"


def test_mixed_genres_combine_guidelines(client, project):
    """LitRPG-like mix: fantasy as main genre with sci-fi elements."""
    slug = project["slug"]
    mixed = client.patch(
        f"/api/projects/{slug}",
        json={
            "extra_genres": ["scifi", "fantasy", "scifi"],
            "genre_settings": {
                "subgenre": "epic",
                "extra_subgenres": {"scifi": "cyberpunk"},
                "disabled": ["scifi:tech_cost"],
            },
        },
    ).json()
    # Duplicates and the main genre are dropped
    assert mixed["extra_genres"] == ["scifi"]
    p = get_project(slug)
    assert p.genres == ["fantasy", "scifi"]
    prompt = system_prompt(p)
    assert "**Fantasy + Science Fiction**" in prompt
    assert "### Genremix" in prompt
    assert "Cyberpunk:" in prompt
    # Guidelines of both genres; shared IDs only once; disabled per genre
    guidelines = service.active_guidelines(p)
    scifi = service.load("scifi", "de")
    novum = next(g.text for g in scifi.guidelines if g.id == "novum")
    tech_cost = next(g.text for g in scifi.guidelines if g.id == "tech_cost")
    assert novum in guidelines and tech_cost not in guidelines
    assert len(guidelines) == len(set(guidelines))
    assert "Novum-Kohärenz" in service.review_section(p)
    bible = service.bible_section(p)
    assert "Überlichtregeln" in bible and "Magiesystem" in bible


def test_mixed_genres_learned_rules_and_cleanup(client, project):
    slug = project["slug"]
    client.post(
        "/api/learning/rules", json={"language": "de", "text": "SF-Regel.", "genre": "scifi"}
    )
    assert "SF-Regel." not in system_prompt(get_project(slug))
    client.patch(
        f"/api/projects/{slug}",
        json={
            "extra_genres": ["scifi"],
            "genre_settings": {"extra_subgenres": {"scifi": "hard"}, "disabled": ["scifi:novum"]},
        },
    )
    assert "SF-Regel." in system_prompt(get_project(slug))
    bad = client.patch(
        f"/api/projects/{slug}",
        json={"genre_settings": {"extra_subgenres": {"scifi": "grimdark"}}},
    )
    assert bad.json()["detail"]["code"] == "genre.unknown_subgenre"
    # Removing the mixed-in genre also drops its subgenre and deselected guidelines
    plain = client.patch(f"/api/projects/{slug}", json={"extra_genres": []}).json()
    assert plain["genre_settings"]["extra_subgenres"] == {}
    assert plain["genre_settings"]["disabled"] == []
    assert "### Genremix" not in system_prompt(get_project(slug))
    # Switching the main genre to the mixed-in one removes it from the mix
    client.patch(f"/api/projects/{slug}", json={"extra_genres": ["scifi"]})
    switched = client.patch(f"/api/projects/{slug}", json={"genre": "scifi"}).json()
    assert switched["extra_genres"] == []


def test_load_rejects_unknown_languages():
    with pytest.raises(AppError) as err:
        service.load("fantasy", "../../evil")
    assert err.value.status_code == 400
    assert err.value.detail["code"] == "genre.unknown_language"


@pytest.mark.parametrize("language", service.LANGUAGES)
def test_recipes_reference_existing_genres_and_subgenres(language):
    recipes = service.recipes(language)
    assert len({r.id for r in recipes}) == len(recipes)
    for r in recipes:
        assert r.genre not in r.extras, r.id
        for genre, sub in [(r.genre, r.subgenre), *r.extras.items()]:
            assert genre in service.GENRES, r.id
            subs = {s.id for s in service.load(genre, language).subgenres}
            assert sub is None or sub in subs, f"{r.id}: {genre}/{sub}"
        if r.settings.spice:
            assert "romance" in [r.genre, *r.extras], r.id


def test_recipes_match_between_languages():
    de, en = service.recipes("de"), service.recipes("en")
    shape = ("id", "genre", "subgenre", "extras", "settings")
    assert [r.model_dump(include=set(shape)) for r in de] == [
        r.model_dump(include=set(shape)) for r in en
    ]


def test_recipe_api_and_applying_a_recipe(client):
    recipes = client.get("/api/genres/recipes", params={"language": "en"}).json()
    erotica = next(r for r in recipes if r["id"] == "erotica")
    assert erotica["summary"] == "Romance (Contemporary Romance)"
    mystery = next(r for r in recipes if r["id"] == "mystery")
    # A recipe is valid project input: main genre, subgenre, mix-ins and settings
    created = client.post(
        "/api/projects",
        json={
            "title": "Mystery",
            "genre": mystery["genre"],
            "extra_genres": list(mystery["extras"]),
            "genre_settings": {
                "subgenre": mystery["subgenre"],
                "extra_subgenres": {g: s for g, s in mystery["extras"].items() if s},
            },
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["extra_genres"] == ["horror"]
    genres = client.get("/api/genres").json()
    assert {g["id"]: g["style_family"] for g in genres}["crime"] == "suspense"
