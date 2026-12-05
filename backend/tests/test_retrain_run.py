"""M22 retraining runs with a fake WSL: export, lock, GPU wait, heartbeat, swap, cancel."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.autopilot import state as autopilot
from app.finetune import client as style_client
from app.finetune import dataset
from app.projects.models import STYLE_FAMILIES
from app.retrain import export, runner, versions

BASE = "/api/style-model/de/fantasy"
RESULT = {
    "held_out": 40,
    "loss_old": 2.0,
    "loss_new": 1.8,
    "improvement": 0.1,
    "ci_low": 0.15,
    "ci_high": 0.25,
    "auc_old": 0.8,
    "auc_new": 0.81,
}


class FakeWsl:
    """Records launches; `launch` writes the first status.json like retrain.py does."""

    def __init__(self):
        self.vram = 11.0
        self.reason = None
        self.commands: list[str] = []

    def unavailable(self):
        return self.reason

    def wslpath(self, path):
        return Path(path).as_posix()

    def free_vram_gb(self):
        return self.vram

    def launch(self, cwd, command):
        self.commands.append(command)
        write_status(active_dir(), phase="training", progress=10)
        return 4242


def active_dir() -> Path:
    return Path(runner._row(runner._read_lock()["run_id"])["run_dir"])


def write_status(run_dir: Path, heartbeat: datetime | None = None, **values) -> None:
    beat = (heartbeat or datetime.now(UTC)).isoformat()
    (run_dir / "status.json").write_text(json.dumps({**values, "heartbeat": beat}))


def finish(swap: bool) -> str:
    """Simulates the end of retrain.py: a saved version and status `done`."""
    run_dir = active_dir()
    manifest = json.loads((run_dir / "manifest.json").read_text())
    folder = versions.model_dir("de", "fantasy") / "versions" / manifest["version"]
    folder.mkdir(parents=True)
    (folder / "bookforge.json").write_text(json.dumps({"base_model": export.BASE_MODEL}))
    (folder / "manifest.json").write_text(json.dumps(manifest))
    reason = "passed" if swap else "loss_not_better"
    write_status(run_dir, phase="done", result={**RESULT, "swap": swap, "reason": reason})
    return manifest["version"]


def pairs(n: int, prefix: str = "Absatz") -> list[tuple[str, str]]:
    return [(f"neutral {prefix} {i}", f"{prefix} {i} des Autors") for i in range(n)]


@pytest.fixture
def wsl(monkeypatch):
    fake = FakeWsl()
    runner.set_wsl(fake)
    data = {"pairs": pairs(400)}
    monkeypatch.setattr(dataset, "correction_pairs", lambda language, genre: [])
    monkeypatch.setattr(dataset, "neutral_pairs", lambda language, genre: data["pairs"])
    fake.data = data
    yield fake
    runner.reset_wsl()


@pytest.fixture
def servers(monkeypatch):
    calls = []
    monkeypatch.setattr(style_client, "unload", lambda g, r=None: calls.append(("unload", g)))
    monkeypatch.setattr(style_client, "load", lambda g: calls.append(("load", g)) or "ok")
    return calls


def test_start_exports_and_launches(client, wsl, servers):
    data = client.post(f"{BASE}/retrain").json()
    assert data["run"]["status"] == "running" and data["run"]["mode"] == "full"
    # All servers, in parallel
    assert sorted(servers) == sorted(("unload", f) for f in STYLE_FAMILIES)
    run_dir = active_dir()
    manifest = json.loads((run_dir / "manifest.json").read_text())
    train = [json.loads(line) for line in (run_dir / "train.jsonl").read_text().splitlines()]
    held = [json.loads(line) for line in (run_dir / "eval.jsonl").read_text().splitlines()]
    assert len(train) + len(held) == 400 and len(held) == manifest["eval_examples"] > 20
    assert all(export.is_held_out(r["messages"][2]["content"]) for r in held)
    assert not any(export.is_held_out(r["messages"][2]["content"]) for r in train)
    assert "retrain.py --run-dir" in wsl.commands[0] and "--resume-adapter" not in wsl.commands[0]
    assert client.get("/api/style-model/retrain").json()["run"]["phase"] == "training"
    # One run at a time across genres
    response = client.post("/api/style-model/de/scifi/retrain")
    assert response.status_code == 409 and response.json()["detail"]["code"] == "retrain.busy"


def test_passed_run_swaps_and_reloads(client, wsl, servers):
    client.post(f"{BASE}/retrain")
    version = finish(swap=True)
    assert client.get("/api/style-model/retrain").json()["run"] is None
    assert versions.list_versions("de", "fantasy").active == version
    assert sorted(servers[-len(STYLE_FAMILIES) :]) == sorted(("load", f) for f in STYLE_FAMILIES)
    history = client.get(f"{BASE}/retrain/history").json()
    assert history[0]["status"] == "swapped" and history[0]["result"]["loss_new"] == 1.8
    assert not runner._lock_path().exists()

    # Next run with new data is incremental: the new pairs plus as many replayed old ones.
    wsl.data["pairs"] = pairs(400) + pairs(50, "Neu")
    client.post(f"{BASE}/retrain")
    manifest = json.loads((active_dir() / "manifest.json").read_text())
    new_train = sum(1 for p in pairs(50, "Neu") if not export.is_held_out(p[1]))
    assert manifest["mode"] == "incremental" and manifest["train_examples"] == 2 * new_train
    assert manifest["incremental_streak"] == 1 and "--resume-adapter" in wsl.commands[-1]


def test_kept_or_failed_run_leaves_pointer(client, wsl, servers, tmp_path):
    manual = versions.model_dir("de", "fantasy")
    manual.mkdir(parents=True)
    (manual / "bookforge.json").write_text(json.dumps({"base_model": export.BASE_MODEL}))
    client.post(f"{BASE}/retrain")
    assert "--compare-with" in wsl.commands[0]
    finish(swap=False)
    assert client.get(f"{BASE}/retrain/history").json()[0]["status"] == "kept"
    assert versions.list_versions("de", "fantasy").active == "manual"

    client.post(f"{BASE}/retrain")
    run_dir = active_dir()
    tmp = manual / "versions" / f"{run_dir.name}.tmp"
    tmp.mkdir(parents=True)
    (run_dir / "train.log").write_text("loading\nCUDA error: boom\n")
    write_status(run_dir, phase="failed", error="RuntimeError: boom")
    run = client.get(f"{BASE}/retrain/history").json()[0]
    assert run["status"] == "failed" and "boom" in run["log_excerpt"]
    assert not tmp.exists() and versions.list_versions("de", "fantasy").active == "manual"
    assert servers.count(("load", "fantasy")) == 2


def test_heartbeat_timeout_fails_the_run(client, wsl, servers):
    client.post(f"{BASE}/retrain")
    old = datetime.now(UTC) - timedelta(minutes=11)
    write_status(active_dir(), heartbeat=old, phase="training")
    assert client.get("/api/style-model/retrain").json()["run"] is None
    run = client.get(f"{BASE}/retrain/history").json()[0]
    assert run["status"] == "failed" and "heartbeat" in run["error"]
    assert ("load", "scifi") in servers


def test_waits_for_gpu(client, wsl, servers, monkeypatch):
    wsl.vram = 4.0
    data = client.post(f"{BASE}/retrain").json()
    assert data["run"]["status"] == "waiting_gpu" and wsl.commands == []
    monkeypatch.setattr(runner, "GPU_RECHECK_SECONDS", 0)
    wsl.vram = 10.5
    assert client.get("/api/style-model/retrain").json()["run"]["status"] == "running"


def test_cancel(client, wsl, servers):
    wsl.vram = 4.0
    client.post(f"{BASE}/retrain")
    assert client.post("/api/style-model/retrain/cancel").json()["run"] is None

    wsl.vram = 11.0
    client.post(f"{BASE}/retrain")
    run_dir = active_dir()
    data = client.post("/api/style-model/retrain/cancel").json()
    assert data["run"]["status"] == "cancelling" and (run_dir / "cancel").exists()
    write_status(run_dir, phase="cancelled")
    assert client.get("/api/style-model/retrain").json()["run"] is None
    assert client.get(f"{BASE}/retrain/history").json()[0]["status"] == "cancelled"
    response = client.post("/api/style-model/retrain/cancel")
    assert response.json()["detail"]["code"] == "retrain.not_running"


@pytest.mark.parametrize("case", ["autopilot", "no_wsl", "outdated_server", "no_new_data"])
def test_start_refused(client, wsl, servers, monkeypatch, case):
    expected = f"retrain.{case}"
    if case == "autopilot":
        monkeypatch.setattr(autopilot, "any_running", lambda: True)
        expected = "retrain.autopilot_running"
    elif case == "no_wsl":
        wsl.reason = expected
    elif case == "outdated_server":
        monkeypatch.setattr(style_client, "unload", lambda g, r=None: "unsupported")
        expected = "retrain.server_outdated"
    else:
        client.post(f"{BASE}/retrain")
        finish(swap=True)
    response = client.post(f"{BASE}/retrain")
    assert response.status_code in (400, 409)
    assert response.json()["detail"]["code"] == expected
    assert not runner._lock_path().exists()
