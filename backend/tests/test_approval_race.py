"""A second tab saves a new text while a chapter is being approved: the approval must not
accept a text that nobody checked or summarised, and the new text must not get lost."""

import pytest

from app.chapters import store as chapters
from app.projects import store as projects
from tests.helpers.chapters import draft
from tests.helpers.llm import FakeLLM
from tests.workflow import accept

NEW_TEXT = "Mara löschte die Lampe und ging hinunter zum Hafen."


class ApprovalClaude(FakeLLM):
    """Answers the shared approval call itself (conftest would split it otherwise)."""

    splits_approval = True


def _save(client, slug: str, text: str = NEW_TEXT) -> None:
    saved = client.put(f"/api/projects/{slug}/chapters/1/content", json={"content": text})
    assert saved.status_code == 200, saved.text


def _save_and_check(client, slug: str) -> None:
    _save(client, slug)
    assert client.post(f"/api/projects/{slug}/chapters/1/check").status_code == 200


def _entity_status(client, slug: str) -> dict[str, str]:
    return {e["name"]: e["status"] for e in client.get(f"/api/projects/{slug}/bible").json()}


@pytest.mark.parametrize(
    ("second_tab", "status"),
    [(_save, "review_pending"), (_save_and_check, "auto_checked")],
    ids=["saved", "saved-and-checked"],
)
def test_text_saved_during_the_approval_is_not_approved(client, book, claude, second_tab, status):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    draft(client, book, 1)

    def summary(call):
        second_tab(client, book)
        return {"summary": "Zusammenfassung des alten Textes."}

    fake = ApprovalClaude({"summary": summary}).install()
    refused = accept(client, book, 1)

    assert len(fake.calls_for("summary")) == 1
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == {
        "code": "chapter.auto_check_missing",
        "params": {"number": 1},
    }
    chapter = client.get(f"/api/projects/{book}/chapters/1").json()
    assert (chapter["status"], chapter["content"]) == (status, NEW_TEXT)
    assert (chapter["summary"], chapter["approved_at"]) == ("", None)
    assert _entity_status(client, book)["Jonas Brekke"] == "proposed"
    assert not list((projects.project_dir(book) / chapters.CHAPTER_DIR).glob("*.md"))

    # Nothing is stuck: the new text goes through both reviews as usual
    fake.answers["summary"] = {"summary": "Zusammenfassung des neuen Textes."}
    approved = accept(client, book, 1)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["summary"] == "Zusammenfassung des neuen Textes."
    assert _entity_status(client, book)["Jonas Brekke"] == "confirmed"


def test_text_saved_during_the_approval_of_a_translation_is_not_approved(
    client, project, monkeypatch
):
    slug = client.post(f"/api/projects/{project['slug']}/translations").json()["slug"]
    chapters.ensure_chapter(slug, 1)
    chapters.add_version(slug, 1, "Mara lit the lamp.", "translated")
    mark_approved = chapters.mark_approved

    def late(*args, **kwargs):
        """The save arrives after all checks of the approval, right before it is stored."""
        _save(client, slug, "Mara put out the lamp.")
        return mark_approved(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(chapters, "mark_approved", late)
        refused = client.post(f"/api/projects/{slug}/chapters/1/approve")

    assert refused.status_code == 409, refused.text
    chapter = client.get(f"/api/projects/{slug}/chapters/1").json()
    assert (chapter["status"], chapter["content"]) == ("review_pending", "Mara put out the lamp.")
    # A translation needs no automatic check: approving again is enough
    assert client.post(f"/api/projects/{slug}/chapters/1/approve").status_code == 200


def test_answers_for_the_replaced_text_are_not_used_for_the_new_one(client, project, claude):
    """The shared call also answers for the timeline. After a refused approval that answer
    must not reach the new text when the next answer happens to lack the timeline (#392)."""
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    draft(client, slug, 1)

    def timeline_of(anchor: str) -> dict:
        return {"time_anchor": anchor, "duration": "", "events": [], "states": []}

    def first_answer(call):
        _save(client, slug)
        return {"summary": "Alt.", "timeline": timeline_of("Zeit des alten Textes")}

    fake = ApprovalClaude({"summary": first_answer}).install()
    assert accept(client, slug, 1).status_code == 409

    fake.answers = {
        "summary": {"summary": "Neu."},
        # The timeline's own call, which its hook makes when nothing is waiting for it
        "time_anchor": timeline_of("Zeit des neuen Textes"),
    }
    assert accept(client, slug, 1).status_code == 200
    stored = client.get(f"/api/projects/{slug}/timeline").json()["chapters"][0]["timeline"]
    assert stored["time_anchor"] == "Zeit des neuen Textes"
    assert NEW_TEXT in fake.calls_for("time_anchor")[0]["prompt"]
