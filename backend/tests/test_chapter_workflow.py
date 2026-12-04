"""Chapters (M3): planning from the outline, automatic check before review, book-review fixes."""

import json

from app.llm import client as llm
from tests.helpers.chapters import CHAPTER_ONE, EMPTY_SCRIPT_ANALYSIS, draft, sse
from tests.workflow import accept


def _script_with_timeline(client, slug):
    """Re-analyses the script so that it yields a timeline."""
    analysis = {**EMPTY_SCRIPT_ANALYSIS, "timeline": ["Herbst: Mara übernimmt den Leuchtturm"]}
    previous = llm._llm
    llm.set_llm(lambda **kwargs: json.dumps(analysis))
    assert client.post(f"/api/projects/{slug}/script-review/analyze").status_code == 200
    llm.set_llm(previous)


def test_chapters_are_planned_from_the_outline(client, book, claude):
    planning = client.get(f"/api/projects/{book}/chapters/planning").json()
    assert planning["ready"] is False
    assert planning["missing"] == ["outline", "timeline"]
    blocked = client.post(f"/api/projects/{book}/chapters/planning")
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == {
        "code": "planning.not_ready",
        "params": {"missing": "outline, timeline"},
    }

    client.put(
        f"/api/projects/{book}/outline",
        json={
            "entries": [
                {"title": "Das Licht", "goal": "Mara übernimmt den Turm", "events": "Sturm"},
                {"title": "Der Fremde", "goal": "Ein Schiff strandet"},
                {"title": "Finale", "goal": "Das Signal"},
            ]
        },
    )
    _script_with_timeline(client, book)
    planning = client.get(f"/api/projects/{book}/chapters/planning").json()
    assert planning["ready"] is True and planning["unplanned"] == [1, 2, 3]

    created = client.post(f"/api/projects/{book}/chapters/planning").json()
    assert [(c["number"], c["title"], c["status"]) for c in created] == [
        (1, "Das Licht", "planned"),
        (2, "Der Fremde", "planned"),
        (3, "Finale", "planned"),
    ]
    assert "Mara übernimmt den Turm" in created[0]["brief"] and "Sturm" in created[0]["brief"]
    assert client.post(f"/api/projects/{book}/chapters/planning").json() == []

    # A later chapter can be planned before the earlier ones are written
    beats = client.post(f"/api/projects/{book}/chapters/2/beats")
    assert beats.status_code == 200
    prompt = claude.calls[-1]["prompt"]
    assert "noch nicht geschrieben, nur geplant" in prompt
    assert "Mara übernimmt den Turm" in prompt
    assert "Ende des vorherigen Kapitels" not in prompt

    # Writing needs an approved plan; after approval the plan is fixed
    events = client.post(f"/api/projects/{book}/chapters/1/draft", json={}).text
    assert "chapter.plan_not_approved" in events
    approved = client.post(f"/api/projects/{book}/chapters/1/plan/approve").json()
    assert approved["status"] == "plan_approved"
    locked = client.patch(f"/api/projects/{book}/chapters/1", json={"beats": "Neu"})
    assert locked.json()["detail"]["code"] == "chapter.plan_locked"
    assert client.post(f"/api/projects/{book}/chapters/1/beats").status_code == 409
    reopened = client.post(f"/api/projects/{book}/chapters/1/plan/reopen").json()
    assert reopened["status"] == "planned"

    # An empty plan cannot be approved
    client.post(f"/api/projects/{book}/chapters", json={})
    empty = client.post(f"/api/projects/{book}/chapters/4/plan/approve")
    assert empty.json()["detail"]["code"] == "chapter.no_plan"


def test_automatic_check_comes_before_human_review(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht", "brief": "Abend"})
    assert draft(client, book, 1)[-1]["chapter"]["status"] == "review_pending"

    early = client.post(f"/api/projects/{book}/chapters/1/approve")
    assert early.status_code == 409
    assert early.json()["detail"]["code"] == "chapter.auto_check_missing"

    assert client.post(f"/api/projects/{book}/chapters/1/check").status_code == 200
    assert client.get(f"/api/projects/{book}/chapters/1").json()["status"] == "auto_checked"

    # Changed text needs a new automatic check
    edited = CHAPTER_ONE.replace("Lampe", "alte Lampe")
    saved = client.put(f"/api/projects/{book}/chapters/1/content", json={"content": edited})
    assert saved.json()["status"] == "review_pending"
    assert client.post(f"/api/projects/{book}/chapters/1/approve").status_code == 409

    approved = accept(client, book, 1).json()
    assert approved["status"] == "approved"
    # Plan reopening is only possible before any text exists
    assert client.post(f"/api/projects/{book}/chapters/1/plan/reopen").status_code == 409


def test_logic_issues_from_book_review_can_be_fixed(client, book, claude, tmp_path):
    for number, title in ((1, "Eins"), (2, "Zwei")):
        client.post(f"/api/projects/{book}/chapters", json={"title": title, "brief": "Abend"})
        if number == 2:  # Its own text, so the review finds no repeated phrases (#167)
            claude.chapter_text = "Am Morgen lag Nebel über dem Hafen. Jonas flickte Netze."
        draft(client, book, number)
        assert accept(client, book, number).json()["status"] == "approved"

    findings = [
        {
            "category": "contradiction",
            "severity": "high",
            "chapters": [1],
            "quote": "Sie zündete die Lampe an.",
            "explanation": "Die Lampe ist laut Story Bible elektrisch.",
            "suggestion": "Sie schaltet das Licht ein.",
        },
        {
            "category": "timeline",
            "severity": "low",
            "chapters": [2, 99],
            "quote": "",
            "explanation": "Zwischen den Kapiteln fehlt eine Nacht.",
            "suggestion": "",
        },
        {
            "category": "name",
            "severity": "low",
            "chapters": [],
            "quote": "",
            "explanation": "Nur im Bericht.",
            "suggestion": "",
        },
    ]

    def reviewer(**kwargs):
        schema = kwargs.get("schema")
        if schema and "findings" in schema["properties"]:
            return json.dumps({"findings": findings})
        return claude(**kwargs)

    llm.set_llm(reviewer)
    assert client.post(f"/api/projects/{book}/book/review", json={}).status_code == 200

    listed = client.get(f"/api/projects/{book}/chapters").json()
    assert [c["open_issues"] for c in listed] == [1, 1]
    issues = client.get(f"/api/projects/{book}/chapters/issues", params={"status": "open"}).json()
    assert [i["chapters"] for i in issues] == [[1], [2]]  # unknown chapter 99 dropped
    first, second = issues
    detail = client.get(f"/api/projects/{book}/chapters/1").json()
    assert [i["id"] for i in detail["issues"]] == [first["id"]]

    wrong = client.post(f"/api/projects/{book}/chapters/2/issues/{first['id']}/fix").text
    assert "issue.other_chapter" in wrong

    claude.chapter_text = "Mara schaltete das Licht ein."
    events = sse(client.post(f"/api/projects/{book}/chapters/1/issues/{first['id']}/fix"))
    assert events[-1]["type"] == "done"
    chapter = events[-1]["chapter"]
    # An accepted chapter is unlocked for the fix and has to pass both checks again
    assert chapter["status"] == "review_pending" and chapter["issues"] == []
    assert chapter["versions"][0]["kind"] == "regenerated"
    assert "Die Lampe ist laut Story Bible elektrisch." in chapter["versions"][0]["feedback"]
    assert "Sie zündete die Lampe an." in claude.stream_calls[-1]["prompt"]
    assert not (tmp_path / "data" / "projects" / book / "chapters" / "01-eins.md").exists()
    assert client.get(f"/api/projects/{book}/chapters/2").json()["status"] == "approved"

    fixed = client.get(f"/api/projects/{book}/chapters/issues").json()[0]
    assert fixed["status"] == "fixed" and fixed["fixed_chapter"] == 1
    again = client.post(f"/api/projects/{book}/chapters/1/issues/{first['id']}/fix").text
    assert "issue.not_open" in again

    dismissed = client.post(f"/api/projects/{book}/chapters/issues/{second['id']}/dismiss")
    assert dismissed.json()["status"] == "dismissed"
    assert accept(client, book, 1).json()["status"] == "approved"

    # A new book review replaces only open problems, fixed and dismissed ones stay
    findings[:] = findings[:1]
    client.post(f"/api/projects/{book}/book/review", json={})
    statuses = [i["status"] for i in client.get(f"/api/projects/{book}/chapters/issues").json()]
    assert statuses == ["fixed", "dismissed", "open"]
