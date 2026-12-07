"""M19: autopilot with a quality gate per chapter."""

import json

import pytest

from app.autopilot import gates, service
from app.autopilot.models import AutopilotFinding, AutopilotSettings
from app.chapters import store as chapters
from app.checks.models import Issue
from app.costs import tracker
from app.learning import service as learning
from app.llm import client as llm
from tests.helpers.threads import run_inline

DRAFT = (
    "Mara Lindqvist stieg zum Leuchtturm hinauf. Die Stufen waren nass.\n\n"
    "Sie zündete die Lampe an und sah hinaus aufs Meer.\n\n* * *\n\n"
    "Jonas wartete am Hafen und winkte."
)
WEAK = "Sie zündete die Lampe an und sah hinaus aufs Meer."
BETTER = "Das Licht sprang an, und draußen glitt der Strahl über das schwarze Wasser."


def finding(quote=WEAK, severity="high", source="craft"):
    return {
        "source": source,
        "category": "show_tell",
        "severity": severity,
        "quote": quote,
        "comment": "Zu knapp erzählt.",
        "suggestion": "Zeige das Licht.",
    }


class FakeAutopilotClaude:
    """Draft, review, verification and passage rewrites, depending on the call."""

    def __init__(self, reviews=None, resolve=True, on_rewrite=None, on_review=None):
        self.reviews = list(reviews or [[]])
        self.resolve = resolve
        self.on_rewrite = on_rewrite
        self.on_review = on_review
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        schema = kwargs.get("schema")
        if schema:
            props = schema["properties"]
            if "entities" in props:
                return json.dumps({"entities": []})
            if "results" in props:
                n = kwargs["prompt"].count("- id ")
                results = [{"id": i, "resolved": self.resolve} for i in range(n)]
                return json.dumps({"results": results, "new_findings": []})
            if "findings" in props:
                if self.on_review:
                    self.on_review()
                found = self.reviews.pop(0) if len(self.reviews) > 1 else self.reviews[0]
                return json.dumps({"findings": found})
            raise AssertionError(f"Unexpected schema {props}")
        if _is_passage(kwargs):
            if self.on_rewrite:
                self.on_rewrite()
            return BETTER
        return DRAFT

    def kinds(self):
        result = []
        for call in self.calls:
            schema = call.get("schema")
            if schema:
                result.append(next(iter(schema["properties"])))
            else:
                result.append("passage" if _is_passage(call) else "draft")
        return result


def _is_passage(call: dict) -> bool:
    # Draft and passage rewrite both send the chapter context as cached prefix
    return "Kapiteltext vor der Passage" in call["prompt"]


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)
    # Fail fast instead of waiting for refused connections (slow on Windows)
    from app.checks import languagetool
    from app.finetune import client as style_model

    def unavailable(*args, **kwargs):
        raise languagetool.LanguageToolUnavailable()

    monkeypatch.setattr(languagetool, "check", unavailable)
    monkeypatch.setattr(style_model, "health", lambda genre: None)


@pytest.fixture
def chapter(client, book):
    slug = book
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    client.patch(
        f"/api/projects/{slug}/chapters/1",
        json={"beats": "1. Mara zündet die Lampe an.\n2. Jonas winkt."},
    )
    assert client.post(f"/api/projects/{slug}/chapters/1/plan/approve").status_code == 200
    return slug


def use(fake):
    llm.set_llm(fake)
    return fake


def run(client, slug, number=1):
    response = client.post(f"/api/projects/{slug}/chapters/{number}/autopilot")
    assert response.status_code == 200, response.text
    state = client.get(f"/api/projects/{slug}/chapters/{number}/autopilot").json()
    return state["run"]


def save_settings(client, slug, **changes):
    data = AutopilotSettings(**changes).model_dump()
    assert client.put(f"/api/projects/{slug}/autopilot/settings", json=data).status_code == 200


def kinds(slug):
    return [v.kind for v in reversed(chapters.list_versions(slug, 1))]


def test_drafts_and_passes_without_findings(client, chapter):
    fake = use(FakeAutopilotClaude())
    result = run(client, chapter)
    assert result["status"] == "finished"
    assert result["stop_reason"] == "passed"
    assert fake.kinds() == ["draft", "entities", "findings"]
    assert kinds(chapter) == ["generated"]
    assert result["start_version"] == result["end_version"] == 1
    gate_keys = {g["key"]: g for g in result["rounds"][0]["gates"]}
    # No LanguageTool and no style model in tests: both gates are skipped, not failed
    assert gate_keys["language"]["skipped"] and gate_keys["style"]["skipped"]
    # The autopilot never approves; it records the automatic check on its result
    status = client.get(f"/api/projects/{chapter}/chapters/1").json()["status"]
    assert status == "auto_checked"


def test_rewrites_flagged_passage_and_verifies(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")
    fake = use(FakeAutopilotClaude(reviews=[[finding()], []]))
    result = run(client, chapter)
    assert result["stop_reason"] == "passed"
    # Full review, one passage, cheap verification, final full review
    assert fake.kinds() == ["findings", "passage", "results", "findings"]
    rewrite = fake.calls[1]
    assert "Kapiteltext vor der Passage" in rewrite["prompt"]
    assert "Zu knapp erzählt." in rewrite["prompt"]
    assert "# Kapitel 1" in rewrite["prefix"]  # chapter context as cached prefix
    assert fake.calls[2]["model"] == "claude-haiku-5-5"
    assert fake.calls[0]["model"] == "claude-sonnet-5-5"

    content = chapters.current_content(chapter, 1)
    assert BETTER in content and WEAK not in content
    assert content.startswith("Mara Lindqvist stieg") and content.endswith("winkte.")
    assert kinds(chapter) == ["generated", "autopilot"]
    change = result["rounds"][0]["changes"][0]
    assert change["before"] == WEAK and change["after"] == BETTER and change["by"] == "claude"
    assert result["rounds"][0]["gates"][3]["passed"] is False  # craft gate in round 1
    # Autopilot notes are not the author's feedback (M7)
    assert learning._learning_material(chapter, 1)[1] == []


def test_stops_at_max_iterations(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")
    save_settings(client, chapter, max_iterations=1)
    use(FakeAutopilotClaude(reviews=[[finding()]], resolve=False))
    result = run(client, chapter)
    assert result["stop_reason"] == "max_iterations"
    assert len(result["rounds"]) == 2


def test_stops_without_progress_and_keeps_best_text(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")
    use(FakeAutopilotClaude(reviews=[[finding()]], resolve=False))
    result = run(client, chapter)
    assert result["stop_reason"] == "no_progress"
    assert result["best_round"] == 2  # equal penalty: the later round counts


def test_unanchored_findings_are_open_notes(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")
    use(FakeAutopilotClaude(reviews=[[finding(quote="", source="outline")]]))
    result = run(client, chapter)
    assert result["stop_reason"] == "no_progress"
    assert result["rounds"][0]["open_notes"] == ["Zu knapp erzählt."]
    assert kinds(chapter) == ["generated"]


def test_run_budget_limits_rewrites(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")
    save_settings(client, chapter, max_cost_usd=0.0001)
    use(FakeAutopilotClaude(reviews=[[finding()]]))
    result = run(client, chapter)
    assert result["stop_reason"] == "run_budget"
    assert kinds(chapter) == ["generated"]


def test_exhausted_project_budget_blocks_start(client, chapter):
    use(FakeAutopilotClaude())
    tracker.set_budget(chapter, 0.0)
    response = client.post(f"/api/projects/{chapter}/chapters/1/autopilot")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "costs.budget_exceeded"


def test_author_edit_during_run_stops_without_overwriting(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")
    edited = DRAFT.replace("hinauf", "langsam hinauf")
    fake = FakeAutopilotClaude(
        reviews=[[finding()]],
        on_rewrite=lambda: chapters.add_version(chapter, 1, edited, "edited"),
    )
    use(fake)
    result = run(client, chapter)
    assert result["stop_reason"] == "text_changed"
    assert chapters.current_content(chapter, 1) == edited


def test_cancel_stops_at_next_step(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")
    use(FakeAutopilotClaude(reviews=[[finding()]], on_review=lambda: service.cancel(chapter, 1)))
    result = run(client, chapter)
    assert result["status"] == "cancelled"
    assert result["stop_reason"] == "cancelled"


def test_requires_scene_plan_and_original(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    response = client.post(f"/api/projects/{book}/chapters/1/autopilot")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "autopilot.no_beats"


def test_draft_needs_approved_plan(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    client.patch(f"/api/projects/{book}/chapters/1", json={"beats": "1. Mara."})
    response = client.post(f"/api/projects/{book}/chapters/1/autopilot")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "chapter.plan_not_approved"


def test_failure_is_logged_and_releases_the_chapter(client, chapter):
    chapters.add_version(chapter, 1, DRAFT, "generated")

    def broken(**kwargs):
        raise RuntimeError("boom")

    llm.set_llm(broken)
    result = run(client, chapter)
    assert result["status"] == "failed"
    assert result["error"] == {"code": "unknown", "params": {}}
    # The chapter is free again
    use(FakeAutopilotClaude())
    assert run(client, chapter)["stop_reason"] == "passed"


def test_running_log_after_restart_is_interrupted(client, chapter):
    use(FakeAutopilotClaude())
    run(client, chapter)
    path = service._path(chapter, 1)
    data = json.loads(path.read_text("utf-8"))
    data["status"] = "running"
    path.write_text(json.dumps(data), "utf-8")
    state = client.get(f"/api/projects/{chapter}/chapters/1/autopilot").json()["run"]
    assert state["status"] == "interrupted"


def test_estimate_and_settings(client, chapter):
    settings = client.get(f"/api/projects/{chapter}/autopilot/settings").json()
    assert settings["max_iterations"] == 3 and settings["max_passages"] == 4
    estimate = client.get(f"/api/projects/{chapter}/chapters/1/autopilot/estimate").json()
    assert estimate["draft_usd"] > 0  # no text yet
    assert 0 < estimate["typical_usd"] <= estimate["max_usd"] <= settings["max_cost_usd"]
    assert estimate["passage_usd"] > 0 and estimate["review_usd"] > 0
    assert client.get(f"/api/projects/{chapter}/chapters/1/autopilot").json() == {"run": None}


# --- Gates and plan (no model calls) -----------------------------------------------------


def test_plan_merges_targets_per_paragraph_and_keeps_heaviest():
    text = "Erster Absatz eins. Noch ein Satz.\n\nZweiter Absatz.\n\nDritter Absatz hier."
    first = text.index("Noch")
    found = [
        gates.Target(0, 5, 1.0, "a", "language"),
        gates.Target(first, 4, 3.0, "b", "finding"),
        gates.Target(text.index("Zweiter"), 7, 1.0, "c", "language"),
        gates.Target(text.index("Dritter"), 7, 10.0, "d", "finding"),
    ]
    passages = gates.plan(text, found, max_passages=2)
    assert [(p.start, [t.reason for t in p.targets]) for p in passages] == [
        (0, ["a", "b"]),
        (text.index("Dritter"), ["d"]),
    ]
    assert text[passages[0].start : passages[0].end] == "Erster Absatz eins. Noch ein Satz."


def test_typography_fixes_apply_unique_replacements():
    text = 'Er sagte ... nichts.  Dann "ging" er.'
    issues = [
        Issue(
            kind="typography",
            offset=9,
            length=3,
            text="...",
            rule_id="BF:ELLIPSIS",
            replacements=["…"],
        ),
        Issue(
            kind="typography",
            offset=20,
            length=2,
            text="  ",
            rule_id="BF:DOUBLE_SPACE",
            replacements=[" "],
        ),
        Issue(kind="typography", offset=27, length=1, text='"', rule_id="BF:STRAIGHT_QUOTE"),
    ]
    fixed, applied = gates.typography_fixes(text, issues)
    assert fixed == 'Er sagte … nichts. Dann "ging" er.'
    assert [a[1] for a in applied] == ["...", "  "]


def test_gates_and_penalty():
    cfg = AutopilotSettings()
    findings = [
        AutopilotFinding(
            source="craft", category="pacing", severity="medium", quote="", comment="x"
        ),
        AutopilotFinding(
            source="continuity", category="state", severity="high", quote="", comment="y"
        ),
    ]
    ev = gates.Evaluation("Wort " * 100, [], True, [(0, 5, 80.0), (6, 9, 20.0)], findings)
    results = {g.key: g for g in gates.gates(cfg, ev)}
    assert results["craft"].passed  # one medium is allowed
    assert not results["continuity"].passed
    assert not results["style"].passed and results["style"].value == 0.5
    assert gates.penalty(cfg, ev) == 3 + 10 + 2


def test_rounds_record_time_cost_and_rewrite_version(client, chapter):
    """M27: data for the round timeline."""
    chapters.add_version(chapter, 1, DRAFT, "generated")
    use(FakeAutopilotClaude(reviews=[[finding()], []]))
    result = run(client, chapter)
    first, second = result["rounds"]
    assert result["draft_cost_usd"] == 0  # the chapter already had text
    for r in (first, second):
        assert r["started_at"] and r["finished_at"] and r["finished_at"] >= r["started_at"]
    # Round 1 rewrote a passage: its diff goes from its checked version to the new one
    assert first["version"] == 1 and first["rewrite_version"] == 2
    assert second["version"] == 2 and second["rewrite_version"] is None
    # Deltas add up to the running total
    assert second["cost_usd"] >= first["cost_usd"]
    total = first["cost_delta_usd"] + second["cost_delta_usd"]
    assert abs(total - second["cost_usd"]) < 1e-6


def test_drafted_run_records_draft_cost(client, chapter):
    use(FakeAutopilotClaude())
    result = run(client, chapter)
    first = result["rounds"][0]
    assert result["draft_cost_usd"] >= 0
    assert abs(first["cost_usd"] - result["draft_cost_usd"] - first["cost_delta_usd"]) < 1e-6
