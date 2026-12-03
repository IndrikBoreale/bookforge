"""M22 automatic retraining: trigger thresholds, settings and the scheduler's gating."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from app.autopilot import state as autopilot
from app.finetune import dataset, neutral_cache
from app.retrain import export, runner, scheduler, trigger, versions
from app.retrain.models import RetrainRecommendation, RetrainSettings, RetrainStatus
from app.retrain.settings import save_settings

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)


def texts(n: int, words: int, prefix: str) -> list[str]:
    """n passages of `words` words each that are not held out (held-out ones never count)."""
    found, i = [], 0
    while len(found) < n:
        text = " ".join([f"{prefix}{i}"] * words)
        if not export.is_held_out(text):
            found.append(text)
        i += 1
    return found


@pytest.fixture
def data(monkeypatch):
    state = {"passages": [], "cached": {}, "corrections": [], "words": 30_000}
    monkeypatch.setattr(dataset, "own_passages", lambda lang, genre: state["passages"])
    monkeypatch.setattr(
        neutral_cache,
        "lookup",
        lambda lang, genre, ps: {p: state["cached"][p] for p in ps if p in state["cached"]},
    )
    monkeypatch.setattr(dataset, "correction_pairs", lambda lang, genre: state["corrections"])
    monkeypatch.setattr(
        dataset,
        "own_sources",
        lambda lang, genre: [
            dataset.SourceInfo(item_id=1, title="x", words=state["words"], from_chapters=False)
        ],
    )
    return state


def add(state: dict, passages: list[str], cached: bool = True) -> None:
    state["passages"] += passages
    if cached:
        state["cached"].update({p: f"neutral {p[:20]}" for p in passages})


def adapter(state: dict, days_ago: int) -> None:
    """Active version trained on every current pair."""
    hashes = [export.pair_hash((n, p)) for p, n in state["cached"].items()]
    hashes += [export.pair_hash(p) for p in state["corrections"]]
    folder = versions.model_dir("de", "fantasy") / "versions" / "20261101-010000"
    folder.mkdir(parents=True)
    trained = (NOW - timedelta(days=days_ago)).isoformat()
    (folder / "bookforge.json").write_text(json.dumps({"trained_at": trained}))
    (folder / "manifest.json").write_text(json.dumps({"pair_hashes": hashes}))
    versions.activate("de", "fantasy", "20261101-010000")


def rec(**kwargs) -> RetrainRecommendation:
    return trigger.recommendation("de", "fantasy", now=NOW, **kwargs)


def test_first_training_needs_readiness(data):
    data["words"] = 5_000
    assert rec().reason == "not_ready" and not rec().recommended
    data["words"] = 25_000
    result = rec()
    assert result.recommended and result.reason == "first_training" and not result.has_adapter


def test_new_words_threshold_and_share(data):
    add(data, texts(10, 100, "alt"))
    adapter(data, days_ago=10)
    add(data, texts(5, 1_000, "neu"))
    result = rec()
    assert result.new_words == 5_000 and result.words_threshold == 10_000
    assert result.reason == "not_enough_new_data"
    add(data, texts(5, 1_000, "mehr"))
    assert rec().reason == "new_data" and rec().recommended


def test_threshold_grows_with_trained_words(data):
    add(data, texts(60, 1_000, "alt"))
    adapter(data, days_ago=10)
    add(data, texts(10, 1_000, "neu"))
    assert rec().words_threshold == 12_000 and not rec().recommended
    save_settings(RetrainSettings(min_new_share=0.1))
    assert rec().words_threshold == 10_000 and rec().recommended


def test_correction_pairs_threshold(data):
    data["corrections"] = [(f"ki {i}", t) for i, t in enumerate(texts(10, 5, "alt"))]
    adapter(data, days_ago=10)
    data["corrections"] += [(f"ki neu {i}", t) for i, t in enumerate(texts(150, 5, "neu"))]
    result = rec()
    assert result.new_corrections == 150 and result.new_words < 10_000 and result.recommended


def test_seven_day_rule(data):
    adapter(data, days_ago=2)
    add(data, texts(12, 1_000, "neu"))
    result = rec()
    assert result.reason == "too_recent" and not result.recommended
    assert result.next_possible_at == (NOW + timedelta(days=5)).isoformat()


def test_uncached_passages_count_and_cost(data):
    adapter(data, days_ago=30)
    add(data, texts(10, 1_000, "neu"), cached=False)
    result = rec()
    assert result.recommended and result.new_passages == 10 and result.new_words == 10_000
    assert result.neutral_cost_usd == pytest.approx(0.18) and not result.over_cost_cap
    save_settings(RetrainSettings(cost_cap_usd=0.1))
    assert rec().over_cost_cap


def test_settings_round_trip_and_routes(client, data):
    assert client.get("/api/style-model/retrain-settings").json()["window_start"] == "01:00"
    body = {
        **RetrainSettings().model_dump(),
        "modes": {"de-fantasy": "automatic"},
        "idle_minutes": 45,
    }
    assert client.put("/api/style-model/retrain-settings", json=body).status_code == 200
    saved = client.get("/api/style-model/retrain-settings").json()
    assert saved["modes"] == {"de-fantasy": "automatic"} and saved["idle_minutes"] == 45
    bad = client.put("/api/style-model/retrain-settings", json={**body, "window_end": "25:00"})
    assert bad.status_code == 422
    result = client.get("/api/style-model/de/fantasy/retrain/recommendation").json()
    assert result["mode"] == "automatic" and result["reason"] == "first_training"


# --- Scheduler -------------------------------------------------------------------------


class FakeSystem:
    def __init__(self):
        self.moment = datetime(2026, 12, 3, 2, 0)
        self.idle = 3600.0
        self.awake: list[bool] = []

    def now(self):
        return self.moment

    def idle_seconds(self):
        return self.idle

    def keep_awake(self, on):
        self.awake.append(on)


@pytest.fixture
def sched(monkeypatch):
    fake = FakeSystem()
    scheduler.set_system(fake)
    calls = {"start": 0, "neutralize": 0, "job": None, "run": None}
    recommendation = RetrainRecommendation(
        language="de", genre="fantasy", mode="automatic", recommended=True, reason="new_data",
        has_adapter=True, readiness="good", new_words=20_000, words_threshold=10_000,
        new_corrections=0, corrections_threshold=150,
    )  # fmt: skip
    fake.rec = recommendation
    monkeypatch.setattr(trigger, "recommendation", lambda *a, **k: fake.rec)
    monkeypatch.setattr(runner, "status", lambda: RetrainStatus(unavailable=None, run=calls["run"]))

    def start(lang, genre):
        calls["start"] += 1

    def neutralize(lang, genre):
        calls["neutralize"] += 1
        calls["job"] = {"status": "in_progress"}

    monkeypatch.setattr(runner, "start", start)
    monkeypatch.setattr(dataset, "start_neutralize", neutralize)
    monkeypatch.setattr(dataset, "poll_neutralize", lambda lang, genre: calls["job"])
    monkeypatch.setattr(scheduler, "app_idle_seconds", lambda: 3600.0)
    save_settings(RetrainSettings(modes={"de-fantasy": "automatic"}))
    fake.calls = calls
    yield fake
    scheduler.set_system(scheduler.System())


def test_scheduler_starts_inside_window_when_idle(sched):
    assert scheduler.tick() == "started"
    assert sched.calls["start"] == 1 and sched.awake[-1] is True


def test_scheduler_needs_automatic_mode(sched):
    save_settings(RetrainSettings(modes={"de-fantasy": "propose"}))
    assert scheduler.tick() is None and sched.calls["start"] == 0


@pytest.mark.parametrize("hour", [0, 6, 14])
def test_scheduler_outside_window(sched, hour):
    sched.moment = sched.moment.replace(hour=hour)
    assert scheduler.tick() is None


def test_window_across_midnight():
    settings = RetrainSettings(window_start="22:00", window_end="03:00")
    assert scheduler.in_window(datetime(2026, 1, 1, 23, 30), settings)
    assert scheduler.in_window(datetime(2026, 1, 1, 2, 59), settings)
    assert not scheduler.in_window(datetime(2026, 1, 1, 3, 0), settings)


def test_scheduler_needs_idle_pc_and_app(sched, monkeypatch):
    sched.idle = 600
    assert scheduler.tick() is None
    sched.idle = None
    assert scheduler.tick() is None
    sched.idle = 3600
    monkeypatch.setattr(scheduler, "app_idle_seconds", lambda: 60.0)
    assert scheduler.tick() is None and sched.calls["start"] == 0


def test_scheduler_waits_for_autopilot(sched, monkeypatch):
    monkeypatch.setattr(autopilot, "any_running", lambda: True)
    assert scheduler.tick() is None


def test_scheduler_keeps_awake_while_a_run_is_active(sched):
    sched.calls["run"] = runner.StyleModelRun(
        id="r", language="de", genre="fantasy", mode="full", status="running", started_at="x"
    )
    assert scheduler.tick() is None and sched.awake == [True]


def test_cost_cap_keeps_a_proposal(sched):
    sched.rec = sched.rec.model_copy(update={"over_cost_cap": True, "new_passages": 50})
    assert scheduler.tick() is None and sched.calls["neutralize"] == 0


def test_neutralizes_first_then_starts(sched):
    sched.rec = sched.rec.model_copy(update={"new_passages": 5})
    assert scheduler.tick() == "neutralizing" and sched.calls["neutralize"] == 1
    assert scheduler.tick() == "neutralizing" and sched.calls["neutralize"] == 1
    sched.calls["job"] = {"status": "ended"}
    # Failed passages stay uncached; only one batch per day
    assert scheduler.tick() == "started" and sched.calls["neutralize"] == 1


def test_one_retry_per_day(sched):
    assert scheduler.tick() == "started"
    assert scheduler.tick() == "started"  # the first run failed: one retry
    assert scheduler.tick() is None and sched.calls["start"] == 2
    sched.moment = sched.moment + timedelta(days=1)
    assert scheduler.tick() == "started"


def test_activity_middleware_ignores_polling(client, monkeypatch):
    touched = []
    monkeypatch.setattr(scheduler, "touch", lambda: touched.append(1))
    client.get("/api/style-model/retrain-settings")
    assert touched == []
    client.put("/api/style-model/retrain-settings", json=RetrainSettings().model_dump())
    assert touched == [1]
