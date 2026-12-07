"""System prompt as stable and changing cache blocks; the chapter context as cached prefix."""

import pytest

from app.generation import context
from app.learning import service as learning
from app.learning.models import RuleCreate
from app.llm import blocks
from app.llm import client as llm
from app.llm.blocks import system_text
from app.projects import store as projects
from tests.helpers.chapters import draft

MARKER = {"type": "ephemeral"}
MARKER_1H = {"type": "ephemeral", "ttl": "1h"}


@pytest.fixture(autouse=True)
def any_length_caches(monkeypatch):
    """The short test texts would fall below the minimum cacheable length (blocks.py)."""
    monkeypatch.setattr(blocks, "min_cache_tokens", lambda model: 0)


def _request(system, prefix=None):
    return llm._request(
        system=system,
        prompt="task",
        model="m",
        max_tokens=10,
        effort="low",
        schema=None,
        prefix=prefix,
    )


def test_request_sends_one_cached_block_per_entry_in_order():
    params = _request(["stable", "changing"])
    assert params["system"] == [
        {"type": "text", "text": "stable", "cache_control": MARKER_1H},
        {"type": "text", "text": "changing", "cache_control": MARKER},
    ]
    assert params["messages"][0]["content"] == "task"


def test_with_a_prefix_the_changing_block_follows_the_chapter_context():
    params = _request(["stable", "changing"], prefix="chapter")
    assert params["system"] == [{"type": "text", "text": "stable", "cache_control": MARKER_1H}]
    assert params["messages"][0]["content"] == [
        {"type": "text", "text": "chapter", "cache_control": MARKER},
        {"type": "text", "text": "changing", "cache_control": MARKER},
        {"type": "text", "text": "task"},
    ]
    assert _request("one", prefix="chapter")["system"][0]["text"] == "one"


def _cached_prefix(params: dict) -> list[dict]:
    """The request up to the last cache marker before the changing part: system, then the
    user blocks before the first block that is not the chapter context."""
    return [*params["system"], params["messages"][0]["content"][0]]


def test_bible_change_after_a_draft_keeps_the_cached_chapter_prefix(client, book, claude):
    """Issue #242: entity extraction changes the Bible after every draft; the rewrite must
    still send the same cached prefix (system plus chapter context) up to the Bible."""
    raw = []

    def stream(**kwargs):
        raw.append(kwargs)
        yield from claude.stream(**kwargs)

    llm.set_stream_llm(stream)
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht", "brief": "Abend"})
    draft(client, book, 1)  # the fake's entity extraction proposes Jonas Brekke and Skarvik
    draft(client, book, 1, feedback="Mehr Wind.")
    params = [
        llm._request(
            system=c["system"],
            prompt=c["prompt"],
            prefix=c["prefix"],
            model="m",
            max_tokens=10,
            effort="low",
        )
        for c in raw
    ]
    assert len(params) == 2
    assert _cached_prefix(params[0]) == _cached_prefix(params[1])
    changing = [p["messages"][0]["content"][1]["text"] for p in params]
    assert "Skarvik" not in changing[0] and "Skarvik" in changing[1]


def test_request_keeps_at_most_three_system_markers():
    # A feature's own instructions after the Bible keep their own block (outline)
    params = _request(["stable", "bible", "own"])
    assert [b["text"] for b in params["system"]] == ["stable", "bible", "own"]
    params = _request(["stable", "bible", "own", "more"])
    assert [b["text"] for b in params["system"]][-1] == system_text(["own", "more"])
    assert _request("one")["system"] == [{"type": "text", "text": "one", "cache_control": MARKER}]
    assert system_text(["a", "b"]) == "a\n\nb" and system_text("a") == "a"


def test_bible_and_learned_rules_change_only_the_second_block(client, book):
    project = projects.get_project(book)
    before = context.system_blocks(project)
    assert len(before) == 2
    assert "Mara hütet den Leuchtturm" in before[0] and "Mara Lindqvist" in before[1]
    assert context.SEPARATOR.join(before) == context.system_prompt(project)

    client.post(
        f"/api/projects/{book}/bible",
        json={"type": "place", "name": "Skarvik", "aliases": [], "description": "Hafendorf."},
    )
    learning.create_rule(RuleCreate(language="de", text="Keine Adverbien auf -weise."))
    after = context.system_blocks(project)
    assert after[0] == before[0]
    assert "Skarvik" in after[1] and "Keine Adverbien auf -weise." in after[1]
    assert context.SEPARATOR.join(after) == context.system_prompt(project)
    keys = [k for k, _ in context.system_sections(project)]
    assert keys[-2:] == ["learned", "bible"]


def test_draft_and_rewrite_send_the_chapter_context_as_cached_prefix(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht", "brief": "Abend"})
    draft(client, book, 1)
    draft(client, book, 1, feedback="Mehr Wind.")
    first, rewrite = claude.stream_calls
    project = projects.get_project(book)
    chapter = context.chapter_context(project, 1)
    assert first["prefix"] == rewrite["prefix"] == chapter
    # The rewrite's new input is only the task: previous draft and feedback
    task = rewrite["prompt"][len(chapter) :]
    assert "Mehr Wind." in task and "Mara Lindqvist stieg" in task
    assert "Mehr Wind." not in rewrite["prefix"]


def test_stream_passes_the_prefix_to_the_api():
    seen = {}

    def fake(**kwargs):
        seen.update(kwargs)
        yield "x"

    llm.set_stream_llm(fake)
    assert list(llm.stream(system=["a", "b"], prefix="chapter", prompt="task")) == ["x"]
    assert seen["prefix"] == "chapter" and seen["system"] == ["a", "b"]
