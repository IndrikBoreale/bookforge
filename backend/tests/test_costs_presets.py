"""The three presets of model and effort (M32), app/costs/presets.py."""

import json

import pytest

from app.config import get_settings
from app.db import connect
from app.llm import profiles

URL = "/api/costs/ai-preset"
PROFILES_URL = "/api/costs/ai-profiles"
ECONOMICAL = ("autopilot_draft", "draft", "passage_variant")


def choose(client, preset):
    response = client.put(URL, json={"preset": preset})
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

    assert choose(client, "economical")["preset"] == "economical"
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
