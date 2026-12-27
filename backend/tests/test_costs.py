import json

import pytest

from app.costs import pricing, tracker
from app.llm import client as llm
from tests.helpers.chapters import sse
from tests.workflow import accept, ready_to_write

CHAPTER = "Mara stieg zum Leuchtturm hinauf.\n\nSie zündete die Lampe an."
USAGE = {
    "input_tokens": 1000,
    "output_tokens": 2000,
    "cache_read_input_tokens": 10_000,
    "cache_creation_input_tokens": 4000,
}


class FakeClaude:
    """Reports usage like the real client does after each call."""

    def __call__(self, **kwargs):
        llm.report_usage(kwargs["model"], {"input_tokens": 500, "output_tokens": 100})
        if kwargs.get("schema"):
            return json.dumps({"entities": []})
        return "Zusammenfassung."

    def stream(self, **kwargs):
        yield from (CHAPTER[:20], CHAPTER[20:])
        llm.report_usage(kwargs["model"], USAGE)


@pytest.fixture
def claude():
    fake = FakeClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


@pytest.fixture
def chapter(client, project):
    slug = project["slug"]
    assert client.post(f"/api/projects/{slug}/chapters", json={"title": "Licht"}).status_code == 201
    ready_to_write(client, slug, 1)
    return slug


def events(response):
    return sse(response)


def draft(client, slug, feedback="", headers=None):
    response = client.post(
        f"/api/projects/{slug}/chapters/1/draft", json={"feedback": feedback}, headers=headers
    )
    return events(response)


def test_cost_calculation():
    # Opus 5.5: $4 in, $20 out, $0.20 cache read, $5 cache write per million tokens
    cost = pricing.cost_usd(
        "claude-opus-5-5",
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        cache_read_tokens=1_000_000,
        cache_write_tokens=1_000_000,
    )
    assert cost == pytest.approx(4 + 20 + 0.2 + 5)
    assert pricing.cost_usd("claude-opus-5-5", output_tokens=1_000_000, batch=True) == 10
    # Dated IDs use the base model, nothing else does
    assert pricing.price_for("claude-sonnet-5-5-20270101") == (
        pricing.DEFAULT_MODELS["claude-sonnet-5-5"],
        True,
    )


@pytest.mark.parametrize(
    ("model", "priced_like"),
    [
        ("claude-opus-5-7", "claude-opus-5"),
        ("claude-opus-5-7-20270301", "claude-opus-5"),
        ("claude-fable-5-3", "claude-fable-5"),
        ("claude-sonnet-6", "claude-sonnet-4-6"),
        ("claude-haiku-6", "claude-haiku-4-5"),
        ("claude-mythos-6", "claude-fable-5"),  # no known one of the family
        ("some-future-model", "claude-fable-5"),
    ],
)
def test_an_unknown_model_is_priced_on_the_safe_side(model, priced_like):
    assert pricing.price_for(model) == (pricing.DEFAULT_MODELS[priced_like], False)


def test_an_unknown_model_is_logged_once_when_a_call_is_recorded(caplog, monkeypatch):
    monkeypatch.setattr(pricing, "_warned", set())
    pricing.cost_usd("claude-opus-5-7", output_tokens=1)  # an estimate says nothing
    assert caplog.text == ""
    for model in ("claude-opus-5-7", "claude-opus-5-7", "claude-opus-5-5"):
        tracker.record(model, {"output_tokens": 1})
    assert [record.getMessage().split(":")[0] for record in caplog.records] == [
        "No price for claude-opus-5-7"
    ]


@pytest.mark.parametrize(
    ("model", "prices"),
    [("claude-opus-5-6", (4, 20, 0.2, 5, 8)), ("claude-sonnet-5-6", (2, 10, 0.1, 2.5, 4))],
)
def test_prices_of_the_5_6_models(model, prices):
    price, known = pricing.price_for(model)
    assert known
    assert prices == (
        price.input,
        price.output,
        price.cache_read,
        price.cache_write,
        price.cache_write_1h,
    )


def test_overall_costs_since(client):
    tracker.record("claude-opus-5-5", {"output_tokens": 1_000_000})
    with tracker.connect() as conn:  # an older call from last year
        conn.execute("UPDATE llm_usage SET created_at = '2025-01-01T00:00:00+00:00'")
    tracker.record("claude-opus-5-5", {"output_tokens": 500_000})
    assert client.get("/api/costs").json()["total"]["calls"] == 2
    # The frontend sends JavaScript's toISOString() form with "Z"
    month = client.get("/api/costs", params={"since": "2026-01-01T00:00:00.000Z"}).json()
    assert month["total"]["calls"] == 1
    assert month["total"]["cost_usd"] == pytest.approx(10)
    # A non-UTC offset is converted, not compared as text
    late = client.get("/api/costs", params={"since": "2025-01-01T00:30:00+01:00"}).json()
    assert late["total"]["calls"] == 2


def test_pricing_overrides(client):
    data = client.get("/api/costs/pricing").json()
    assert data["batch_discount"] == 0.5
    data["models"]["claude-opus-5-5"]["output"] = 30
    data["models"]["my-model"] = {"input": 1, "output": 2, "cache_read": 0.1, "cache_write": 1.25}
    saved = client.put("/api/costs/pricing", json=data).json()
    assert saved["models"]["claude-opus-5-5"]["output"] == 30
    assert pricing.cost_usd("my-model", output_tokens=1_000_000) == 2
    stored = json.loads((pricing._path()).read_text("utf-8"))
    assert set(stored["models"]) == {"claude-opus-5-5", "my-model"}

    reset = client.delete("/api/costs/pricing").json()
    assert reset["models"]["claude-opus-5-5"]["output"] == 20
    assert "my-model" not in reset["models"]


def test_context_from_path():
    ctx = tracker.context_for_path("/api/projects/nebel/chapters/3/draft")
    assert (ctx.project, ctx.chapter, ctx.action) == ("nebel", 3, "draft")
    ctx = tracker.context_for_path("/api/projects/nebel-en/translation/chapters/2/retranslate")
    assert (ctx.project, ctx.chapter, ctx.action) == ("nebel-en", 2, "retranslation")
    assert tracker.context_for_path("/api/projects/nebel/book/review").action == "review"
    assert tracker.context_for_path("/api/projects/nebel/translation/job").action == "translation"
    assert tracker.context_for_path("/api/projects/nebel/translation/start").action == "translation"
    # Generic last segments are not guessed as translation
    assert tracker.context_for_path("/api/projects/nebel/autofix/job").action == "autofix_propose"
    assert tracker.context_for_path("/api/projects/nebel/beta-readers/run").action == "beta_readers"
    ctx = tracker.context_for_path("/api/projects/nebel/marketing/blurb")
    assert (ctx.chapter, ctx.action) == (None, "blurb")
    ctx = tracker.context_for_path("/api/style-model/de/fantasy/job")
    assert (ctx.project, ctx.action) == (None, "style_model")


def test_draft_and_rewrite_are_tracked(client, chapter, claude):
    assert draft(client, chapter)[-1]["type"] == "done"
    assert draft(client, chapter, "Mehr Nebel")[-1]["type"] == "done"
    accept(client, chapter, 1)

    usage = client.get(f"/api/projects/{chapter}/costs").json()
    actions = {r["key"]: r for r in usage["by_action"]}
    # Draft and rewrite each include the entity extraction that follows them
    assert set(actions) == {"draft", "rewrite", "approval"}
    assert actions["draft"]["calls"] == 2
    assert actions["rewrite"]["output_tokens"] == 2100
    assert actions["approval"]["calls"] >= 1  # summary, plus learning in the background
    one_stream = pricing.cost_usd(
        "claude-opus-5-5",
        input_tokens=1000,
        output_tokens=2000,
        cache_read_tokens=10_000,
        cache_write_tokens=4000,
    )
    assert actions["draft"]["cost_usd"] == pytest.approx(
        # the entity extraction runs on the review model
        one_stream + pricing.cost_usd("claude-sonnet-5-5", input_tokens=500, output_tokens=100)
    )
    assert usage["total"]["calls"] == 4 + actions["approval"]["calls"]
    assert [c["chapter"] for c in usage["chapters"]] == [1]
    assert usage["chapters"][0]["cost_usd"] == pytest.approx(usage["total"]["cost_usd"])
    assert usage["by_model"][0]["key"] == "claude-opus-5-5"
    assert usage["budget"]["state"] == "none"

    overall = client.get("/api/costs").json()
    assert overall["total"]["calls"] == usage["total"]["calls"]
    assert overall["by_project"][0]["key"] == chapter


def test_budget_blocks_until_confirmed(client, chapter, claude):
    draft(client, chapter)
    spent = client.get(f"/api/projects/{chapter}/costs").json()["total"]["cost_usd"]

    budget = client.put(
        f"/api/projects/{chapter}/costs/budget", json={"limit_usd": spent * 1.1}
    ).json()
    assert budget["state"] == "warning"
    budget = client.put(f"/api/projects/{chapter}/costs/budget", json={"limit_usd": spent}).json()
    assert budget["state"] == "exceeded"

    blocked = draft(client, chapter, "Mehr Nebel")
    assert blocked == [
        {
            "type": "error",
            "code": "costs.budget_exceeded",
            "params": {"spent": round(spent, 2), "limit": round(spent, 2)},
        }
    ]
    # Scene plans are only possible while a plan is open: use a second, planned chapter
    client.post(f"/api/projects/{chapter}/chapters", json={"title": "Nebel"})
    beats = client.post(f"/api/projects/{chapter}/chapters/2/beats")
    assert beats.status_code == 409
    assert beats.json()["detail"]["code"] == "costs.budget_exceeded"

    confirmed = draft(client, chapter, "Mehr Nebel", headers={tracker.CONFIRM_HEADER: "1"})
    assert confirmed[-1]["type"] == "done"

    cleared = client.put(f"/api/projects/{chapter}/costs/budget", json={"limit_usd": None})
    assert cleared.json()["state"] == "none"


def test_batch_usage_is_recorded_per_chapter():
    def poll(batch_id):
        return {
            "status": "ended",
            "results": {
                "ch-2": {"ok": True, "text": "x", "model": "claude-opus-5-5", "usage": USAGE},
                "book": {"ok": True, "text": "y", "model": "claude-opus-5-5", "usage": USAGE},
                "ch-3": {"ok": False, "error": "batch.errored"},
            },
        }

    llm.set_batch(lambda requests: "b", poll)
    with tracker.usage_context(tracker.UsageContext(project="p", action="translation")):
        llm.batch_poll("b")
    usage = tracker.project_usage("p")
    assert usage.total.calls == 2
    assert [c.chapter for c in usage.chapters] == [2]
    full = pricing.cost_usd("claude-opus-5-5", **tracker.usage_dict(USAGE))
    assert usage.chapters[0].cost_usd == pytest.approx(full / 2)


def test_estimates(client, chapter, claude):
    draft(client, chapter)
    rewrite = client.get(
        f"/api/projects/{chapter}/costs/estimate", params={"action": "rewrite", "chapter": 1}
    ).json()
    assert rewrite["model"] == "claude-opus-5-5"
    assert rewrite["batch"] is False
    assert rewrite["input_tokens"] > 0
    assert rewrite["output_tokens"] > 3000 * 1.5  # chapter length target
    assert rewrite["cost_usd"] > 0
    assert rewrite["exceeds_budget"] is False

    review = client.get(f"/api/projects/{chapter}/costs/estimate?action=review").json()
    assert review["calls"] == 1 and review["cost_usd"] > 0

    missing = client.get(f"/api/projects/{chapter}/costs/estimate?action=rewrite")
    assert missing.json()["detail"]["code"] == "costs.chapter_required"
    not_translation = client.get(f"/api/projects/{chapter}/costs/estimate?action=translation")
    assert not_translation.json()["detail"]["code"] == "translation.not_translation"

    client.put(f"/api/projects/{chapter}/costs/budget", json={"limit_usd": 0.01})
    tight = client.get(f"/api/projects/{chapter}/costs/estimate?action=review").json()
    assert tight["exceeds_budget"] is True


def test_a_budget_of_zero_blocks_instead_of_removing_the_budget(client, project):
    """Issue #259: 0 is a limit (every call needs confirming); only null removes the budget."""
    project = project["slug"]
    zero = client.put(f"/api/projects/{project}/costs/budget", json={"limit_usd": 0}).json()
    assert zero["limit_usd"] == 0 and zero["state"] == "exceeded"
    none = client.put(f"/api/projects/{project}/costs/budget", json={"limit_usd": None}).json()
    assert none["limit_usd"] is None and none["state"] == "none"
