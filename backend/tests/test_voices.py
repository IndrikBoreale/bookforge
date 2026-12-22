"""Voice profiles: stored with the Bible entry, suggested and checked by Claude on request."""

import pytest

from app.chapters import issues
from app.chapters import store as chapters
from app.generation import context
from app.projects import store as projects
from app.voices.models import VoiceDraft, VoiceFindings
from tests.helpers.book import make_book
from tests.helpers.llm import FakeLLM

VOICE = {
    "style": "Knapp, trocken, kurze Sätze.",
    "address": "duzt alle",
    "habits": ["Na dann.", " "],
    "avoid": ["Fremdwörter"],
    "examples": ["Kommst du?"],
}
CH1 = (
    "Jonas stand am Hafen.\n\n„Kommst du?“, rief er. Mara schwieg.\n\n"
    "Der Nebel zog auf.\n\nNichts geschah.\n\nEin Fremder nickte. „Guten Abend“, sagte er."
)
CH2 = "„Ich würde das präferieren, gnädige Frau“, sagte Jonas.\n\nMara lachte. „Na gut.“"


@pytest.fixture
def slug(client, project):
    make_book(client, project["slug"], [("Eins", CH1), ("Zwei", CH2)])
    return project["slug"]


def _add(client, slug, name="Jonas", **data):
    body = {"type": "character", "name": name, **data}
    response = client.post(f"/api/projects/{slug}/bible", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _check(client, slug, number=2):
    return client.post(f"/api/projects/{slug}/chapters/{number}/voices/check")


def _finding(quote, character="Jonas", **extra):
    base = {"severity": "medium", "explanation": "Zu förmlich.", "suggestion": "„Lieber so.“"}
    return {"character": character, "quote": quote, **base, **extra}


def test_profile_is_stored_and_kept_by_other_edits(client, slug):
    entity = _add(client, slug)
    assert entity["voice"]["style"] == ""
    url = f"/api/projects/{slug}/bible/{entity['id']}"
    saved = client.patch(url, json={"voice": VOICE}).json()
    assert saved["voice"] == {**VOICE, "habits": ["Na dann."]}
    edited = client.patch(url, json={"description": "Fischer."}).json()
    assert edited["voice"]["style"] == VOICE["style"]


def test_profile_reaches_the_chapter_prompt(client, slug):
    _add(client, slug, voice=VOICE)
    _add(client, slug, name="Mara")
    text = context.chapter_bible_text(projects.get_project(slug), 2)
    assert (
        "**Jonas** (Figur) Stimme: Knapp, trocken, kurze Sätze.; Anrede: duzt alle;"
        " typisch: Na dann.; nie: Fremdwörter; klingt so: “Kommst du?”"
    ) in text
    assert text.count("Stimme:") == 1


def test_suggestion_uses_lines_near_the_character_and_is_not_saved(client, slug):
    entity = _add(client, slug, description="Fischer am Hafen.")
    fake = FakeLLM({VoiceDraft: {**VOICE, "habits": [str(i) for i in range(9)]}}, strict=True)
    fake.install()
    url = f"/api/projects/{slug}/voices/suggest"
    result = client.post(url, json={"entity_id": entity["id"]})
    assert result.status_code == 200, result.text
    assert result.json()["style"] == VOICE["style"]
    assert len(result.json()["habits"]) == 5
    prompt = fake.calls[0]["prompt"]
    assert "Kommst du?" in prompt and "präferieren" in prompt and "Fischer am Hafen." in prompt
    assert "Guten Abend" not in prompt
    stored = client.get(f"/api/projects/{slug}/bible").json()[0]
    assert stored["voice"]["style"] == ""


def test_suggestion_needs_a_character_with_dialogue(client, slug):
    fake = FakeLLM(strict=True)
    fake.install()
    url = f"/api/projects/{slug}/voices/suggest"
    tove = _add(client, slug, name="Tove")
    silent = client.post(url, json={"entity_id": tove["id"]})
    assert silent.json()["detail"]["code"] == "voices.no_dialogue"
    place = _add(client, slug, name="Skarvik", type="place")
    wrong = client.post(url, json={"entity_id": place["id"]})
    assert wrong.json()["detail"]["code"] == "voices.not_a_character"
    assert fake.calls == []


def test_check_turns_lines_into_issues_and_replaces_old_ones(client, slug):
    _add(client, slug, voice=VOICE, aliases=["Jo"])
    _add(client, slug, name="Mara")  # no profile: not checked
    findings = [
        _finding('"Ich würde das präferieren"', character="jo"),
        _finding("steht nicht im Text"),
        _finding("Na gut.", character="Mara"),
    ]
    fake = FakeLLM({VoiceFindings: lambda _call: {"findings": findings}}, strict=True)
    fake.install()
    assert _check(client, slug).json() == {"characters": ["Jonas"], "findings": 1}
    assert "- Jonas: Knapp" in fake.calls[0]["prompt"]
    [issue] = issues.list_issues(slug, "open", 2)
    assert issue.source == issue.category == "voice"
    assert issue.quote in CH2 and "präferieren" in issue.quote
    assert issue.explanation == "Jonas: Zu förmlich."
    # A checked chapter keeps its text and approval
    assert chapters.get_chapter(slug, 2).status == "approved"

    # The same result again: no duplicate. A dismissed line does not come back
    _check(client, slug)
    assert len(issues.list_issues(slug, "open", 2)) == 1
    issues.set_status(slug, issue.id, "dismissed")
    assert _check(client, slug).json()["findings"] == 0
    assert issues.list_issues(slug, "open", 2) == []
    # Matters of taste stay out of the whole-book review's ignore list
    assert issues.dismissed_findings(slug) == []


def test_check_removes_findings_that_are_gone(client, slug):
    _add(client, slug, voice=VOICE)
    answers = [[_finding("Ich würde das präferieren")], []]
    FakeLLM({VoiceFindings: lambda _c: {"findings": answers.pop(0)}}, strict=True).install()
    other = issues.add_issue(slug, "state", [2], "time", "low", "x", "y", "", "fp")
    _check(client, slug)
    assert len(issues.list_issues(slug, "open", 2)) == 2
    _check(client, slug)
    assert [i.id for i in issues.list_issues(slug, "open", 2)] == [other.id]


def test_check_without_profiles_calls_nobody(client, slug):
    _add(client, slug)
    fake = FakeLLM(strict=True)
    fake.install()
    assert _check(client, slug).json()["detail"]["code"] == "voices.no_profiles"
    assert fake.calls == []


def test_profile_moves_to_the_series_bible_and_follows_a_rename(client, slug):
    entity = _add(client, slug, voice={**VOICE, "avoid": ["Jonas nennt sich nie selbst"]})
    client.post(f"/api/projects/{slug}/bible/{entity['id']}/rename", json={"new_name": "Ole"})
    renamed = client.get(f"/api/projects/{slug}/bible").json()[0]
    assert renamed["voice"]["avoid"] == ["Ole nennt sich nie selbst"]

    # Creating a series moves the confirmed entries into its Bible
    series = client.post("/api/series", json={"title": "Saga", "from_project": slug}).json()
    client.post(f"/api/series/{series['slug']}/volumes/{slug}/promote")
    [moved] = client.get(f"/api/series/{series['slug']}/bible").json()
    assert moved["voice"]["style"] == VOICE["style"]
    url = f"/api/series/{series['slug']}/bible/{moved['id']}"
    assert client.patch(url, json={"voice": {"style": "Laut."}}).json()["voice"]["style"] == "Laut."
    kept = client.patch(url, json={"description": "Fischer."}).json()
    assert kept["voice"]["style"] == "Laut."
    assert "Stimme: Laut." in context.bible_text(slug, "de")

    # Entries of the series Bible have negative IDs in a project
    chapters.unlock_for_fix(slug, 2)
    chapters.add_version(slug, 2, "„Moin“, sagte Ole.", "edited")
    chapters.mark_approved(slug, 2, "")
    FakeLLM({VoiceDraft: VOICE}, strict=True).install()
    body = {"entity_id": -moved["id"]}
    assert client.post(f"/api/projects/{slug}/voices/suggest", json=body).status_code == 200
