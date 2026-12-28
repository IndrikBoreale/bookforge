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
from app.llm.overrides import ProfileOverride, ProfileOverrides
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


def test_the_switch_is_on_as_shipped():
    assert type(get_settings()).model_fields["bookforge_plan_shares_cache"].default is True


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


def scenes_with(**changes) -> str:
    """A plan whose second scene has changed; a field that is None is left out."""
    second = {k: v for k, v in {**SCENES[1], **changes}.items() if v is not None}
    return json.dumps({"scenes": [SCENES[0], second]})


def question_with(**changes) -> str:
    return json.dumps({"questions": [{**QUESTION, **changes}]})


def question_without(key: str) -> str:
    return json.dumps({"questions": [{k: v for k, v in QUESTION.items() if k != key}]})


GERMAN = {"titel": "Hafen", "ort": "Hafen", "zeit": "", "figuren": [], "zusammenfassung": "Ruf."}
# What the API schema would rule out, by kind of call
BAD = [
    ("scene_plan", "Gern! Hier ist der Plan."),
    ("scene_plan", ""),
    ("scene_plan", "[]"),
    ("scene_plan", json.dumps({"plan": SCENES})),
    ("scene_plan", json.dumps({"scenes": SCENES[0]})),
    ("scene_plan", json.dumps({"scenes": [SCENES[0], GERMAN]})),
    ("scene_plan", scenes_with(characters="Mara, Jonas")),
    ("scene_plan", scenes_with(characters=None)),
    ("scene_plan", scenes_with(characters=[{"name": "Mara"}, "Jonas"])),
    ("scene_plan", scenes_with(title=None)),
    ("scene_plan", scenes_with(summary=["Jonas ruft."])),
    *(("scene_plan", scenes_with(**{key: None})) for key in ("pov", "place", "time")),
    ("clarify", json.dumps([QUESTION])),
    ("clarify", '{"questions": null}'),
    ("clarify", question_with(options=["Ja", 1])),
    ("clarify", question_with(options="Ja oder nein")),
    ("clarify", question_with(entity_type="Figur")),
    ("clarify", question_without("entity_name")),
    ("clarify", question_without("entity_type")),
]


@pytest.mark.parametrize(("kind", "bad"), BAD)
def test_an_invalid_answer_is_asked_for_once_more_with_the_schema(
    chapter, monkeypatch, shared, kind, bad
):
    def answer(params):
        good = "format" in params["output_config"]
        return (json.dumps(ANSWERS[kind]) if good else bad), "end_turn"

    sdk = FakeSdk(answer).install(monkeypatch)
    assert run(chapter, kind)
    first, second = sdk.requests
    assert second["model"] == first["model"]
    assert second["output_config"]["effort"] == first["output_config"]["effort"]
    assert second["output_config"]["format"]["schema"] == SCHEMAS[kind]
    # The same text without the description, and no one-hour write for a single call
    assert first["messages"][0]["content"].startswith(second["messages"][0]["content"])
    assert first["system"][0]["text"] == second["system"][0]["text"]
    assert all(b.get("cache_control", {}).get("ttl") is None for b in second["system"])
    assert rows() == [(kind, kind, profiles.model(kind), "medium")] * 2


# What the API schema lets through: such an item is dropped, as without the switch
OVER_LIMIT = [
    question_with(options=["Ja"]),
    question_with(options=["a", "b", "c", "d", "e"]),
    question_with(options=["Ja", "ja "]),
    question_with(question="Weiß Mara es? " * 40),
]


@pytest.mark.parametrize("on", [False, True])
@pytest.mark.parametrize("over", OVER_LIMIT)
def test_a_question_over_the_limits_is_dropped_without_a_second_call(
    chapter, monkeypatch, on, over
):
    monkeypatch.setattr(get_settings(), "bookforge_plan_shares_cache", on)
    both = {"questions": [*json.loads(over)["questions"], QUESTION]}
    sdk = FakeSdk((json.dumps(both), "end_turn")).install(monkeypatch)
    assert run(chapter, "clarify") == [QUESTION["question"]]
    assert len(sdk.requests) == 1


@pytest.mark.parametrize("on", [False, True])
def test_a_scene_with_an_empty_title_is_dropped_too(chapter, monkeypatch, on):
    monkeypatch.setattr(get_settings(), "bookforge_plan_shares_cache", on)
    sdk = FakeSdk((scenes_with(title=""), "end_turn")).install(monkeypatch)
    beats = run(chapter, "scene_plan")
    assert "Leuchtturm" in beats and "Hafen" not in beats
    assert len(sdk.requests) == 1


def test_an_extra_key_is_no_reason_for_a_second_call(chapter, monkeypatch, shared):
    sdk = FakeSdk((scenes_with(note="x"), "end_turn")).install(monkeypatch)
    assert "Hafen" in run(chapter, "scene_plan")
    assert len(sdk.requests) == 1


HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"


@KINDS
@pytest.mark.parametrize(
    ("override", "asked"),
    [
        ({}, [OPUS, OPUS]),
        ({"role": "review"}, [SONNET, OPUS]),
        ({"role": "fast"}, [HAIKU, SONNET]),
        ({"model": OPUS, "role": "fast"}, [OPUS, OPUS]),
    ],
)
def test_the_repeat_goes_to_the_next_stronger_role_and_is_the_last(
    chapter, monkeypatch, shared, kind, override, asked
):
    profiles.save_overrides(ProfileOverrides(profiles={kind: ProfileOverride(**override)}))
    sdk = FakeSdk(("kein JSON", "end_turn")).install(monkeypatch)
    with pytest.raises(AppError) as raised:
        run(chapter, kind)
    assert raised.value.detail["code"] == "llm.invalid_json"
    assert [r["model"] for r in sdk.requests] == asked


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
