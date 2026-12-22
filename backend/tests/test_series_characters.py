"""Characters that moved to the series Bible stay usable in their volume: timeline states,
story matrix, briefing, state proposals and the other features that read the Bible."""

import pytest

from app.autofix import locate_fallback
from app.autofix import propose as autofix
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.craft import service as craft
from app.generation import context
from app.projects import store as projects
from app.script_review import service as script_review
from app.timeline import service as timeline_service
from app.timeline import store as timeline
from app.timeline.models import StateCreate
from tests.helpers.llm import FakeLLM

NAME = "Mara Lindqvist"


@pytest.fixture
def volume(client, project):
    """A volume with an approved chapter and a state of its own character: slug, entity ID."""
    slug = project["slug"]
    mara = client.post(
        f"/api/projects/{slug}/bible",
        json={
            "type": "character",
            "name": NAME,
            "aliases": ["Mara"],
            "description": "Leuchtturmwärterin.",
        },
    ).json()
    chapters.create_chapter(slug, ChapterCreate(title="Eins"))
    chapters.add_version(slug, 1, "Mara steigt hinauf.", "generated")
    chapters.mark_approved(slug, 1, "Mara steigt hinauf.")
    chapters.create_chapter(slug, ChapterCreate(title="Zwei", brief="Mara wartet am Hafen."))
    timeline.create_state(slug, 1, StateCreate(entity_id=mara["id"], location="Leuchtturm"))
    return slug, mara["id"]


@pytest.fixture
def promoted(client, volume):
    """The same volume after its character moved to the series Bible."""
    slug, _ = volume
    _promote(client, slug)
    return slug


def _promote(client, slug, title="Küstensaga"):
    series = client.post("/api/series", json={"title": title, "from_project": slug})
    assert series.status_code == 201, series.text
    s = series.json()["slug"]
    result = client.post(f"/api/series/{s}/volumes/{slug}/promote").json()
    assert result["promoted"] == [NAME]
    return s


def _states(client, slug, chapter=1):
    data = client.get(f"/api/projects/{slug}/timeline/state?chapter={chapter}").json()
    return [(s["name"], s["location"]) for s in data["states"]]


def test_states_survive_the_move_to_the_series(client, volume):
    slug, _ = volume
    assert _states(client, slug) == [(NAME, "Leuchtturm")]
    _promote(client, slug)

    assert _states(client, slug) == [(NAME, "Leuchtturm")]
    overview = client.get(f"/api/projects/{slug}/timeline").json()
    entity = overview["entities"][0]
    assert entity["name"] == NAME and entity["id"] < 0
    assert [s["entity_id"] for s in overview["chapters"][0]["states"]] == [entity["id"]]
    # The next chapter's prompt still knows where she is
    section = timeline_service.context_section(projects.get_project(slug), 2)
    assert NAME in section and "Leuchtturm" in section


def test_states_of_a_series_character_can_be_recorded(client, promoted):
    entity = client.get(f"/api/projects/{promoted}/timeline").json()["entities"][0]
    url = f"/api/projects/{promoted}/timeline/2/states"
    data = {"entity_id": entity["id"], "location": "Hafen"}
    assert client.post(url, json=data).status_code == 201
    assert _states(client, promoted, 2) == [(NAME, "Hafen")]
    duplicate = client.post(url, json=data)
    assert duplicate.json()["detail"]["code"] == "timeline.state_exists"
    unknown = client.post(url, json={"entity_id": -99, "location": "x"})
    assert unknown.json()["detail"]["code"] == "bible.entity_not_found"


def test_claude_proposes_states_of_a_series_character(client, promoted):
    state = {
        "name": "mara",
        "location": "",
        "condition": "Schnittwunde",
        "knowledge": "",
        "possessions": "",
        "relationships": "",
        "special": "",
    }
    answer = {"time_anchor": "Tag 2", "duration": "", "events": [], "states": [state]}
    FakeLLM({"time_anchor": answer}).install()
    chapters.add_version(promoted, 2, "Mara schneidet sich.", "generated")
    response = client.post(f"/api/projects/{promoted}/timeline/2/propose")
    assert response.status_code == 200, response.text
    assert [(s["condition"], s["status"]) for s in response.json()["states"]] == [
        ("Schnittwunde", "proposed")
    ]


def test_matrix_and_briefing_show_a_series_character(client, promoted):
    rows = client.get(f"/api/projects/{promoted}/story-matrix").json()["characters"]
    assert [(r["name"], r["mentions"], r["states"]) for r in rows] == [(NAME, {"1": 1}, [1])]
    # Named in the plan by the alias only, so the briefing must know the entry's aliases
    jonas = client.post(
        f"/api/projects/{promoted}/bible", json={"type": "character", "name": "Jonas"}
    ).json()
    timeline.create_state(promoted, 1, StateCreate(entity_id=jonas["id"], location="Dorf"))
    briefing = client.get(f"/api/projects/{promoted}/chapters/2/briefing").json()
    assert [(c["name"], c["location"]) for c in briefing["characters"]] == [(NAME, "Leuchtturm")]


def test_states_return_when_a_volume_leaves_its_series(client, volume):
    slug, _ = volume
    s = _promote(client, slug)
    assert client.delete(f"/api/series/{s}/volumes/{slug}").status_code == 204
    own = client.get(f"/api/projects/{slug}/bible").json()
    assert [e["name"] for e in own] == [NAME]
    assert _states(client, slug) == [(NAME, "Leuchtturm")]
    assert timeline.list_states(slug)[0].entity_id == own[0]["id"]


def test_leftover_series_states_do_not_reach_the_next_series(client, volume):
    """Entries of another series reuse the IDs: a state whose series entry is gone must not
    turn up at a stranger."""
    slug, _ = volume
    s = _promote(client, slug)
    entry = client.get(f"/api/series/{s}/bible").json()[0]
    client.delete(f"/api/series/{s}/bible/{entry['id']}")
    assert _states(client, slug) == []
    client.delete(f"/api/series/{s}/volumes/{slug}")
    client.post(f"/api/projects/{slug}/bible", json={"type": "character", "name": "Jonas"})
    other = client.post("/api/series", json={"title": "Andere", "from_project": slug}).json()
    client.post(f"/api/series/{other['slug']}/volumes/{slug}/promote")
    assert client.get(f"/api/series/{other['slug']}/bible").json()[0]["id"] == entry["id"]
    assert _states(client, slug) == []


def test_other_features_know_series_characters(client, promoted):
    # Craft: names are not reported as repetitions; auto-fix: entry and passage by name
    assert craft._names(promoted) == [NAME, "Mara"]
    assert "Leuchtturmwärterin." in autofix._mentioned_bible(promoted, "Mara wartet.")
    assert locate_fallback._names(promoted, "Mara wartet.") == [NAME, "Mara"]
    assert "mara" in script_review._bible_keys(promoted)
    planning = client.get(f"/api/projects/{promoted}/chapters/planning").json()
    assert planning["bible_entries"] == 1 and "bible" not in planning["missing"]


def _answer(client, slug):
    question = {
        "question": "Weiß Mara vom Verrat?",
        "options": ["Ja", "Nein"],
        "entity_name": "Mara",
        "entity_type": "character",
    }
    FakeLLM({"questions": {"questions": [question]}}).install()
    number = len(chapters.list_chapters(slug))
    url = f"/api/projects/{slug}/chapters/{number}/questions"
    asked = client.post(url)
    assert asked.status_code == 200, asked.text
    response = client.patch(
        f"{url}/{asked.json()[0]['id']}", json={"answer": "Ja", "target": "bible"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["entity_id"] < 0


def test_a_clarified_answer_goes_to_the_series_entry(client, promoted):
    _answer(client, promoted)
    series = projects.get_project(promoted).series
    entry = client.get(f"/api/series/{series}/bible").json()[0]
    assert entry["description"].startswith("Leuchtturmwärterin.\n")
    assert "Ja" in entry["description"] and entry["overrides"] == []


def test_a_clarified_answer_of_a_later_volume_stays_out_of_the_earlier_one(client, promoted):
    series = projects.get_project(promoted).series
    second = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band zwei"}).json()
    chapters.create_chapter(second["slug"], ChapterCreate(title="Eins"))
    _answer(client, second["slug"])
    entry = client.get(f"/api/series/{series}/bible").json()[0]
    assert entry["description"] == "Leuchtturmwärterin."
    assert [o["volume"] for o in entry["overrides"]] == [second["slug"]]
    assert "Ja" in context.bible_text(second["slug"], "de")
    assert "Ja" not in context.bible_text(promoted, "de")
