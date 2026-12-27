"""M32: clarifying questions and scene plan without an API schema, so that they share the book
block with the draft (BOOKFORGE_PLAN_SHARES_CACHE, generation/plan_call.py, llm/described.py)."""

import json

import pytest

from app.clarify import service as clarify
from app.config import get_settings
from app.costs.tracker import connect
from app.errors import AppError
from app.generation import context, scenes
from app.llm import described, profiles
from app.llm.request import _request
from app.llm.schema import strict_schema
from app.projects import store as projects
from tests.helpers.chapters import SCENES
from tests.helpers.claude_sdk import FakeSdk

QUESTION = {
    "question": "Weiß Mara schon vom Verrat?",
    "options": ["Ja", "Nein"],
    "entity_name": None,
    "entity_type": None,
}
ANSWERS = {"clarify": {"questions": [QUESTION]}, "scene_plan": {"scenes": SCENES}}
SCHEMAS = {"clarify": clarify.SCHEMA, "scene_plan": strict_schema(scenes.ScenePlan)}


@pytest.fixture
def chapter(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht", "brief": "Abend"})
    return book


@pytest.fixture
def shared(monkeypatch):
    monkeypatch.setattr(get_settings(), "bookforge_plan_shares_cache", True)


def run(slug: str, kind: str):
    if kind == "clarify":
        return [q.question for q in clarify.ask(slug, 1)]
    return scenes.generate(projects.get_project(slug), 1).beats


def task(slug: str, kind: str) -> str:
    language = projects.get_project(slug).language
    if kind == "clarify":
        return clarify.T[language]["task"].format(number=1, max=clarify.MAX_QUESTIONS)
    return scenes.S[language]["task"].format(number=1)


def rows() -> list[tuple]:
    with connect() as conn:
        found = conn.execute("SELECT profile, action, model, effort FROM llm_usage ORDER BY id")
        return [tuple(r) for r in found]


KINDS = pytest.mark.parametrize("kind", ["clarify", "scene_plan"])


@KINDS
def test_switched_off_the_request_is_the_one_from_before(chapter, monkeypatch, kind):
    assert get_settings().bookforge_plan_shares_cache is False
    sdk = FakeSdk((json.dumps(ANSWERS[kind]), "end_turn")).install(monkeypatch)
    project = projects.get_project(chapter)
    call = profiles.kwargs(kind)
    expected = _request(
        system=context.system_blocks(project, 1),
        prefix=context.chapter_context(project, 1, include_examples=False),
        prompt=task(chapter, kind),
        model=call["model"],
        effort=call["effort"],
        max_tokens=6000 if kind == "clarify" else 16000,
        schema=SCHEMAS[kind],
    )
    run(chapter, kind)
    assert sdk.requests == [expected]


@KINDS
def test_switched_on_the_same_text_goes_out_with_the_json_described(
    chapter, monkeypatch, shared, kind
):
    sdk = FakeSdk((json.dumps(ANSWERS[kind]), "end_turn")).install(monkeypatch)
    project = projects.get_project(chapter)
    book, bible = context.system_blocks(project, 1)
    before = context.chapter_context(project, 1, include_examples=False)
    run(chapter, kind)
    [params] = sdk.requests
    call = profiles.kwargs(kind)
    assert params["model"] == call["model"]
    assert params["output_config"] == {"effort": call["effort"]}  # no format
    assert [b["text"] for b in params["system"]] == [book]
    prompt = params["messages"][0]["content"]
    assert isinstance(prompt, str)  # no cache marker: nobody sends this part again
    unchanged = "\n\n".join([before, bible, task(chapter, kind)])
    assert prompt.startswith(f"{unchanged}\n\n")
    description = prompt.removeprefix(f"{unchanged}\n\n")
    assert json.loads(description[description.index("{") :]) == SCHEMAS[kind]


@KINDS
@pytest.mark.parametrize("wrapped", ["{}", "```json\n{}\n```", "```\n{}\n```\n"])
def test_a_code_block_around_the_json_is_fine(chapter, monkeypatch, shared, kind, wrapped):
    answer = wrapped.replace("{}", json.dumps(ANSWERS[kind]))
    sdk = FakeSdk((answer, "end_turn")).install(monkeypatch)
    assert run(chapter, kind)
    assert len(sdk.requests) == 1


HALF_A_SCENE = {**SCENES[0], "title": ""}
BAD = [
    "Gern! Hier ist der Plan.",
    "",
    "[]",
    json.dumps({"plan": SCENES}),
    json.dumps({"scenes": SCENES[0]}),
    json.dumps({"scenes": [*SCENES, HALF_A_SCENE]}),
]


@pytest.mark.parametrize("bad", BAD)
def test_an_invalid_answer_is_asked_for_once_more_with_the_schema(
    chapter, monkeypatch, shared, bad
):
    def answer(params):
        good = "format" in params["output_config"]
        return (json.dumps(ANSWERS["scene_plan"]) if good else bad), "end_turn"

    sdk = FakeSdk(answer).install(monkeypatch)
    assert "Leuchtturm" in run(chapter, "scene_plan")
    first, second = sdk.requests
    assert second["model"] == first["model"]
    assert second["output_config"]["effort"] == first["output_config"]["effort"]
    assert second["output_config"]["format"]["schema"] == SCHEMAS["scene_plan"]
    # The same text without the description, and no one-hour write for a single call
    assert first["messages"][0]["content"].startswith(second["messages"][0]["content"])
    assert first["system"][0]["text"] == second["system"][0]["text"]
    assert all(b.get("cache_control", {}).get("ttl") is None for b in second["system"])
    model = profiles.model("scene_plan")
    assert rows() == [("scene_plan", "scene_plan", model, "medium")] * 2


@KINDS
def test_there_is_no_third_try(chapter, monkeypatch, shared, kind):
    # On a weak model, where an invalid answer else goes to the next stronger one
    monkeypatch.setattr(get_settings(), "bookforge_model_analysis", "claude-opus-5-6")
    monkeypatch.setattr(get_settings(), "bookforge_model_writer", "claude-opus-5-6")
    weak = {"profile": kind, "model": "claude-sonnet-5-5", "effort": "medium"}
    monkeypatch.setattr(profiles, "kwargs", lambda *args: dict(weak))
    sdk = FakeSdk(("kein JSON", "end_turn")).install(monkeypatch)
    with pytest.raises(AppError) as raised:
        run(chapter, kind)
    assert raised.value.detail["code"] == "llm.invalid_json"
    assert [r["model"] for r in sdk.requests] == ["claude-sonnet-5-5"] * 2


@pytest.mark.parametrize(
    ("stop", "code"), [("refusal", "llm.refused"), ("max_tokens", "llm.too_long")]
)
def test_a_refused_or_cut_answer_is_not_repeated(chapter, monkeypatch, shared, stop, code):
    sdk = FakeSdk(('{"scenes": [', stop)).install(monkeypatch)
    with pytest.raises(AppError) as raised:
        run(chapter, "scene_plan")
    assert raised.value.detail["code"] == code
    assert len(sdk.requests) == 1


@pytest.mark.parametrize("anew", [False, True])
def test_a_fallback_model_that_takes_over_partway(chapter, monkeypatch, shared, anew):
    """Without a schema the fallback model continues the text. Should it start anew, the answer is
    no JSON and is asked for once more."""
    whole = json.dumps(ANSWERS["scene_plan"])
    blocks = [whole[:30], None, whole if anew else whole[30:]]

    def answer(params):
        return (whole if "format" in params["output_config"] else blocks), "end_turn"

    sdk = FakeSdk(answer).install(monkeypatch)
    assert "Leuchtturm" in run(chapter, "scene_plan")
    assert len(sdk.requests) == (2 if anew else 1)


def test_no_question_is_a_valid_answer(chapter, monkeypatch, shared):
    """The prompt says: rather no question than an unnecessary one."""
    sdk = FakeSdk(('{"questions": []}', "end_turn")).install(monkeypatch)
    assert run(chapter, "clarify") == []
    assert len(sdk.requests) == 1


def test_a_description_has_the_schema_in_both_languages():
    for language in ("de", "en"):
        text = described.T[language]["json_only"].format(schema='{"a": 1}')
        assert text.endswith('{"a": 1}') and "JSON" in text
