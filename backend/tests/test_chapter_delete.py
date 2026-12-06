"""Deleting a chapter removes its per-chapter data (`@on_chapter_deleted` hooks), so a new
chapter with the same number does not inherit questions, a craft review or an autopilot log."""

from datetime import UTC, datetime

from app import hooks
from app.autopilot import state as autopilot
from app.autopilot.models import AutopilotRun
from app.clarify import store as clarify
from app.clarify.models import ProposedQuestion
from app.craft import service as craft
from app.craft.service import CraftReview


def test_a_recreated_chapter_starts_clean(client, project):
    slug = project["slug"]
    url = f"/api/projects/{slug}/chapters"
    assert client.post(url, json={"title": "Eins"}).status_code == 201
    question = ProposedQuestion(question="Wer ist Mara?", options=["Die Heldin", "Die Gegnerin"])
    clarify.replace_open(slug, 1, [question])
    now = datetime.now(UTC)
    craft._save_review(
        slug,
        CraftReview(
            chapter=1, content_hash="x", summary="s", scenes=[], findings=[], created_at=now
        ),
    )
    autopilot._save(slug, AutopilotRun(chapter=1, status="finished", started_at=now))
    assert clarify.list_questions(slug, 1) and craft.load_review(slug, 1)

    assert client.delete(f"{url}/1").status_code == 204
    assert client.post(url, json={"title": "Neu"}).status_code == 201

    assert clarify.list_questions(slug, 1) == []
    assert craft.load_review(slug, 1) is None
    assert autopilot.load_run(slug, 1) is None


def test_cleanup_hooks_are_registered(client):
    names = {f"{fn.__module__}.{fn.__name__}" for fn in hooks._deleted}
    assert {
        "app.clarify.store.delete_for_chapter",
        "app.craft.service.delete_review",
        "app.autopilot.state.delete_log",
    } <= names
