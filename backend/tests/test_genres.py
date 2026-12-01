import httpx
import pytest
import yaml

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.finetune import dataset
from app.generation.context import system_prompt
from app.genres import service
from app.projects.models import Project
from app.projects.store import get_project


def _strip_genre(tmp_path, slug, remove=True):
    """Projekt-YAML wie ein Altprojekt ohne Genre aussehen lassen."""
    path = tmp_path / "data" / "projects" / slug / "project.yaml"
    data = yaml.safe_load(path.read_text("utf-8"))
    if remove:
        del data["genre"], data["genre_settings"]
    else:
        data["genre"] = None
    path.write_text(yaml.safe_dump(data, allow_unicode=True), "utf-8")


@pytest.mark.parametrize("genre", service.GENRES)
def test_yaml_files_are_complete_and_aligned(genre):
    de, en = service.load(genre, "de"), service.load(genre, "en")
    for info in (de, en):
        assert len(info.subgenres) >= 5
        assert len(info.guidelines) >= 10
        assert len(info.review_criteria) >= 5
        assert info.bible_hints and info.language_notes
        assert set(info.anglicisms) == {"low", "medium", "high"}
        for items in (info.subgenres, info.guidelines, info.review_criteria):
            ids = [i.id for i in items]
            assert len(ids) == len(set(ids))
    # Gleiche IDs in beiden Sprachen, damit Projekteinstellungen bei Übersetzungen passen
    assert [s.id for s in de.subgenres] == [s.id for s in en.subgenres]
    assert [g.id for g in de.guidelines] == [g.id for g in en.guidelines]
    assert [c.id for c in de.review_criteria] == [c.id for c in en.review_criteria]


def test_genre_is_required_on_create(client):
    assert client.post("/api/projects", json={"title": "Ohne Genre"}).status_code == 422
    bad = client.post("/api/projects", json={"title": "Krimi", "genre": "crime"})
    assert bad.status_code == 422


def test_project_defaults_and_genre_api(client, project):
    assert project["genre"] == "fantasy"
    assert project["genre_settings"]["info_dump_words"] == 120
    assert project["genre_settings"]["anglicisms"] == "medium"
    genres = client.get("/api/genres").json()
    assert [g["id"] for g in genres] == ["fantasy", "scifi"]
    scifi = client.get("/api/genres/scifi", params={"language": "en"}).json()
    assert scifi["label"] == "Science Fiction"
    assert any(s["id"] == "cyberpunk" for s in scifi["subgenres"])


def test_legacy_project_without_genre_still_loads(client, project, tmp_path):
    slug = project["slug"]
    _strip_genre(tmp_path, slug)
    legacy = client.get(f"/api/projects/{slug}").json()
    assert legacy["genre"] is None
    assert "Genre-Richtlinien" not in system_prompt(get_project(slug))
    # Das Stilmodell braucht ein Genre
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
    # Genrewechsel setzt Subgenre und abgewählte Richtlinien zurück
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
    # Der Genre-Abschnitt steht vor Script und Bible (stabiler Cache-Präfix)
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

    # Eigene Texte: mit Genre nur dort, ohne Genre für beide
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
        # Am Fantasy-Port läuft versehentlich das SciFi-Modell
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
