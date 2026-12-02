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


PLAN = {
    "threads": [
        {
            "title": "Das Signal",
            "description": "Wer sendet das Licht?",
            "opened_chapter": 1,
            "resolved_chapter": 3,
        },
        {
            "title": "Der Fremde",
            "description": "Woher?",
            "opened_chapter": 0,
            "resolved_chapter": 9,
        },
    ],
    "setups": [
        {
            "description": "Ein Schlüssel im Leuchtturm",
            "payoff": "Öffnet die Truhe",
            "planted_chapter": 3,
            "payoff_chapter": 2,
        },
        {"description": "Ein Lied", "payoff": "", "planted_chapter": 0, "payoff_chapter": 0},
    ],
}

SCRIPT_ANALYSIS = {
    "summary": "Eine Leuchtturmwärterin empfängt ein Signal.",
    "entities": [],
    "plot_points": ["Mara sieht das Licht.", "Der Fremde strandet."],
    "timeline": ["Herbst"],
    "world_rules": [],
    "open_questions": ["Wer sendet?"],
    "contradictions": [],
}


class ScriptClaude(FakeClaude):
    def __call__(self, **kwargs):
        props = (kwargs.get("schema") or {}).get("properties", {})
        if "contradictions" in props:
            self.calls.append(kwargs)
            return json.dumps(SCRIPT_ANALYSIS)
        if "threads" in props and "chapters" not in props:
            self.calls.append(kwargs)
            return json.dumps(PLAN)
        return super().__call__(**kwargs)


@pytest.fixture
def scripted(client, project):
    fake = ScriptClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[("files", ("plot.md", b"# Plot\nMara sieht ein Licht."))],
    )
    client.post(f"/api/projects/{slug}/script-review/analyze")
    return slug, fake


def test_derive_plan_needs_a_script(client, project, claude):
    response = client.post(f"/api/projects/{project['slug']}/outline/derive", json={})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "outline.no_script"


def test_outline_generation_uses_script_analysis(client, scripted):
    slug, fake = scripted
    client.post(f"/api/projects/{slug}/outline/generate", json={"target_chapters": 3})
    prompt = fake.calls[-1]["prompt"]
    assert "Ergebnis der Script-Analyse" in prompt
    assert "Der Fremde strandet." in prompt and "Wer sendet?" in prompt


def test_derive_plan_from_script(client, scripted):
    slug, fake = scripted
    client.put(
        f"/api/projects/{slug}/outline",
        json={"entries": [{"title": "Eins"}, {"title": "Zwei"}, {"title": "Drei"}]},
    )
    result = client.post(
        f"/api/projects/{slug}/outline/derive", json={"instructions": "Mehr Rätsel"}
    ).json()
    assert result == {"new_threads": 2, "new_setups": 2}
    prompt = fake.calls[-1]["prompt"]
    assert "Mara sieht das Licht." in prompt and "Mehr Rätsel" in prompt
    assert "1. Eins" in prompt  # Assigned to the outline's chapters
    # The outline itself is unchanged
    assert len(client.get(f"/api/projects/{slug}/outline").json()["entries"]) == 3

    threads = {t["title"]: t for t in client.get(f"/api/projects/{slug}/threads").json()}
    assert threads["Das Signal"]["planned_open_chapter"] == 1
    assert threads["Das Signal"]["planned_resolve_chapter"] == 3
    assert threads["Das Signal"]["proposed"] is True
    # 0 and chapters beyond the outline mean "flexible"
    assert threads["Der Fremde"]["planned_open_chapter"] is None
    assert threads["Der Fremde"]["planned_resolve_chapter"] is None
    setups = {s["description"]: s for s in client.get(f"/api/projects/{slug}/setups").json()}
    # A payoff before the planting is dropped instead of rejected
    key = setups["Ein Schlüssel im Leuchtturm"]
    assert key["planted_chapter"] == 3 and key["payoff_chapter"] is None
    assert setups["Ein Lied"]["planted_chapter"] is None

    # A confirmed thread is kept and listed as known; proposals are replaced, not duplicated
    signal = threads["Das Signal"]["id"]
    client.patch(f"/api/projects/{slug}/threads/{signal}", json={"proposed": False})
    again = client.post(f"/api/projects/{slug}/outline/derive", json={}).json()
    assert again == {"new_threads": 1, "new_setups": 2}
    assert "bereits erfasste" in fake.calls[-1]["prompt"].lower()
    assert len(client.get(f"/api/projects/{slug}/threads").json()) == 2
    assert len(client.get(f"/api/projects/{slug}/setups").json()) == 2


def test_planted_and_payoff_chapters_are_editable(client, project):
    slug = project["slug"]
    setup = client.post(
        f"/api/projects/{slug}/setups",
        json={"description": "Schlüssel", "planted_chapter": 2, "payoff_chapter": 5},
    ).json()
    url = f"/api/projects/{slug}/setups/{setup['id']}"
    moved = client.patch(url, json={"planted_chapter": 3, "payoff_chapter": 7}).json()
    assert (moved["planted_chapter"], moved["payoff_chapter"]) == (3, 7)
    # Empty = flexible
    flexible = client.patch(url, json={"payoff_chapter": None}).json()
    assert flexible["payoff_chapter"] is None and flexible["planted_chapter"] == 3
    bad = client.patch(url, json={"payoff_chapter": 1})
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "outline.payoff_before_planted"
    assert client.patch(url, json={"planted_chapter": 0}).status_code == 422

    thread = client.post(
        f"/api/projects/{slug}/threads",
        json={"title": "Faden", "planned_open_chapter": 2, "planned_resolve_chapter": 4},
    ).json()
    turl = f"/api/projects/{slug}/threads/{thread['id']}"
    edited = client.patch(turl, json={"planned_resolve_chapter": None, "title": "Neu"}).json()
    assert edited["planned_resolve_chapter"] is None and edited["title"] == "Neu"
    assert edited["planned_open_chapter"] == 2
    bad = client.patch(turl, json={"planned_resolve_chapter": 1})
    assert bad.json()["detail"]["code"] == "outline.resolve_before_open"


def test_context_uses_planned_thread_chapters(client, project, claude):
    slug = project["slug"]
    client.put(
        f"/api/projects/{slug}/outline",
        json={"entries": [{"title": "Eins"}, {"title": "Zwei"}, {"title": "Drei"}]},
    )
    approve_chapter(slug, 1)
    threads = f"/api/projects/{slug}/threads"
    client.post(
        threads,
        json={"title": "Das Signal", "planned_open_chapter": 1, "planned_resolve_chapter": 2},
    )
    client.post(threads, json={"title": "Der Fremde", "planned_open_chapter": 2})
    client.post(threads, json={"title": "Das Finale", "planned_open_chapter": 3})
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Zwei"})
    client.post(f"/api/projects/{slug}/chapters/2/beats")
    prompt = claude.calls[-1]["prompt"]
    open_part, _, plant_part = prompt.partition("In diesem Kapitel zu eröffnen")
    assert "Das Signal" in open_part and "JETZT FÄLLIG" in open_part
    assert "Der Fremde" in plant_part and "Der Fremde" not in open_part
    assert "Das Finale" not in prompt


def test_old_databases_get_planned_thread_columns(client, project):
    import sqlite3

    from app.projects import store as projects
    from tests.test_migrations import make_old

    slug = project["slug"]
    client.get(f"/api/projects/{slug}/threads")  # Creates project.db at the latest version
    path = projects.project_dir(slug) / "project.db"
    conn = sqlite3.connect(path)
    # Back to the schema before the planned chapters (migration step 4)
    conn.execute("ALTER TABLE plot_threads DROP COLUMN planned_open_chapter")
    conn.execute("ALTER TABLE plot_threads DROP COLUMN planned_resolve_chapter")
    conn.execute(
        "INSERT INTO plot_threads (title, created_at, updated_at)"
        " VALUES ('Alt', '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
    )
    conn.commit()
    conn.close()
    make_old(path, 4)
    threads = client.get(f"/api/projects/{slug}/threads").json()
    assert threads[0]["title"] == "Alt" and threads[0]["planned_open_chapter"] is None
