"""The autopilot's Claude review: answers are validated into `AutopilotFinding`."""

from app.autopilot import review
from tests.helpers.llm import FakeLLM

FINDING = {"source": "craft", "category": "x", "severity": "low", "quote": "", "comment": "c"}


def test_review_drops_bad_findings_before_cutting_to_the_limit(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    bad = {**FINDING, "severity": "fatal"}
    findings = [bad] + [{**FINDING, "comment": str(i)} for i in range(review.MAX_FINDINGS)]
    fake = FakeLLM({"findings": {"findings": findings}}, strict=True).install()
    result = review.full_review(slug, 1, "Text.", "claude-opus-5-5")
    assert [f.comment for f in result] == [str(i) for i in range(review.MAX_FINDINGS)]
    assert fake.calls[0]["model"] == "claude-opus-5-5"  # the user's model, not the profile's
