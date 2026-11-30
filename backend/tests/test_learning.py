import json

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.learning import service
from app.llm import client as llm

AI_TEXT = (
    "„Komm“, sagte sie mit leiser, zitternder Stimme, während sie ihn ansah. "
    "Der Wind war kalt. „Gleich“, antwortete er mit einem tiefen, müden Seufzen. "
    "Sie gingen zum Hafen."
)
FINAL_TEXT = "„Komm“, sagte sie. Der Wind war kalt. „Gleich“, sagte er. Sie gingen zum Hafen."


class FakeLearner:
    def __init__(self):
        self.calls = []
        self.rules = [
            {
                "text": "Dialogbegleitsätze knapp halten, meist nur ‚sagte sie‘.",
                "existing_rule_id": None,
                "before": "sagte sie mit leiser Stimme",
                "after": "sagte sie",
            },
        ]

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("schema") and "rules" in kwargs["schema"]["properties"]:
            return json.dumps({"rules": self.rules})
        if kwargs.get("schema"):
            return json.dumps({"entities": []})
        return "Zusammenfassung."


@pytest.fixture
def learner():
    fake = FakeLearner()
    llm.set_llm(fake)
    return fake


def make_chapter(slug, ai_text, final_text, feedback=""):
    chapters.create_chapter(slug, ChapterCreate(title="Eins"))
    chapters.add_version(slug, 1, ai_text, "generated")
    if feedback:
        chapters.add_version(slug, 1, ai_text, "regenerated", feedback)
    if final_text != ai_text:
        chapters.add_version(slug, 1, final_text, "edited")


def test_changed_pairs():
    pairs = service.changed_pairs(AI_TEXT, FINAL_TEXT)
    assert len(pairs) == 2
    assert pairs[0][0].startswith("„Komm“, sagte sie mit leiser")
    assert pairs[0][1] == "„Komm“, sagte sie."
    assert service.changed_pairs("Gleich. Gleich.", "Gleich. Gleich.") == []


def test_approval_learns_rule_and_builds_exemplars(client, project, learner):
    slug = project["slug"]
    make_chapter(slug, AI_TEXT, FINAL_TEXT, feedback="Weniger Adjektive bei Dialogen")
    response = client.post(f"/api/projects/{slug}/chapters/1/approve")
    assert response.status_code == 200

    rules = client.get("/api/learning/rules", params={"language": "de"}).json()
    assert len(rules) == 1
    rule = rules[0]
    assert rule["status"] == "proposed"
    assert rule["evidence_count"] == 1
    assert rule["examples"][0]["after"] == "sagte sie"
    assert rule["sources"] == [f"{slug}#1"]

    prompt = next(
        c for c in learner.calls if c.get("schema") and "rules" in c["schema"]["properties"]
    )
    assert "Weniger Adjektive bei Dialogen" in prompt["prompt"]
    assert "VORHER: „Komm“, sagte sie mit leiser" in prompt["prompt"]

    run = client.get("/api/learning/runs").json()[0]
    assert run["status"] == "done" and run["new_rules"] == 1 and run["changes"] == 2

    # Freigegebene Kapitel werden zum Bibliothekseintrag
    items = client.get("/api/library").json()
    own = next(i for i in items if i["source_project"] == slug)
    assert own["kind"] == "own" and own["word_count"] > 5


def test_same_pattern_increments_evidence(client, project, learner):
    slug = project["slug"]
    make_chapter(slug, AI_TEXT, FINAL_TEXT)
    client.post(f"/api/projects/{slug}/chapters/1/approve")
    rule_id = client.get("/api/learning/rules").json()[0]["id"]

    learner.rules = [{"text": "egal", "existing_rule_id": rule_id, "before": "b", "after": "a"}]
    client.post(f"/api/projects/{slug}/chapters/1/reopen")
    run = client.post(f"/api/learning/projects/{slug}/chapters/1").json()
    assert run["updated_rules"] == 1 and run["new_rules"] == 0
    rule = client.get("/api/learning/rules").json()[0]
    assert rule["evidence_count"] == 2
    assert len(rule["examples"]) == 2
    assert rule["text"].startswith("Dialogbegleitsätze")
    prompt = learner.calls[-1]["prompt"]
    assert f"{rule_id}. Dialogbegleitsätze" in prompt


def test_small_changes_are_skipped(client, project, learner):
    slug = project["slug"]
    make_chapter(slug, AI_TEXT, AI_TEXT)
    client.post(f"/api/projects/{slug}/chapters/1/approve")
    run = client.get("/api/learning/runs").json()[0]
    assert run["status"] == "skipped"
    assert client.get("/api/learning/rules").json() == []


def test_learning_failure_does_not_block_approval(client, project):
    slug = project["slug"]
    make_chapter(slug, AI_TEXT, FINAL_TEXT)

    def summary_only(**kwargs):
        if kwargs.get("schema"):
            raise RuntimeError("kaputt")
        return "Zusammenfassung."

    llm.set_llm(summary_only)
    response = client.post(f"/api/projects/{slug}/chapters/1/approve")
    assert response.json()["status"] == "approved"
    assert client.get("/api/learning/runs").json()[0]["status"] == "failed"


def test_active_rules_reach_the_writing_prompt(client, project, learner):
    slug = project["slug"]
    active = client.post(
        "/api/learning/rules", json={"language": "de", "text": "Keine Adverbien auf -weise."}
    ).json()
    assert active["status"] == "active"
    proposed = client.post(
        "/api/learning/rules",
        json={"language": "de", "text": "Nur ein Vorschlag.", "status": "proposed"},
    ).json()
    client.post("/api/learning/rules", json={"language": "en", "text": "No adverbs."})

    from app.generation.context import system_prompt
    from app.projects.store import get_project

    prompt = system_prompt(get_project(slug))
    assert "Gelernte Regeln" in prompt and "- Keine Adverbien auf -weise." in prompt
    assert "Nur ein Vorschlag." not in prompt and "No adverbs." not in prompt

    client.patch(f"/api/learning/rules/{proposed['id']}", json={"status": "active"})
    assert "Nur ein Vorschlag." in system_prompt(get_project(slug))
    client.patch(f"/api/learning/rules/{active['id']}", json={"status": "rejected"})
    assert "Keine Adverbien" not in system_prompt(get_project(slug))
    assert client.delete(f"/api/learning/rules/{active['id']}").status_code == 204
    assert client.get(f"/api/learning/rules/{active['id']}").status_code == 405


def test_own_chapters_used_as_style_examples(client, project, learner):
    from app.learning import exemplars
    from app.style.passages import search
    from tests.fixtures import DE_PARAGRAPHS, long_text

    slug = project["slug"]
    make_chapter(slug, long_text(DE_PARAGRAPHS, 20), long_text(DE_PARAGRAPHS, 20))
    client.post(f"/api/projects/{slug}/chapters/1/approve")
    item_id = exemplars.item_for_project(slug)
    assert item_id is not None
    hits = search("Mara wischte das Glas am Leuchtturm", [item_id])
    assert hits and hits[0]["item_id"] == item_id

    from app.generation.context import style_examples
    from app.projects.store import get_project

    assert style_examples(get_project(slug), "Mara wischte das Glas am Leuchtturm")


def test_adjacent_edits_count_separately():
    before = "Eins ist hier. Zwei ist da. Drei bleibt."
    after = "Eins war hier. Zwei war da. Drei bleibt."
    assert service.changed_pairs(before, after) == [
        ("Eins ist hier.", "Eins war hier."),
        ("Zwei ist da.", "Zwei war da."),
    ]
