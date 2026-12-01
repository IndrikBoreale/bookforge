import json

import pytest

from app.llm import client as llm
from tests.test_script_review import NOTES, PLOT


class TimelineFromScript:
    """Fake Claude for the script timeline: returns a fixed chronology."""

    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if "sufficient" in (kwargs.get("schema") or {}).get("properties", {}):
            return json.dumps(self.result)
        raise AssertionError("unexpected call")


def event(text, anchor="", chapter=0, keep=-1):
    return {"keep": keep, "time_anchor": anchor, "event": text, "chapter": chapter}


@pytest.fixture
def scripted(client, project):
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[
            ("files", ("plot.md", PLOT.encode())),
            ("files", ("figuren.md", NOTES.encode())),
        ],
    )
    return slug


def url(slug, path=""):
    return f"/api/projects/{slug}/script-timeline{path}"


def test_empty_before_generation(client, project):
    timeline = client.get(url(project["slug"])).json()
    assert timeline["events"] == []
    assert timeline["sufficient"] is None
    assert timeline["stale"] is False
    response = client.post(url(project["slug"], "/generate"))
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "script.empty"


def test_generate_from_script_and_propose_chapter_anchors(client, scripted):
    slug = scripted
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    fake = TimelineFromScript(
        {
            "sufficient": True,
            "note": "",
            "events": [
                event("Mara kommt nach Skarvik.", "Kindheit"),
                event("Mara übernimmt den Leuchtturm.", "Frühjahr 1203", chapter=1),
                event("   "),  # empty events are dropped
                event("Der Sturm zieht auf.", "Tag 3, Abend", chapter=7),  # no chapter 7
            ],
        }
    )
    llm.set_llm(fake)
    timeline = client.post(url(slug, "/generate")).json()
    assert [e["event"] for e in timeline["events"]] == [
        "Mara kommt nach Skarvik.",
        "Mara übernimmt den Leuchtturm.",
        "Der Sturm zieht auf.",
    ]
    assert all(e["status"] == "proposed" for e in timeline["events"])
    assert timeline["events"][0]["chapter"] is None
    assert timeline["sufficient"] is True
    assert timeline["applied_chapters"] == [1]
    assert "Mara ist 30 Jahre alt" in fake.calls[0]["prompt"]

    chapter = client.get(f"/api/projects/{slug}/timeline/1").json()["timeline"]
    assert chapter["time_anchor"] == "Frühjahr 1203"
    assert chapter["events"] == ["Mara übernimmt den Leuchtturm."]
    assert chapter["status"] == "proposed"


def test_insufficient_script_reports_what_is_missing(client, scripted):
    llm.set_llm(
        TimelineFromScript(
            {"sufficient": False, "note": "Das Script nennt keine Zeitangaben.", "events": []}
        )
    )
    timeline = client.post(url(scripted, "/generate")).json()
    assert timeline["sufficient"] is False
    assert timeline["note"] == "Das Script nennt keine Zeitangaben."
    assert timeline["events"] == []


def test_regeneration_keeps_confirmed_events_in_place(client, scripted):
    slug = scripted
    llm.set_llm(
        TimelineFromScript(
            {"sufficient": True, "note": "", "events": [event("A"), event("B"), event("C")]}
        )
    )
    timeline = client.post(url(slug, "/generate")).json()
    events = timeline["events"]
    # The author confirms and edits B, adds an own event and drops C.
    edited = [
        {**events[1], "event": "B (korrigiert)", "status": "confirmed"},
        {"time_anchor": "Tag 9", "event": "Eigenes Ereignis", "status": "confirmed"},
    ]
    saved = client.put(url(slug), json={"events": edited}).json()
    assert [e["event"] for e in saved["events"]] == ["B (korrigiert)", "Eigenes Ereignis"]
    own_id = saved["events"][1]["id"]
    assert own_id

    fake = TimelineFromScript(
        {
            "sufficient": True,
            "note": "",
            "events": [event("Neu davor"), event("ignored", keep=0), event("Neu danach")],
        }
    )
    llm.set_llm(fake)
    timeline = client.post(url(slug, "/generate")).json()
    assert [(e["event"], e["status"]) for e in timeline["events"]] == [
        ("Neu davor", "proposed"),
        ("B (korrigiert)", "confirmed"),
        ("Neu danach", "proposed"),
        ("Eigenes Ereignis", "confirmed"),  # left out by Claude: kept at the end
    ]
    assert "0: ? – B (korrigiert)" in fake.calls[0]["prompt"]

    confirmed = client.post(url(slug, "/confirm")).json()
    assert all(e["status"] == "confirmed" for e in confirmed["events"])


def test_confirmed_chapter_anchor_is_not_overwritten(client, scripted):
    slug = scripted
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    client.put(f"/api/projects/{slug}/timeline/1", json={"time_anchor": "Tag 1"})
    llm.set_llm(
        TimelineFromScript(
            {"sufficient": True, "note": "", "events": [event("X", "Tag 5", chapter=1)]}
        )
    )
    timeline = client.post(url(slug, "/generate")).json()
    assert timeline["applied_chapters"] == []
    chapter = client.get(f"/api/projects/{slug}/timeline/1").json()["timeline"]
    assert chapter["time_anchor"] == "Tag 1"


def test_script_change_marks_timeline_stale(client, scripted):
    slug = scripted
    llm.set_llm(TimelineFromScript({"sufficient": True, "note": "", "events": [event("A")]}))
    client.post(url(slug, "/generate"))
    assert client.get(url(slug)).json()["stale"] is False
    client.post(
        f"/api/projects/{slug}/script",
        files=[("files", ("plot.md", b"# Plot\nAlles anders."))],
    )
    assert client.get(url(slug)).json()["stale"] is True
