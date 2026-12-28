"""Model and effort per call profile from `data/ai-profiles.json`, and the one second try of an
invalid structured answer on the next stronger model (M32)."""

import json
import logging

import pytest
from pydantic import BaseModel

from app.config import get_settings
from app.costs import tracker
from app.costs.estimate import estimate
from app.db import connect
from app.errors import AppError
from app.llm import client as llm
from app.llm import profiles
from app.llm.overrides import ProfileOverride, ProfileOverrides
from app.llm.typed import complete_model
from tests.helpers.claude_sdk import FakeSdk
from tests.helpers.llm import FakeLLM

OPUS, SONNET, HAIKU = "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"
CHECK = "claude-sonnet-5-6"


def path():
    return get_settings().bookforge_data / "ai-profiles.json"


def write(data) -> None:
    path().parent.mkdir(parents=True, exist_ok=True)
    path().write_text(data if isinstance(data, str) else json.dumps(data), "utf-8")


def sent(name: str, chosen: str | None = None) -> tuple[str, str]:
    call = profiles.kwargs(name, chosen)
    return call["model"], call["effort"]


def test_overrides_apply_at_once_to_calls_and_estimates(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Ankunft"})
    before = estimate(book, "clarify", 1)
    assert (before.model, sent("clarify")) == (OPUS, (OPUS, "medium"))
    write({"profiles": {"clarify": {"role": "review", "effort": "low"}}})
    assert sent("clarify") == (SONNET, "low")
    after = estimate(book, "clarify", 1)
    assert after.model == SONNET and after.cost_usd < before.cost_usd
    write({"profiles": {"clarify": {"role": "review", "model": "claude-opus-5-6"}}})
    assert sent("clarify") == ("claude-opus-5-6", "medium")
    path().unlink()
    assert sent("clarify") == (OPUS, "medium")


def test_a_model_picked_for_the_call_beats_the_override():
    write({"profiles": {"autopilot_review": {"model": "claude-opus-5-6", "effort": "high"}}})
    assert sent("autopilot_review", "claude-picked") == ("claude-picked", "high")
    # The user always picks the model of a beta reading; only its effort can be set
    write({"profiles": {"beta_recap": {"effort": "medium"}}})
    assert sent("beta_recap", "claude-picked") == ("claude-picked", "medium")


@pytest.mark.parametrize(
    "content", ["{broken", "[]", '{"profiles": []}', '{"profiles": {"clarify": "review"}}']
)
def test_an_unusable_file_changes_nothing(content):
    write(content)
    assert sent("clarify") == (OPUS, "medium")


def test_wrong_entries_are_ignored_one_by_one_and_logged(caplog):
    clarify = {"role": "best", "effort": "low"}
    craft = {"role": "review", "effort": "maximal"}
    write({"profiles": {"gone": {"effort": "low"}, "clarify": clarify, "craft": craft}})
    with caplog.at_level(logging.WARNING):
        assert sent("clarify") == (OPUS, "low")
    assert sent("craft") == (SONNET, "medium")
    assert "'gone'" in caplog.text and "'best'" in caplog.text and "'maximal'" in caplog.text


def test_every_ignored_case_is_logged(caplog):
    for content, said in [
        ({"profiles": ["clarify"]}, "the whole file"),
        ({"clarify": {"effort": "low"}}, "the whole file"),
        ("{broken", "the whole file"),
        ({"profiles": {"clarify": "review"}}, "'clarify' that are no object"),
        ({"profiles": {"clarify": {"modell": "x"}}}, "unknown field 'modell'"),
    ]:
        caplog.clear()
        write(content)
        assert sent("clarify") == (OPUS, "medium")
        assert said in caplog.text


def test_a_mistake_is_logged_once_per_change_of_the_file(caplog):
    write({"profiles": {"clarify": {"effort": "maximal"}}})
    for _ in range(3):
        sent("clarify")
        sent("craft")
    assert len(caplog.records) == 1
    write({"profiles": {"clarify": {"effort": "minimal"}}})
    sent("clarify")
    assert len(caplog.records) == 2


def test_a_file_with_a_byte_order_mark_is_read():
    write("\ufeff" + json.dumps({"profiles": {"clarify": {"effort": "low"}}}))
    assert sent("clarify") == (OPUS, "low")


def test_save_and_read():
    chosen = {"craft": ProfileOverride(model=" claude-opus-5-6 "), "clarify": ProfileOverride()}
    saved = profiles.save_overrides(ProfileOverrides(profiles=chosen))
    assert saved == profiles.overrides()
    assert saved.profiles == {"craft": ProfileOverride(model="claude-opus-5-6")}
    assert json.loads(path().read_text("utf-8")) == {
        "profiles": {"craft": {"model": "claude-opus-5-6"}}
    }
    with pytest.raises(ValueError):
        profiles.save_overrides(ProfileOverrides(profiles={"gone": ProfileOverride()}))
    profiles.save_overrides(ProfileOverrides())
    assert not path().exists()


# --- Second try -------------------------------------------------------------------------


class Answer(BaseModel):
    text: str


def ask(profile: str, answers: list, **kwargs):
    """The models asked, in order, and the answer or the error code."""
    left = iter(answers)
    fake = FakeLLM(fallback=lambda **kw: next(left)).install()
    try:
        result = complete_model(Answer, profile=profile, system="s", prompt="p", **kwargs).text
    except AppError as exc:
        result = exc.detail["code"]
    assert len({call["effort"] for call in fake.calls}) == 1
    return [call["model"] for call in fake.calls], result


class Texts(BaseModel):
    texts: list[str]


GOOD = '{"text": "gut"}'


def test_an_invalid_answer_goes_once_to_the_next_stronger_role():
    assert ask("content_notes", ["{", GOOD]) == ([HAIKU, SONNET], "gut")
    assert ask("chapter_summary", ["{", GOOD]) == ([SONNET, OPUS], "gut")
    assert ask("content_notes", ["{", "{", GOOD]) == ([HAIKU, SONNET], "llm.invalid_json")
    assert ask("content_notes", [GOOD]) == ([HAIKU], "gut")


def test_an_answer_that_does_not_fit_the_model_counts_as_invalid():
    odd = '{"text": 1}'
    assert ask("chapter_summary", [odd, GOOD]) == ([SONNET, OPUS], "gut")
    assert ask("chapter_summary", ["{", odd, GOOD]) == ([SONNET, OPUS], "llm.invalid_json")
    assert ask("clarify", [odd, GOOD]) == ([OPUS], "llm.invalid_json")


def test_a_dropped_list_item_is_no_invalid_answer():
    fake = FakeLLM(fallback=lambda **kw: '{"texts": ["a", 1, "b"]}').install()
    answer = complete_model(Texts, profile="entity_extraction", system="s", prompt="p")
    assert (answer.texts, len(fake.calls)) == (["a", "b"], 1)


@pytest.mark.parametrize("profile", ["clarify", "scene_plan"])
def test_the_strongest_role_has_no_second_try(profile):
    assert ask(profile, ["{", GOOD]) == ([OPUS], "llm.invalid_json")


def test_a_picked_model_and_an_override_are_the_first_try():
    assert ask("autopilot_verify", ["{", GOOD], model=HAIKU) == ([HAIKU, SONNET], "gut")
    assert ask("autopilot_review", ["{", GOOD], model="claude-x") == (["claude-x", OPUS], "gut")
    assert ask("autopilot_verify", ["{", GOOD], model=OPUS) == ([OPUS], "llm.invalid_json")
    write({"profiles": {"clarify": {"role": "fast"}, "craft": {"model": "claude-opus-5-6"}}})
    assert ask("clarify", ["{", GOOD]) == ([HAIKU, SONNET], "gut")
    assert ask("craft", ["{", GOOD]) == (["claude-opus-5-6", OPUS], "gut")


def test_roles_with_the_same_model_are_skipped(monkeypatch):
    monkeypatch.setenv("BOOKFORGE_MODEL_REVIEW", HAIKU)
    get_settings.cache_clear()
    assert ask("content_notes", ["{", GOOD]) == ([HAIKU, OPUS], "gut")


@pytest.mark.parametrize(
    ("profile", "used"),
    [
        # The role `check` is not on the ladder: straight to the analysis model
        ("craft", [CHECK, OPUS]),
        ("timeline_check", [CHECK, OPUS]),
        ("entity_extraction", [HAIKU, SONNET]),
        ("autopilot_review", [SONNET, OPUS]),  # `review` leads to `analysis`, not to `check`
    ],
)
def test_the_switched_profiles_fall_back_to_a_stronger_model(profile, used):
    assert ask(profile, ["{", GOOD]) == (used, "gut")


def test_both_calls_are_recorded(monkeypatch):
    stops = iter([("", "schema_enforcement_failed"), (GOOD, "end_turn")])
    FakeSdk(lambda params: next(stops)).install(monkeypatch)
    answer = complete_model(Answer, profile="entity_extraction", system="s", prompt="p")
    assert answer.text == "gut"
    with connect() as conn:
        rows = conn.execute("SELECT profile, model, stop_reason FROM llm_usage").fetchall()
    assert [tuple(row) for row in rows] == [
        ("entity_extraction", HAIKU, "schema_enforcement_failed"),
        ("entity_extraction", SONNET, "end_turn"),
    ]


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_other_failures_are_not_asked_again(monkeypatch, stop_reason):
    sdk = FakeSdk(("{", stop_reason)).install(monkeypatch)
    with pytest.raises(AppError):
        complete_model(Answer, profile="chapter_summary", system="s", prompt="p")
    assert len(sdk.requests) == 1


def refusing(monkeypatch, *stops: str):
    left = iter(stops)
    return FakeSdk(lambda params: (GOOD, next(left))).install(monkeypatch)


def used() -> list[tuple[str, str]]:
    with connect() as conn:
        rows = conn.execute("SELECT model, stop_reason FROM llm_usage ORDER BY id").fetchall()
    return [tuple(row) for row in rows]


def test_a_refusal_without_server_fallback_goes_once_to_the_stronger_model(monkeypatch):
    refusing(monkeypatch, "refusal", "end_turn")
    answer = complete_model(Answer, profile="entity_extraction", system="s", prompt="p")
    assert answer.text == "gut"
    assert used() == [(HAIKU, "refusal"), (SONNET, "end_turn")]


@pytest.mark.parametrize("second", ["refusal", "schema_enforcement_failed"])
def test_a_refusal_is_never_followed_by_a_third_call(monkeypatch, second):
    sdk = refusing(monkeypatch, "refusal", second, "end_turn")
    with pytest.raises(AppError):
        complete_model(Answer, profile="entity_extraction", system="s", prompt="p")
    assert len(sdk.requests) == 2


@pytest.mark.parametrize(("writer", "asked"), [(CHECK, [CHECK, OPUS]), ("claude-x", [CHECK, OPUS])])
def test_a_writer_on_the_check_model_keeps_the_second_try(monkeypatch, writer, asked):
    monkeypatch.setenv("BOOKFORGE_MODEL_WRITER", writer)
    get_settings.cache_clear()
    assert ask("craft", ["{", GOOD]) == (asked, "gut")
    assert ask("timeline_check", ["{", GOOD]) == (asked, "gut")


def test_the_second_try_respects_the_budget(client, project):
    """An invalid answer that used up the budget is not followed by a dearer call."""
    slug = project["slug"]
    tracker.set_budget(slug, 1)
    calls = []

    def answer(**kwargs):
        calls.append(kwargs["model"])
        llm.report_usage(kwargs["model"], {"output_tokens": 1_000_000})
        return "{"

    llm.set_llm(answer)
    with tracker.usage_context(project=slug), pytest.raises(AppError) as caught:
        complete_model(Answer, profile="chapter_summary", system="s", prompt="p")
    assert caught.value.detail["code"] == "costs.budget_exceeded"
    assert calls == [SONNET]
