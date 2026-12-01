import json

import pytest

from app.errors import AppError
from app.llm import client as llm
from tests.fixtures import DE_PARAGRAPHS, long_text
from tests.workflow import accept, ready_to_write

CHAPTER_ONE = (
    "Mara Lindqvist stieg zum Leuchtturm hinauf.\n\n"
    "„Kommst du?“, rief Jonas Brekke vom Hafen in Skarvik.\n\n* * *\n\n"
    "Sie zündete die Lampe an."
)

EMPTY_SCRIPT_ANALYSIS = {
    "summary": "",
    "entities": [],
    "plot_points": [],
    "timeline": [],
    "world_rules": [],
    "open_questions": [],
    "contradictions": [],
}


class FakeClaude:
    """Answers depending on the task in the prompt and records all calls."""

    def __init__(self, chapter_text=CHAPTER_ONE):
        self.calls = []
        self.stream_calls = []
        self.chapter_text = chapter_text
        self.entities = [
            {
                "type": "character",
                "name": "Jonas Brekke",
                "aliases": ["Jonas"],
                "description": "Fischer am Hafen.",
            },
            {"type": "place", "name": "Skarvik", "aliases": [], "description": "Hafendorf."},
            # Conflict with an existing entry: skipped
            {"type": "character", "name": "Mara", "aliases": [], "description": "Doppelt."},
        ]

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        prompt = kwargs["prompt"]
        schema = kwargs.get("schema")
        if schema and "contradictions" in schema["properties"]:
            return json.dumps(EMPTY_SCRIPT_ANALYSIS)
        if schema:
            return json.dumps({"entities": self.entities})
        if "Szenenplan für Kapitel" in prompt:
            return "1. Leuchtturm: Mara bereitet die Nacht vor.\n2. Hafen: Jonas ruft."
        if "Fasse Kapitel" in prompt:
            return "Mara entzündet das Licht. Jonas lädt sie ins Dorf ein.\n\nWichtige Fakten: …"
        raise AssertionError(f"Unerwarteter Prompt: {prompt[-200:]}")

    def stream(self, **kwargs):
        self.stream_calls.append(kwargs)
        text = self.chapter_text
        for i in range(0, len(text), 20):
            yield text[i : i + 20]


@pytest.fixture
def claude():
    fake = FakeClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[("files", ("plot.md", "# Plot\nMara hütet den Leuchtturm von Skarvik.".encode()))],
    )
    # The script must be analysed before it may be used for writing
    previous = llm._llm
    llm.set_llm(FakeClaude())
    assert client.post(f"/api/projects/{slug}/script-review/analyze").status_code == 200
    llm.set_llm(previous)
    client.post(
        f"/api/projects/{slug}/bible",
        json={
            "type": "character",
            "name": "Mara Lindqvist",
            "aliases": ["Mara"],
            "description": "Leuchtturmwärterin.",
        },
    )
    return slug


def sse(response):
    events = []
    for block in response.text.split("\n\n"):
        if block.startswith("data: "):
            events.append(json.loads(block[6:]))
    return events


def draft(client, slug, number, feedback=""):
    ready_to_write(client, slug, number)
    response = client.post(
        f"/api/projects/{slug}/chapters/{number}/draft", json={"feedback": feedback}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return sse(response)


def test_chapters_are_created_in_order(client, book, claude):
    first = client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    assert first.status_code == 201
    assert first.json()["number"] == 1
    assert first.json()["status"] == "planned"

    # Chapters may be planned ahead, but not written before the previous one is accepted
    second = client.post(f"/api/projects/{book}/chapters", json={"brief": "Sturm"})
    assert second.status_code == 201
    assert second.json()["number"] == 2 and second.json()["status"] == "planned"
    ready_to_write(client, book, 2)
    blocked = draft(client, book, 2)
    assert blocked[-1]["code"] == "chapter.previous_not_approved"

    no_draft = accept(client, book, 1)
    assert no_draft.json()["detail"]["code"] == "chapter.no_draft"


def test_full_chapter_flow(client, book, claude, tmp_path):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht", "brief": "Abend"})

    beats = client.post(f"/api/projects/{book}/chapters/1/beats").json()
    assert beats["beats"].startswith("1. Leuchtturm")

    events = draft(client, book, 1)
    assert [e["type"] for e in events][-1] == "done"
    assert "".join(e["text"] for e in events if e["type"] == "text") == CHAPTER_ONE
    chapter = events[-1]["chapter"]
    assert chapter["status"] == "review_pending"
    assert chapter["content"] == CHAPTER_ONE
    assert chapter["versions"][0]["kind"] == "generated"
    assert {e["name"] for e in chapter["proposed_entities"]} == {"Jonas Brekke", "Skarvik"}
    assert events[-1]["warning"] is None

    # Prompt contains script, Bible, scene plan, notes and length target
    system = claude.stream_calls[0]["system"]
    prompt = claude.stream_calls[0]["prompt"]
    assert "Mara hütet den Leuchtturm" in system
    assert "**Mara Lindqvist**" in system
    assert "1. Leuchtturm" in prompt and "Abend" in prompt
    assert "etwa 3000 Wörter" in prompt

    # Editing creates a new version, unchanged text doesn't
    edited = CHAPTER_ONE.replace("Lampe", "alte Lampe")
    v2 = client.put(f"/api/projects/{book}/chapters/1/content", json={"content": edited}).json()
    assert [v["kind"] for v in v2["versions"]] == ["edited", "generated"]
    same = client.put(f"/api/projects/{book}/chapters/1/content", json={"content": edited}).json()
    assert len(same["versions"]) == 2

    # Rewrite with feedback: old version and feedback in the prompt
    claude.chapter_text = "Neue Fassung mit Mara und Jonas Brekke."
    claude.entities = [
        {"type": "character", "name": "Jonas Brekke", "aliases": [], "description": "Fischer."}
    ]
    events = draft(client, book, 1, feedback="Mehr Wind, weniger Dialog")
    prompt = claude.stream_calls[1]["prompt"]
    assert "Mehr Wind, weniger Dialog" in prompt and "alte Lampe" in prompt
    chapter = events[-1]["chapter"]
    assert chapter["versions"][0]["kind"] == "regenerated"
    assert chapter["versions"][0]["feedback"] == "Mehr Wind, weniger Dialog"
    # Skarvik no longer appears in the new text and disappears as a suggestion
    assert [e["name"] for e in chapter["proposed_entities"]] == ["Jonas Brekke"]

    approved = accept(client, book, 1).json()
    assert approved["status"] == "approved"
    assert approved["summary"].startswith("Mara entzündet")
    assert approved["proposed_entities"] == []
    bible = client.get(f"/api/projects/{book}/bible").json()
    jonas = next(e for e in bible if e["name"] == "Jonas Brekke")
    assert jonas["status"] == "confirmed" and jonas["first_chapter"] == 1

    path = tmp_path / "data" / "projects" / book / "chapters" / "01-das-licht.md"
    assert path.read_text("utf-8") == "# Das Licht\n\nNeue Fassung mit Mara und Jonas Brekke.\n"

    # Locked after approval
    locked = client.patch(f"/api/projects/{book}/chapters/1", json={"title": "Neu"})
    assert locked.json()["detail"]["code"] == "chapter.locked"
    assert draft(client, book, 1)[-1] == {
        "type": "error",
        "code": "chapter.locked",
        "params": {"number": 1},
    }


def test_next_chapter_gets_previous_context(client, book, claude):
    project_slug = book
    client.put(
        f"/api/projects/{project_slug}/style",
        json={"forbidden_words": ["plötzlich"], "guideline": "## Satzbau\n- Kurz."},
    )
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    claude.chapter_text = long_text(DE_PARAGRAPHS, repeat=30)
    draft(client, book, 1)
    accept(client, book, 1)

    second = client.post(f"/api/projects/{book}/chapters", json={"brief": "Sturm"})
    assert second.json()["number"] == 2
    claude.chapter_text = "Kapitel zwei."
    draft(client, book, 2)

    system = claude.stream_calls[-1]["system"]
    prompt = claude.stream_calls[-1]["prompt"]
    assert "## Satzbau\n- Kurz." in system
    assert "plötzlich" in system
    assert "Jonas Brekke" in system  # confirmed from chapter 1
    assert "Mara entzündet das Licht" in prompt  # Summary
    assert "Ende des vorherigen Kapitels" in prompt
    tail = prompt.split("Ende des vorherigen Kapitels (wörtlich)\n\n")[1].split("\n\n#")[0]
    assert tail.startswith("… ")
    assert len(tail.split()) <= 1201


def test_style_examples_from_sources(client, book, claude):
    files = [("files", ("eigen.txt", long_text(DE_PARAGRAPHS, repeat=20).encode()))]
    item = client.post("/api/library", files=files, data={"kind": "own"}).json()[0]
    client.put(f"/api/projects/{book}/style", json={"sources": [{"item_id": item["id"]}]})
    client.post(f"/api/projects/{book}/chapters", json={})
    client.patch(
        f"/api/projects/{book}/chapters/1",
        json={"beats": "1. Mara wischt die Linse am Leuchtturm und zündet die Lampe an."},
    )
    draft(client, book, 1)
    assert "Stilbeispiele aus der Bibliothek" in claude.stream_calls[0]["prompt"]


def test_reopen_and_delete_rules(client, book, claude, tmp_path):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Eins"})
    draft(client, book, 1)
    accept(client, book, 1)
    client.post(f"/api/projects/{book}/chapters", json={})

    blocked = client.post(f"/api/projects/{book}/chapters/1/reopen")
    assert blocked.json()["detail"]["code"] == "chapter.has_later"

    assert client.delete(f"/api/projects/{book}/chapters/2").status_code == 204
    reopened = client.post(f"/api/projects/{book}/chapters/1/reopen").json()
    assert reopened["status"] == "review_pending"
    assert not (tmp_path / "data" / "projects" / book / "chapters" / "01-eins.md").exists()
    assert client.delete(f"/api/projects/{book}/chapters/1").status_code == 204
    assert client.get(f"/api/projects/{book}/chapters").json() == []


def test_stream_failure_saves_nothing(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={})

    def broken(**kwargs):
        yield "Anfang"
        raise AppError(429, "llm.rate_limited")

    llm.set_stream_llm(broken)
    events = draft(client, book, 1)
    assert events[0] == {"type": "text", "text": "Anfang"}
    assert events[-1] == {"type": "error", "code": "llm.rate_limited", "params": {}}
    chapter = client.get(f"/api/projects/{book}/chapters/1").json()
    assert chapter["versions"] == [] and chapter["status"] == "plan_approved"


def test_extraction_failure_keeps_draft(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={})

    def no_json(**kwargs):
        if kwargs.get("schema"):
            return "kein json"
        return claude(**kwargs)

    llm.set_llm(no_json)
    events = draft(client, book, 1)
    assert events[-1]["type"] == "done"
    assert events[-1]["warning"]["code"] == "llm.invalid_json"
    assert events[-1]["chapter"]["content"] == CHAPTER_ONE


def test_without_api_key(client, book):
    client.post(f"/api/projects/{book}/chapters", json={})
    beats = client.post(f"/api/projects/{book}/chapters/1/beats")
    assert beats.json()["detail"]["code"] == "llm.no_api_key"
    events = draft(client, book, 1)
    assert events == [{"type": "error", "code": "llm.no_api_key", "params": {}}]


def test_busy_guard(book):
    from app.generation.pipeline import _Guard

    with _Guard(book, 1), pytest.raises(AppError) as exc, _Guard(book, 1):
        pass
    assert exc.value.detail["code"] == "chapter.busy"


def test_rejected_proposals_do_not_return(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={})
    chapter = draft(client, book, 1)[-1]["chapter"]
    skarvik = next(e for e in chapter["proposed_entities"] if e["name"] == "Skarvik")
    assert client.delete(f"/api/projects/{book}/bible/{skarvik['id']}").status_code == 204

    chapter = draft(client, book, 1, feedback="Nochmal")[-1]["chapter"]
    assert [e["name"] for e in chapter["proposed_entities"]] == ["Jonas Brekke"]

    # A manually created entry with that name is still possible
    manual = client.post(f"/api/projects/{book}/bible", json={"type": "place", "name": "Skarvik"})
    assert manual.status_code == 201


# --- Planning ahead, review order and logic fixes ---------------------------------------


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
