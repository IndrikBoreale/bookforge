import json
from pathlib import Path

import pytest

from app.llm import profiles

URL = "/api/costs/ai-profiles"
I18N = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"


def rows(response):
    assert response.status_code == 200, response.text
    return {r["profile"]: r for r in response.json()["profiles"]}


def put(client, **changed):
    return client.put(URL, json={"profiles": changed})


@pytest.mark.parametrize("language", ["de", "en"])
def test_every_call_profile_has_a_readable_name(language):
    names = {}
    for path in (I18N / language).glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        names.update(data.get("costs", {}).get("profiles", {}))

    assert sorted(set(profiles.all_profiles()) - set(names)) == []


def test_shipped_values_and_warnings(client):
    found = rows(client.get(URL))

    assert found["draft"]["shipped_model"] == "claude-opus-5-5"
    assert found["draft"]["model"] == "claude-opus-5-5"
    assert found["draft"]["effort"] == found["draft"]["shipped_effort"] == "high"
    assert found["draft"]["known_price"] and not found["draft"]["spreads"]
    assert {n for n, r in found.items() if r["spreads"]} == {
        "approval_analysis",
        "story_recap",
        "chapter_summary",
        "learning",
        "style_guideline",
    }
    assert found["beta_reaction"]["model"] is None  # Picked per run
    assert "rewrite_passage" not in found  # Nothing calls it


def test_change_and_reset(client):
    found = rows(put(client, draft={"model": "claude-opus-6"}, craft={"effort": "low"}))

    assert found["draft"]["model"] == "claude-opus-6"
    assert found["draft"]["known_price"] is False
    assert found["craft"]["effort"] == "low"
    assert profiles.kwargs("draft")["model"] == "claude-opus-6"

    found = rows(client.delete(f"{URL}/draft"))
    assert found["draft"]["model"] == "claude-opus-5-5"
    assert found["craft"]["effort"] == "low"

    assert rows(client.delete(URL))["craft"]["effort"] == "medium"
    assert profiles.overrides().profiles == {}


@pytest.mark.parametrize(
    ("profile", "override", "code"),
    [
        ("nothing", {"effort": "low"}, "costs.ai_unknown_profile"),
        ("draft", {"model": "claude opus"}, "costs.ai_model_invalid"),
        ("draft", {"model": "claude-haiku-4-5"}, "costs.ai_model_without_effort"),
        ("draft", {"model": "claude-sonnet-4-6", "effort": "xhigh"}, "costs.ai_effort_unsupported"),
        ("beta_reaction", {"model": "claude-opus-5-6"}, "costs.ai_model_per_run"),
    ],
)
def test_what_the_api_would_reject_is_refused(client, profile, override, code):
    response = put(client, **{profile: override})

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == code
    assert profiles.overrides().profiles == {}


def test_an_unsupported_effort_in_the_file_does_not_block_other_changes(client):
    profiles.save_overrides(
        profiles.ProfileOverrides(profiles={"craft": {"model": "claude-haiku-4-5"}})
    )

    found = rows(put(client, craft={"model": "claude-haiku-4-5"}, draft={"effort": "low"}))

    assert found["draft"]["effort"] == "low"


def test_an_unknown_model_id_leads_to_the_known_error(client, project, monkeypatch):
    import anthropic
    import httpx

    from app.llm import request

    assert put(client, clarify={"model": "claude-opus-9"}).status_code == 200
    with pytest.raises(Exception) as error, request._translate_errors(profiles.model("clarify")):
        response = httpx.Response(404, request=httpx.Request("POST", "http://test"))
        raise anthropic.NotFoundError("unknown model", response=response, body=None)
    assert error.value.detail["code"] == "llm.model_not_found"
