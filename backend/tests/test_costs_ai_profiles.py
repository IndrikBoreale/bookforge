import json
from pathlib import Path

import pytest

from app.config import get_settings
from app.llm import profiles

URL = "/api/costs/ai-profiles"
I18N = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"


def rows(response):
    assert response.status_code == 200, response.text
    return {r["profile"]: r for r in response.json()["profiles"]}


def patch(client, **changed):
    return client.patch(URL, json={"profiles": changed})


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
        "series_recap",
        "translation_glossary",
        "outline_generate",
        "entity_extraction",
        "import_consolidate",
    }
    assert "claude-haiku-4-5" not in client.get(URL).json()["models"]
    assert all(r["problem"] is None for r in found.values())
    assert found["beta_reaction"]["model"] is None  # Picked per run


def test_change_and_reset(client):
    found = rows(patch(client, draft={"model": "claude-opus-6"}, craft={"effort": "low"}))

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
        ("nothing", {"effort": "low"}, "ai_unknown_profile"),
        ("draft", {"model": "claude opus"}, "ai_model_invalid"),
        ("draft", {"model": "claude-haiku-4-5"}, "ai_model_without_effort"),
        ("draft", {"model": "claude-sonnet-4-5"}, "ai_model_without_effort"),
        ("draft", {"model": "claude-opus-4-1-20250805"}, "ai_model_without_effort"),
        ("draft", {"model": "claude-sonnet-4-6", "effort": "xhigh"}, "ai_effort_unsupported"),
        ("draft", {"model": "claude-opus-4-5", "effort": "max"}, "ai_effort_unsupported"),
        ("draft", {"model": "claude-mythos-preview", "effort": "xhigh"}, "ai_effort_unsupported"),
        ("beta_reaction", {"model": "claude-opus-5-6"}, "ai_model_per_run"),
        # Thinking counts towards the answer's ceiling
        ("clarify", {"effort": "xhigh"}, "ai_effort_over_limit"),
        ("chapter_summary", {"effort": "medium"}, "ai_effort_over_limit"),
        ("beta_recap", {"effort": "medium"}, "ai_effort_over_limit"),
        ("outline_tracking", {"effort": "high"}, "ai_effort_over_limit"),
    ],
)
def test_what_would_fail_or_be_cut_is_refused(client, profile, override, code):
    response = patch(client, **{profile: override})

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == f"costs.{code}"
    assert response.json()["detail"]["params"]["profile"] == profile
    assert profiles.overrides().profiles == {}


@pytest.mark.parametrize(
    ("profile", "override"),
    [
        ("draft", {"model": "claude-opus-4-5", "effort": "high"}),
        ("draft", {"effort": "max"}),  # 64,000 tokens carry it
        ("entity_extraction", {"effort": "medium"}),
        ("clarify", {"effort": "low"}),
        ("clarify", {"effort": "high"}),  # 16,000 tokens carry it
        ("outline_derive", {"effort": "xhigh"}),
    ],
)
def test_what_works_is_accepted(client, profile, override):
    assert patch(client, **{profile: override}).status_code == 200


def test_two_pages_do_not_undo_each_other(client):
    # A role written by hand stays, too
    profiles.save_overrides(profiles.ProfileOverrides(profiles={"craft": {"role": "review"}}))

    patch(client, draft={"model": "claude-opus-5-6"})
    patch(client, draft={"effort": "low"})
    found = rows(patch(client, craft={"effort": "low"}))

    assert (found["draft"]["model"], found["draft"]["effort"]) == ("claude-opus-5-6", "low")
    assert found["craft"]["override"] == {"role": "review", "model": None, "effort": "low"}

    found = rows(patch(client, draft={"model": None}))
    assert (found["draft"]["model"], found["draft"]["effort"]) == ("claude-opus-5-5", "low")
    patch(client, draft={"effort": None})
    assert set(profiles.overrides().profiles) == {"craft"}


def test_model_in_force_and_settings_that_no_longer_go_together(client, monkeypatch):
    profiles.save_overrides(
        profiles.ProfileOverrides(
            profiles={"craft": {"role": "review"}, "outline_tracking": {"effort": "medium"}}
        )
    )
    assert rows(client.get(URL))["craft"]["model"] == "claude-sonnet-5-5"

    # As after a change in .env
    monkeypatch.setattr(get_settings(), "bookforge_model_review", "claude-haiku-4-5")
    found = rows(client.get(URL))

    assert found["outline_tracking"]["problem"]["code"] == "costs.ai_model_without_effort"
    assert found["draft"]["problem"] is None


def test_an_unsupported_model_in_the_file_does_not_block_other_changes(client):
    profiles.save_overrides(
        profiles.ProfileOverrides(profiles={"craft": {"model": "claude-haiku-4-5"}})
    )

    found = rows(patch(client, draft={"effort": "low"}))

    assert found["draft"]["effort"] == "low"


def test_an_unknown_model_id_leads_to_the_known_error(client, project, monkeypatch):
    import anthropic
    import httpx

    from app.llm import request

    assert patch(client, clarify={"model": "claude-opus-9"}).status_code == 200
    with pytest.raises(Exception) as error, request._translate_errors(profiles.model("clarify")):
        response = httpx.Response(404, request=httpx.Request("POST", "http://test"))
        raise anthropic.NotFoundError("unknown model", response=response, body=None)
    assert error.value.detail["code"] == "llm.model_not_found"
