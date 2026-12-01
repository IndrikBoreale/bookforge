import json

import pytest

from app.errors import AppError
from app.llm import client as llm
from tests.fixtures import DE_PARAGRAPHS, long_text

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

    blocked = client.post(f"/api/projects/{book}/chapters", json={})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "chapter.previous_not_approved"

    no_draft = client.post(f"/api/projects/{book}/chapters/1/approve")
    assert no_draft.json()["detail"]["code"] == "chapter.no_draft"


def test_full_chapter_flow(client, book, claude, tmp_path):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht", "brief": "Abend"})

    beats = client.post(f"/api/projects/{book}/chapters/1/beats").json()
    assert beats["beats"].startswith("1. Leuchtturm")

    events = draft(client, book, 1)
    assert [e["type"] for e in events][-1] == "done"
    assert "".join(e["text"] for e in events if e["type"] == "text") == CHAPTER_ONE
    chapter = events[-1]["chapter"]
    assert chapter["status"] == "draft"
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

    approved = client.post(f"/api/projects/{book}/chapters/1/approve").json()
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
    client.post(f"/api/projects/{book}/chapters/1/approve")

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
    client.post(f"/api/projects/{book}/chapters/1/approve")
    client.post(f"/api/projects/{book}/chapters", json={})

    blocked = client.post(f"/api/projects/{book}/chapters/1/reopen")
    assert blocked.json()["detail"]["code"] == "chapter.has_later"

    assert client.delete(f"/api/projects/{book}/chapters/2").status_code == 204
    reopened = client.post(f"/api/projects/{book}/chapters/1/reopen").json()
    assert reopened["status"] == "draft"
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
    assert chapter["versions"] == [] and chapter["status"] == "planned"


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
    events = draft(client, book, 1)
    assert events == [{"type": "error", "code": "llm.no_api_key", "params": {}}]
    beats = client.post(f"/api/projects/{book}/chapters/1/beats")
    assert beats.json()["detail"]["code"] == "llm.no_api_key"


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
