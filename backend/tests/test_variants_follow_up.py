"""Adopting, updating and discarding a plot variant (M31) wait for the steps after an approval:
backup and approval hooks run after the answer (#408). And a call for a chapter that an adoption
replaces meanwhile stores nothing."""

import pytest

from app import hooks
from app.api import chapters as chapter_routes
from app.chapters import store as chapters
from app.outline import store as outline
from app.projects import store as projects
from tests.helpers import outline as outline_helpers
from tests.helpers.outline import thread_states, track_answer
from tests.helpers.series import write_book
from tests.helpers.variants import adopt, branch, preview, rows
from tests.workflow import accept

claude = outline_helpers.claude
RUNNING = "variants.follow_up_running"


@pytest.fixture
def book(client, project, claude):
    write_book(project["slug"], ["Eins.", "Zwei.", "Drei."])
    return project["slug"]


@pytest.fixture
def variant(client, book):
    slug = branch(client, book, 3)
    chapters.add_version(slug, 3, "Eigene Wendung.", "generated")
    return slug


def post(client, slug: str, action: str) -> tuple[int, dict]:
    response = client.post(f"/api/projects/{slug}/variants/{action}")
    return response.status_code, response.json().get("detail")


@pytest.mark.parametrize("where", ["book", "variant"])
@pytest.mark.parametrize("fails", [False, True], ids=["ends", "fails"])
def test_waits_for_the_steps_after_an_approval(client, book, variant, where, fails, monkeypatch):
    slug = {"book": book, "variant": variant}[where]
    refused = {
        "code": RUNNING,
        "params": {"title": projects.get_project(slug).title, "numbers": "3"},
    }
    steps = []

    def step(*args) -> None:
        """As if the author acted now: after the answer, while this step runs."""
        steps.append(args)
        assert preview(client, variant, RUNNING) == refused["params"]
        for action in ("adopt", "update"):
            assert post(client, variant, action) == (409, refused)
        # Discarding touches the variant alone
        if where == "variant":
            assert post(client, variant, "discard") == (409, refused)
        if fails:
            raise RuntimeError("step failed")

    monkeypatch.setattr(chapter_routes, "auto_backup_safely", step)
    monkeypatch.setattr(hooks, "_approved", [step, lambda *args: step(*args)])
    chapters.unlock_for_fix(slug, 3)
    assert accept(client, slug, 3).status_code == 200
    assert steps == [(slug,), (slug, 3), (slug, 3)]
    assert post(client, variant, "update")[0] == 200
    adopt(client, variant)
    assert chapters.current_content(book, 3) == "Eigene Wendung."


def test_steps_of_two_approvals_are_counted_on_their_own(client, book, variant):
    first, second = (hooks.follow_up(book, number) for number in (2, 1))
    assert preview(client, variant, RUNNING)["numbers"] == "1, 2"
    first()
    assert preview(client, variant, RUNNING)["numbers"] == "1"
    second()
    preview(client, variant)


def test_a_call_about_a_replaced_chapter_stores_nothing(client, book, variant, claude):
    """Tracking by hand is no step of an approval, so adopting does not wait for it."""
    chapters.mark_approved(variant, 3, "Neu 3")
    claude.track = track_answer(new_threads=[{"title": "Alt", "description": "", "note": ""}])
    ask = type(claude).__call__

    def adopted_meanwhile(self, **kwargs):
        adopt(client, variant)
        return ask(self, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(type(claude), "__call__", adopted_meanwhile)
        response = client.post(f"/api/projects/{book}/outline/track/3")
    assert response.json()["detail"]["code"] == "chapter.text_changed"
    assert chapters.current_content(book, 3) == "Eigene Wendung."
    assert thread_states(book) == {} and outline.list_setups(book) == []
    assert rows(book, "SELECT status FROM chapters WHERE number = 3") == [("approved",)]
