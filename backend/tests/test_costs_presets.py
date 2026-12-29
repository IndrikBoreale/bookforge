"""The three presets of model and effort (M32), app/costs/presets.py."""

import json

import pytest

from app.config import get_settings
from app.db import connect
from app.llm import overrides, profiles

URL = "/api/costs/ai-preset"
PROFILES_URL = "/api/costs/ai-profiles"
ECONOMICAL = ("autopilot_draft", "draft", "passage_variant")


def choose(client, preset, **consent):
    response = client.put(URL, json={"preset": preset, **consent})
    assert response.status_code == 200, response.text
    return response.json()


def stored():
    return profiles.overrides().profiles


def test_balanced_is_the_default_and_has_no_overrides(client):
    assert client.get(PROFILES_URL).json()["preset"] == "balanced"
    choose(client, "best")

    assert choose(client, "balanced")["preset"] == "balanced"
    assert stored() == {}


def test_economical_lowers_only_the_effort_of_the_writing(client):
    found = choose(client, "economical")

    assert found["preset"] == "economical"
    assert {n: o.model_dump(exclude_none=True) for n, o in stored().items()} == {
        name: {"effort": "medium"} for name in ECONOMICAL
    }
    assert all(r["problem"] is None for r in found["profiles"])


def test_a_preset_replaces_every_stored_override(client):
    patch = {"profiles": {"clarify": {"effort": "low"}, "draft": {"model": "claude-opus-6"}}}
    assert client.patch(PROFILES_URL, json=patch).json()["preset"] is None  # Own settings

    assert choose(client, "economical", replace_own=True)["preset"] == "economical"
    assert set(stored()) == set(ECONOMICAL)


def test_one_change_on_top_of_a_preset_is_an_own_setting(client):
    choose(client, "best")
    patch = {"profiles": {"clarify": {"effort": "low"}}}

    assert client.patch(PROFILES_URL, json=patch).json()["preset"] is None
    assert client.delete(f"{PROFILES_URL}/clarify").json()["preset"] == "best"


def test_an_unknown_preset_is_refused(client):
    choose(client, "best")
    response = client.put(URL, json={"preset": "cheapest"})

    assert response.status_code == 422
    assert "craft" in stored()


@pytest.mark.parametrize("preset", ["balanced", "best", "economical"])
def test_presets_name_only_existing_profiles(client, preset):
    choose(client, preset)

    assert set(stored()) <= set(profiles.all_profiles())


def test_what_is_left_of_the_removed_profile_breaks_nothing(client):
    path = get_settings().bookforge_data / "ai-profiles.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"profiles": {"rewrite_passage": {"effort": "low"}}}), "utf-8")
    with connect() as conn:
        conn.execute(
            "INSERT INTO llm_usage (created_at, model, action, profile, input_tokens,"
            " output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, batch)"
            " VALUES ('2026-12-28T00:00:00', 'claude-opus-5-5', 'rewrite', 'rewrite_passage',"
            " 10, 10, 0, 0, 0.1, 0)"
        )

    found = client.get(PROFILES_URL)
    assert found.status_code == 200 and found.json()["preset"] == "balanced"
    insight = client.get("/api/costs/insight").json()
    assert "rewrite_passage" in [r["key"] for r in insight["by_profile"]]
    patch = {"profiles": {"clarify": {"effort": "low"}}}
    assert client.patch(PROFILES_URL, json=patch).status_code == 200
    assert set(stored()) == {"clarify"}


def write(content: str) -> str:
    path = get_settings().bookforge_data / "ai-profiles.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, "utf-8")
    return content


def assert_kept(client, content: str):
    """Own settings: replaced only with consent."""
    assert client.get(PROFILES_URL).json()["preset"] is None
    response = client.put(URL, json={"preset": "balanced"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "costs.ai_own_settings"
    assert (get_settings().bookforge_data / "ai-profiles.json").read_text("utf-8") == content
    assert choose(client, "balanced", replace_own=True)["preset"] == "balanced"


def test_a_preset_does_not_replace_own_settings_without_consent(client):
    """As from a page that was loaded before the settings were changed elsewhere."""
    assert client.get(PROFILES_URL).json()["preset"] == "balanced"
    client.patch(PROFILES_URL, json={"profiles": {"clarify": {"effort": "low"}}})
    path = get_settings().bookforge_data / "ai-profiles.json"

    assert_kept(client, path.read_text("utf-8"))


IGNORED = pytest.mark.parametrize(
    "content",
    [
        "{broken",
        "[]",
        '{"profiles": {"clarfy": {"effort": "low"}}}',
        '{"profiles": {"clarify": {"effort": "lowest"}}}',
        '{"profiles": {"clarify": "low"}}',
        '{"profile": {}, "profiles": {}}',
    ],
)


@IGNORED
def test_a_file_that_is_not_read_fully_counts_as_own_settings(client, content):
    assert_kept(client, write(content))


SAVE = {"profiles": {"draft": {"effort": "medium"}}}
CHANGES = {
    "save": lambda client, **own: client.patch(PROFILES_URL, json={**SAVE, **own}),
    "reset": lambda client, **own: client.delete(f"{PROFILES_URL}/clarify", params=own),
    "reset all": lambda client, **own: client.delete(PROFILES_URL, params=own),
}


@IGNORED
@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES)
def test_a_change_does_not_drop_what_is_ignored_without_consent(client, content, change):
    path = get_settings().bookforge_data / "ai-profiles.json"
    write(content)
    assert client.get(PROFILES_URL).json()["ignored"] is True

    refused = change(client)
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "costs.ai_own_settings"
    assert path.read_text("utf-8") == content

    agreed = change(client, replace_own=True)
    assert agreed.status_code == 200 and agreed.json()["ignored"] is False


def test_own_settings_that_all_apply_are_changed_without_a_question(client):
    write('{"profiles": {"clarify": {"effort": "low"}, "rewrite_passage": {"effort": "low"}}}')
    assert client.get(PROFILES_URL).json()["ignored"] is False
    for change in CHANGES.values():
        assert change(client).status_code == 200


def test_a_refused_value_is_named_before_anyone_is_asked(client):
    write("{broken")
    patch = {"profiles": {"draft": {"model": "no model"}}}
    response = client.patch(PROFILES_URL, json=patch)
    assert response.json()["detail"]["code"] == "costs.ai_model_invalid"


@pytest.mark.parametrize("name", ["save", "reset"])
def test_a_file_locked_for_a_moment_loses_nothing(client, monkeypatch, name):
    """The settings and whether some are ignored come from the same read."""
    content = write('{"profiles": {"clarify": {"effort": "low"}, "craft": {"effort": "low"}}}')
    read, tries = overrides._read, []

    def locked_once(path):
        tries.append(path)
        return (None, "locked") if len(tries) == 1 else read(path)

    monkeypatch.setattr(overrides, "_read", locked_once)
    assert CHANGES[name](client).status_code == 409
    assert (get_settings().bookforge_data / "ai-profiles.json").read_text("utf-8") == content
