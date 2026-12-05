"""System prompt as stable and changing cache blocks; the chapter context as cached prefix."""

from app.generation import context
from app.learning import service as learning
from app.learning.models import RuleCreate
from app.llm import client as llm
from app.llm.blocks import system_text
from app.projects import store as projects
from tests.helpers.chapters import draft

MARKER = {"type": "ephemeral"}
MARKER_1H = {"type": "ephemeral", "ttl": "1h"}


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
    params = _request(["stable", "changing"], prefix="chapter")
    assert params["system"] == [
        {"type": "text", "text": "stable", "cache_control": MARKER_1H},
        {"type": "text", "text": "changing", "cache_control": MARKER},
    ]
    content = params["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "chapter", "cache_control": MARKER}
    assert content[1] == {"type": "text", "text": "task"}


def test_request_keeps_at_most_two_system_markers():
    params = _request(["stable", "bible", "own"])
    assert [b["text"] for b in params["system"]] == ["stable", "bible\n\nown"]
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
