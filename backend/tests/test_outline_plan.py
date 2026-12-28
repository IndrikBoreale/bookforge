"""Outline (M11): plan derived from the script, planned chapters of threads and setups."""

import json

import pytest

from app.llm import client as llm
from app.outline import service
from app.projects import store as projects
from tests.helpers import outline
from tests.helpers.outline import FakeClaude, approve_chapter, thread_states, track_answer

claude = outline.claude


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


def test_derive_plan_needs_an_outline(client, scripted):
    slug, fake = scripted
    asked = len(fake.calls)
    response = client.post(f"/api/projects/{slug}/outline/derive", json={})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "outline.no_outline"
    assert len(fake.calls) == asked


def test_derive_plan_from_an_outline_without_a_script(client, project):
    llm.set_llm(ScriptClaude())
    base = f"/api/projects/{project['slug']}/outline"
    client.put(base, json={"entries": [{"title": "Eins", "goal": "Mara sieht ein Licht."}]})
    result = client.post(f"{base}/derive", json={}).json()
    assert result == {"new_threads": 2, "new_setups": 2}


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
    from tests.helpers.migrations import make_old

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


def test_a_thread_that_no_text_opens_is_not_called_open(client, claude, project):
    """Deleting or tracking a chapter again can take the opening of a confirmed thread (#442)."""
    slug = project["slug"]
    for number in (1, 2):
        approve_chapter(slug, number)

    def thread(title: str, **values) -> int:
        body = {"title": title, **values}
        return client.post(f"/api/projects/{slug}/threads", json=body).json()["id"]

    opened = {"chapter": 2, "kind": "opened", "auto": True}
    lost = thread("Signal", events=[opened])
    thread("Fluch", events=[opened], planned_open_chapter=2)
    thread("Von Hand beendet", status="resolved")
    thread("Früher geplant", planned_open_chapter=1)
    assert client.post(f"/api/projects/{slug}/chapters/2/reopen").status_code == 200
    assert client.delete(f"/api/projects/{slug}/chapters/2").status_code == 204

    context = service.context_section(projects.get_project(slug), 2)
    known, to_open = context.split("In diesem Kapitel zu eröffnen")
    assert "- **Signal (noch nicht eröffnet)**" in known
    assert "- **Früher geplant (eröffnet, seit Kapitel 1)**" in known
    assert "- **Fluch (noch nicht eröffnet)** (Eröffnung geplant in Kapitel 2)" in to_open

    approve_chapter(slug, 2)
    assert client.post(f"/api/projects/{slug}/outline/track/2").status_code == 200
    prompt = claude.calls[-1]["prompt"]
    assert f"[{lost}] **Signal (noch nicht eröffnet)**" in prompt
    assert "**Von Hand beendet (aufgelöst)**" in prompt and "Kapitel ?" not in prompt
    # Its planned opening is this chapter, not an earlier one
    assert "**Fluch (noch nicht eröffnet)** (Eröffnung geplant in Kapitel 2)" in prompt
    assert "**Früher geplant (eröffnet, seit Kapitel 1)**" in prompt
    assert "mit genau seinem Titel" in prompt  # How to report that the text opens one of them


def test_the_text_opens_a_known_thread(client, claude, project):
    """Claude reports it as new; the known thread gets the opening, once, and no second one is
    created. Then no draft is told that it is not opened yet."""
    slug = project["slug"]
    approve_chapter(slug, 1)
    planned = {"title": "Fluch", "proposed": True, "planned_resolve_chapter": 4}
    for data in ({"title": "Signal"}, planned):
        client.post(f"/api/projects/{slug}/threads", json=data)
    new = [{"title": t, "description": "", "note": "Licht"} for t in ("signal", "Fluch", "Fluch")]
    claude.track = track_answer(new_threads=new)
    for _ in range(2):
        assert client.post(f"/api/projects/{slug}/outline/track/1").status_code == 200
        assert thread_states(slug) == {"Signal": ("opened", [1]), "Fluch": ("opened", [1])}
    assert "noch nicht" not in service.context_section(projects.get_project(slug), 2)
    # A text that opens neither takes the opening back, but not the plan
    claude.track = track_answer()
    client.post(f"/api/projects/{slug}/outline/track/1")
    assert thread_states(slug) == {"Signal": ("opened", []), "Fluch": ("opened", [])}
