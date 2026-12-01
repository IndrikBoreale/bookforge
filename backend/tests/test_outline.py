import json

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.llm import client as llm
from tests.workflow import accept

OUTLINE = {
    "chapters": [
        {
            "title": "Das Licht",
            "goal": "Mara entdeckt das Signal.",
            "events": "- Sturm",
            "pov": "Mara",
        },
        {
            "title": "Der Fremde",
            "goal": "Ein Fremder strandet.",
            "events": "- Wrack",
            "pov": "Mara",
        },
        {
            "title": "Die Flut",
            "goal": "Das Geheimnis wird gelüftet.",
            "events": "- Flut",
            "pov": "Jonas",
        },
    ],
    "threads": [{"title": "Das Signal", "description": "Wer sendet das Licht?"}],
    "setups": [
        {
            "description": "Ein Schlüssel im Leuchtturm",
            "payoff": "Öffnet die Truhe",
            "planted_chapter": 2,
            "payoff_chapter": 3,
        }
    ],
}


class FakeClaude:
    def __init__(self):
        self.calls = []
        self.track = {"thread_events": [], "new_threads": [], "new_setups": [], "payoffs": []}

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if "thread_events" in json.dumps(kwargs.get("schema") or {}):
            return json.dumps(self.track)
        if kwargs.get("schema"):
            return json.dumps(OUTLINE)
        return "Zusammenfassung."

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        yield "Kapiteltext."


@pytest.fixture
def claude():
    fake = FakeClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


def approve_chapter(slug, number, text="Mara findet den Schlüssel."):
    chapters.create_chapter(slug, ChapterCreate(title=f"K{number}"))
    chapters.add_version(slug, number, text, "generated")
    chapters.mark_approved(slug, number, f"Zusammenfassung {number}")


def test_outline_crud_and_reorder(client, project):
    slug = project["slug"]
    empty = client.get(f"/api/projects/{slug}/outline").json()
    assert empty["entries"] == [] and empty["target_chapters"] is None

    saved = client.put(
        f"/api/projects/{slug}/outline",
        json={
            "entries": [{"title": "B", "goal": "zwei"}, {"title": "A", "goal": "eins"}],
            "target_chapters": 2,
        },
    ).json()
    assert [(e["number"], e["title"]) for e in saved["entries"]] == [(1, "B"), (2, "A")]
    assert saved["target_chapters"] == 2

    reordered = client.put(
        f"/api/projects/{slug}/outline",
        json={"entries": [{"title": "A"}, {"title": "B"}, {"title": "C", "pov": "Jonas"}]},
    ).json()
    assert [e["title"] for e in reordered["entries"]] == ["A", "B", "C"]
    assert reordered["entries"][2]["pov"] == "Jonas"


def test_generate_outline_creates_proposals(client, project, claude):
    slug = project["slug"]
    approve_chapter(slug, 1)
    result = client.post(
        f"/api/projects/{slug}/outline/generate", json={"target_chapters": 3}
    ).json()
    assert len(result["entries"]) == 3
    # Written chapters keep their real titles
    assert result["entries"][0]["title"] == "K1"
    assert result["generated_at"] is not None
    prompt = claude.calls[-1]["prompt"]
    assert "genau 3 Kapitel" in prompt and "Zusammenfassung 1" in prompt

    threads = client.get(f"/api/projects/{slug}/threads").json()
    assert [(t["title"], t["proposed"]) for t in threads] == [("Das Signal", True)]
    setups = client.get(f"/api/projects/{slug}/setups").json()
    assert setups[0]["planted_chapter"] == 2 and setups[0]["payoff_chapter"] == 3

    # Regenerating replaces unconfirmed planning proposals instead of duplicating them
    client.post(f"/api/projects/{slug}/outline/generate", json={})
    assert len(client.get(f"/api/projects/{slug}/threads").json()) == 1
    assert len(client.get(f"/api/projects/{slug}/setups").json()) == 1


def test_context_contains_outline_threads_and_setups(client, project, claude):
    slug = project["slug"]
    client.put(
        f"/api/projects/{slug}/outline",
        json={
            "entries": [
                {"title": "Eins", "goal": "Anfang"},
                {"title": "Zwei", "goal": "Der Fremde strandet", "pov": "Mara"},
                {"title": "Drei", "goal": "Finale"},
            ]
        },
    )
    approve_chapter(slug, 1)
    client.post(
        f"/api/projects/{slug}/threads",
        json={
            "title": "Das Signal",
            "events": [{"chapter": 1, "kind": "opened", "note": "Licht blinkt"}],
        },
    )
    client.post(
        f"/api/projects/{slug}/setups",
        json={
            "description": "Rostiger Schlüssel",
            "payoff": "Truhe",
            "planted_chapter": 1,
            "payoff_chapter": 2,
        },
    )
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Zwei"})
    client.post(f"/api/projects/{slug}/chapters/2/beats")
    prompt = claude.calls[-1]["prompt"]
    assert "Kapitel 2 von 3" in prompt
    assert "Der Fremde strandet" in prompt and "Perspektive" in prompt
    assert "3. Drei: Finale" in prompt
    assert "Das Signal" in prompt and "Licht blinkt" in prompt
    assert "Rostiger Schlüssel" in prompt and "JETZT FÄLLIG" in prompt


def test_tracking_after_approval(client, project, claude):
    slug = project["slug"]
    thread = client.post(
        f"/api/projects/{slug}/threads",
        json={"title": "Das Signal", "events": [{"chapter": 1, "kind": "opened"}]},
    ).json()
    approve_chapter(slug, 1)
    setup = client.post(
        f"/api/projects/{slug}/setups",
        json={"description": "Schlüssel", "planted_chapter": 1},
    ).json()

    claude.track = {
        "thread_events": [{"thread_id": thread["id"], "kind": "developed", "note": "Morse"}],
        "new_threads": [{"title": "Der Fremde", "description": "Wer ist er?", "note": "strandet"}],
        "new_setups": [{"description": "Narbe am Arm", "payoff": "Herkunft", "payoff_chapter": 0}],
        "payoffs": [{"setup_id": setup["id"], "note": "Truhe offen"}],
    }
    chapters.create_chapter(slug, ChapterCreate(title="Zwei"))
    chapters.add_version(slug, 2, "Text", "generated")
    approved = accept(client, slug, 2)
    assert approved.status_code == 200

    threads = {t["title"]: t for t in client.get(f"/api/projects/{slug}/threads").json()}
    assert threads["Das Signal"]["status"] == "developed"
    assert threads["Das Signal"]["events"][-1]["note"] == "Morse"
    assert threads["Der Fremde"]["proposed"] is True
    setups = {s["description"]: s for s in client.get(f"/api/projects/{slug}/setups").json()}
    assert setups["Schlüssel"]["status"] == "paid_off"
    assert setups["Schlüssel"]["resolved_chapter"] == 2
    assert setups["Narbe am Arm"]["planted_chapter"] == 2
    assert setups["Narbe am Arm"]["payoff_chapter"] is None

    # Tracking again replaces the earlier automatic results for this chapter
    claude.track = {"thread_events": [], "new_threads": [], "new_setups": [], "payoffs": []}
    result = client.post(f"/api/projects/{slug}/outline/track/2").json()
    assert result["new_threads"] == 0
    threads = {t["title"]: t for t in client.get(f"/api/projects/{slug}/threads").json()}
    assert "Der Fremde" not in threads
    assert [e["chapter"] for e in threads["Das Signal"]["events"]] == [1]
    descriptions = [s["description"] for s in client.get(f"/api/projects/{slug}/setups").json()]
    assert "Narbe am Arm" not in descriptions


def test_track_requires_approved_chapter(client, project, claude):
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate(title="Eins"))
    response = client.post(f"/api/projects/{slug}/outline/track/1")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "chapter.not_approved"


def test_open_items_in_preflight_and_review(client, project):
    slug = project["slug"]
    approve_chapter(slug, 1)
    client.post(f"/api/projects/{slug}/threads", json={"title": "Das Signal"})
    client.post(f"/api/projects/{slug}/threads", json={"title": "Vorschlag", "proposed": True})
    client.post(
        f"/api/projects/{slug}/setups",
        json={"description": "Schlüssel", "planted_chapter": 1, "payoff_chapter": 1},
    )
    client.post(
        f"/api/projects/{slug}/setups", json={"description": "Später", "planted_chapter": 5}
    )

    status = client.get(f"/api/projects/{slug}/outline/status").json()
    assert [t["title"] for t in status["open_threads"]] == ["Das Signal"]
    assert [s["description"] for s in status["open_setups"]] == ["Schlüssel"]
    assert [s["description"] for s in status["overdue_setups"]] == ["Schlüssel"]

    items = client.get(f"/api/projects/{slug}/book/preflight").json()["items"]
    codes = {i["code"]: i for i in items}
    assert codes["export.open_threads"]["params"]["count"] == 1
    assert codes["export.open_setups"]["params"]["count"] == 1
    assert codes["export.open_threads"]["severity"] == "warning"

    report = client.post(f"/api/projects/{slug}/book/review", json={"continuity": False}).json()
    assert [t["title"] for t in report["plan"]["open_threads"]] == ["Das Signal"]


def test_thread_and_setup_crud(client, project):
    slug = project["slug"]
    thread = client.post(f"/api/projects/{slug}/threads", json={"title": "Faden"}).json()
    setup = client.post(
        f"/api/projects/{slug}/setups", json={"description": "X", "thread_id": thread["id"]}
    ).json()
    assert setup["thread_id"] == thread["id"]
    updated = client.patch(
        f"/api/projects/{slug}/threads/{thread['id']}", json={"status": "resolved"}
    ).json()
    assert updated["status"] == "resolved"
    bad = client.post(f"/api/projects/{slug}/setups", json={"description": "Y", "thread_id": 99})
    assert bad.json()["detail"]["code"] == "outline.thread_not_found"
    assert client.delete(f"/api/projects/{slug}/threads/{thread['id']}").status_code == 204
    # Linked setups survive without the thread
    assert client.get(f"/api/projects/{slug}/setups").json()[0]["thread_id"] is None
    assert client.delete(f"/api/projects/{slug}/setups/{setup['id']}").status_code == 204
