"""Which model the autopilot verifies with: the author's choice, else the call profile's."""

from app.autopilot import settings
from app.autopilot.estimate import _models
from app.autopilot.models import AutopilotSettings
from app.llm import profiles
from app.llm.overrides import ProfileOverride, ProfileOverrides
from app.projects import store as projects


def test_the_verification_model_follows_its_call_profile(client, project):
    """The default is Haiku. It used to be stored as if the author had picked it, so it hid the
    settings of the call profile."""
    slug = project["slug"]

    def verifier() -> str:
        return _models(settings.get(slug))[2]

    folder = projects.project_dir(slug) / "autopilot"
    folder.mkdir()
    (folder / "settings.json").write_text('{"verify_model": "claude-haiku-5-5"}', "utf-8")
    url = f"/api/projects/{slug}/autopilot/settings"
    assert client.get(url).json()["verify_model"] == ""
    assert verifier() == "claude-haiku-5-5"
    chosen = {"autopilot_verify": ProfileOverride(role="review")}
    profiles.save_overrides(ProfileOverrides(profiles=chosen))
    assert verifier() == "claude-sonnet-5-5"
    picked = AutopilotSettings(verify_model="claude-opus-5-6").model_dump()
    assert client.put(url, json=picked).status_code == 200
    assert verifier() == "claude-opus-5-6"
