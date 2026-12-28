"""M32: which part of each call has which cache marker, seen in the request the SDK would send."""

import json

import pytest

from app.chapters.models import PassageRequest
from app.config import get_settings
from app.generation import context, passage
from app.llm import blocks
from app.projects import store as projects
from tests.helpers.chapters import CHAPTER_ONE, draft, sse
from tests.helpers.claude_sdk import FakeSdk

M5, M1H = blocks.MARKER, blocks.MARKER_1H
# System blocks, then the blocks of the message; a plain text has no marker
CONTEXT = [M5, M5, None]


@pytest.fixture
def chapter(client, book, claude, monkeypatch):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht", "brief": "Abend"})
    draft(client, book, 1)
    # The short test texts are below the minimum the models cache
    monkeypatch.setattr(blocks, "min_cache_tokens", lambda model: 0)
    return book


def answer(params: dict) -> tuple[str, str]:
    schema = params["output_config"].get("format", {}).get("schema", {})
    return (json.dumps({k: [] for k in schema.get("properties", {})}) or "x"), "end_turn"


def markers(params: dict) -> tuple[list, list]:
    content = params["messages"][0]["content"]
    message = content if isinstance(content, list) else [{"text": content}]
    return [b.get("cache_control") for b in params["system"]], [
        b.get("cache_control") for b in message
    ]


def passage_body(**extra) -> dict:
    return {"content": CHAPTER_ONE, "start": 0, "end": 20, **extra}


def call(client, slug: str, kind: str) -> None:
    base = f"/api/projects/{slug}"
    # A second chapter: questions and a scene plan belong to one without a text
    client.post(f"{base}/chapters", json={"title": "Morgen", "brief": "Früh"})
    if kind == "questions":
        client.post(f"{base}/chapters/2/questions")
    elif kind == "scenes":
        client.post(f"{base}/chapters/2/beats")
    elif kind == "draft":
        sse(client.post(f"{base}/chapters/1/draft", json={}))
    elif kind == "rewrite":
        sse(client.post(f"{base}/chapters/1/draft", json={"feedback": "Mehr Wind."}))
    elif kind == "passage":
        sse(client.post(f"{base}/chapters/1/passage", json=passage_body()))
    elif kind == "autopilot passage":
        passage.rewrite_passage(slug, 1, PassageRequest(**passage_body()))
    elif kind == "outline":
        client.post(f"{base}/outline/generate", json={})
    elif kind == "derive":
        client.put(f"{base}/outline", json={"entries": [{"title": "Licht"}]})
        client.post(f"{base}/outline/derive", json={})


@pytest.mark.parametrize(
    ("kind", "shares", "expected"),
    [
        ("questions", False, ([M1H], CONTEXT)),
        ("scenes", False, ([M1H], CONTEXT)),
        ("questions", True, ([M1H], [None])),
        ("scenes", True, ([M1H], [None])),
        ("draft", False, ([M1H], CONTEXT)),
        ("rewrite", False, ([M1H], CONTEXT)),
        ("passage", False, ([M1H], CONTEXT)),
        ("autopilot passage", False, ([M1H], CONTEXT)),
        # Rarely generated again within the hour, and no other call can read their cache entry
        ("outline", False, ([M5], [None])),
        ("derive", False, ([M5], [None])),
    ],
)
def test_markers_per_call(client, chapter, monkeypatch, kind, shares, expected):
    monkeypatch.setattr(get_settings(), "bookforge_plan_shares_cache", shares)
    sdk = FakeSdk(answer).install(monkeypatch)
    call(client, chapter, kind)
    params = sdk.requests[0]
    assert markers(params) == expected
    system, message = expected
    lifetimes = [m == M1H for m in [*system, *message] if m]
    assert len(lifetimes) <= 4
    assert lifetimes == sorted(lifetimes, reverse=True)  # one hour before five minutes


def test_variants_and_the_draft_send_the_same_cached_part(client, chapter, monkeypatch):
    """Up to the last marker, or a variant would write what it should read."""
    sdk = FakeSdk(("Es dämmert.", "end_turn")).install(monkeypatch)
    url = f"/api/projects/{chapter}/chapters/1"
    sse(client.post(f"{url}/passage", json=passage_body(variants=3)))
    variants = [(p["system"], p["messages"][0]["content"][:2]) for p in sdk.requests]
    assert len(variants) == 3 and variants[0] == variants[1] == variants[2]
    sse(client.post(f"{url}/draft", json={}))
    drafted = next(p for p in sdk.requests[3:] if "format" not in p["output_config"])
    assert (drafted["system"], drafted["messages"][0]["content"][:2]) == variants[0]
    assert drafted["output_config"] == sdk.requests[0]["output_config"]  # the same effort, too


def test_a_passage_has_the_text_from_before_with_the_bible_behind_the_context(chapter):
    """The one intended change of order: Bible and chapter context have changed places."""
    project = projects.get_project(chapter)
    data = PassageRequest(**passage_body(instruction="Kürzer"))
    system, before, rest = passage.passage_parts(chapter, 1, data)
    assert system == context.system_blocks(project, 1)
    assert before == context.chapter_context(project, 1)
    assert "<passage>" in rest and "Kürzer" in rest


def test_outline_calls_keep_their_text(client, chapter, monkeypatch):
    from app.outline.prompts import T

    sdk = FakeSdk(answer).install(monkeypatch)
    whole = context.system_prompt(projects.get_project(chapter))
    for kind, key in (("outline", "outline_system"), ("derive", "derive_system")):
        sdk.requests.clear()
        call(client, chapter, kind)
        assert sdk.requests[0]["system"][0]["text"] == f"{whole}\n\n{T['de'][key]}"
