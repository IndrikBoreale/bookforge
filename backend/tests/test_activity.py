"""Activity feed (append-only event log per project), and the timeline check that feeds it."""

from app.activity import service as activity
from tests.helpers import timeline
from tests.helpers.chapters import draft
from tests.helpers.timeline import approve_chapter

claude = timeline.claude
book = timeline.book


def _kinds(events):
    return [(e["kind"], e["chapter"]) for e in events]


def test_flows_record_events_newest_first(client, book, claude):
    slug, _ = book
    approve_chapter(client, slug, 1)  # draft, automatic check, approval
    client.post(f"/api/projects/{slug}/chapters", json={"title": "K2"})
    draft(client, slug, 2)
    # A check without conflicts records nothing
    client.post(f"/api/projects/{slug}/timeline/2/check")
    kinds = [e["kind"] for e in client.get(f"/api/projects/{slug}/activity").json()]
    assert "contradictions_found" not in kinds

    claude.conflicts = [
        {
            "category": "injury",
            "severity": "high",
            "entity": "Mara Lindqvist",
            "quote": "Sie zündete die Lampe an.",
            "explanation": "Die Schnittwunde ist verschwunden.",
            "suggestion": "Verband erwähnen.",
        }
    ]
    report = client.post(f"/api/projects/{slug}/timeline/2/check").json()
    assert report["as_of"] == 1
    assert report["conflicts"][0]["category"] == "injury"
    check_prompt = claude.calls[-1]["prompt"]
    assert "Schnittwunde an der linken Hand" in check_prompt
    assert "Prüfe Kapitel 2" in check_prompt

    events = client.get(f"/api/projects/{slug}/activity").json()
    assert _kinds(events) == [
        ("contradictions_found", 2),
        ("chapter_drafted", 2),
        ("chapter_approved", 1),
        ("check_done", 1),
        ("chapter_drafted", 1),
    ]
    assert events[0]["params"] == {"count": 1}
    assert events[-1]["params"] == {"version_kind": "generated"}
    assert events[0]["project"] == slug
    assert events[0]["project_title"] == "Die Nebelküste"


def test_all_projects_feed_merges_and_limits(client, project):
    other = client.post("/api/projects", json={"title": "Zweites Buch", "genre": "fantasy"})
    second = other.json()["slug"]
    activity.record(project["slug"], "beta_report_done", count=3)
    activity.record(second, "autopilot_finished", 4)
    activity.record(project["slug"], "autopilot_failed", 2)

    events = client.get("/api/activity").json()
    assert [(e["project"], e["kind"]) for e in events] == [
        (project["slug"], "autopilot_failed"),
        (second, "autopilot_finished"),
        (project["slug"], "beta_report_done"),
    ]
    assert events[1]["project_title"] == "Zweites Buch"
    assert len(client.get("/api/activity?limit=2").json()) == 2


def test_limit_and_unknown_project(client, project):
    slug = project["slug"]
    assert client.get(f"/api/projects/{slug}/activity").json() == []
    assert client.get(f"/api/projects/{slug}/activity?limit=0").status_code == 422
    missing = client.get("/api/projects/nope/activity")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "project.not_found"


def test_record_never_raises(project, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr("app.activity.store.append", broken)
    activity.record(project["slug"], "chapter_approved", 1)  # only logged


def test_autopilot_end_is_recorded(project):
    from datetime import UTC, datetime

    from app.autopilot.models import AutopilotRun
    from app.autopilot.state import record_end

    slug = project["slug"]
    for status in ("finished", "cancelled", "failed"):
        run = AutopilotRun(chapter=3, status=status, started_at=datetime.now(UTC))
        record_end(slug, run)
    events = activity.for_project(slug, 10)
    assert [(e.kind, e.chapter) for e in events] == [
        ("autopilot_failed", 3),
        ("autopilot_finished", 3),
    ]


def test_old_events_are_pruned(project, monkeypatch):
    from app.activity import store

    monkeypatch.setattr(store, "KEEP", 3)
    slug = project["slug"]
    for n in range(1, 6):
        activity.record(slug, "chapter_drafted", n)
    events = activity.for_project(slug, 10)
    assert [e.chapter for e in events] == [5, 4, 3]


def test_all_projects_feed_is_cached_until_a_db_changes(client, project, monkeypatch):
    from app.activity import store

    slug = project["slug"]
    activity.record(slug, "chapter_drafted", 1)
    assert len(activity.for_all(5)) == 1  # fills the cache

    reads = []
    real = store.latest
    monkeypatch.setattr(store, "latest", lambda *a: reads.append(a[0]) or real(*a))
    assert len(activity.for_all(5)) == 1
    assert len(activity.for_all(3)) == 1  # a smaller limit is served from the cache too
    assert reads == []

    activity.record(slug, "chapter_drafted", 2)  # a new event invalidates the project
    assert [e.chapter for e in activity.for_all(5)] == [2, 1]
    assert reads == [slug]
    # A write from elsewhere (another process) changes the file stamp
    from app.projects.db import connect

    with connect(slug) as conn:
        conn.execute("DELETE FROM activity_events WHERE chapter = 1")
    assert [e.chapter for e in activity.for_all(5)] == [2]
    assert reads == [slug, slug]
