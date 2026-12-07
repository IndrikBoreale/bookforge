"""Runs a style-model retraining in WSL2 (M22): lock, GPU hand-over, launch, status, swap.

`finetune/retrain.py` runs detached in WSL2 and writes `status.json` and `train.log` into the
run folder. This module only reads that file, so a run survives a backend restart. One run
at a time across all languages and genres (`data/models/.training.lock`).
"""

import json
import logging
import shlex
import shutil
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.autopilot import state as autopilot
from app.config import REPO_ROOT, get_settings
from app.db import connect, row_to_dict
from app.errors import AppError, conflict
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import when
from app.retrain import export, servers, versions, wsl
from app.retrain.models import RetrainStatus, StyleModelRun
from app.retrain.servers import GENRES  # noqa: F401 (re-exported)
from app.retrain.wsl import Wsl, reset_wsl, set_wsl  # noqa: F401 (re-exported)

log = logging.getLogger(__name__)

HEARTBEAT_TIMEOUT = timedelta(minutes=10)
GPU_RECHECK_SECONDS = 60
ACTIVE = ("waiting_gpu", "running", "cancelling")
_lock = threading.Lock()
_last_gpu_check: dict[str, float] = {}


# --- Lock and rows ----------------------------------------------------------------------


def _lock_path() -> Path:
    return get_settings().bookforge_data / "models" / ".training.lock"


def _read_lock() -> dict | None:
    try:
        return json.loads(_lock_path().read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _write_lock(data: dict) -> None:
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), "utf-8")


def _row(run_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM style_model_runs WHERE id = ?", (run_id,)).fetchone()
    return row_to_dict(row, json_fields=("result",)) if row else None


def _update(run_id: str, **values) -> None:
    if "result" in values:
        values["result"] = json.dumps(values["result"]) if values["result"] else None
    sets = ", ".join(f"{k} = ?" for k in values)
    with connect() as conn:
        conn.execute(f"UPDATE style_model_runs SET {sets} WHERE id = ?", (*values.values(), run_id))


def _active_run() -> dict | None:
    lock = _read_lock()
    run = _row(lock["run_id"]) if lock else None
    if run is None or run["status"] not in ACTIVE:
        _lock_path().unlink(missing_ok=True)
        return None
    return run


def _model(run: dict) -> StyleModelRun:
    return StyleModelRun(**{k: v for k, v in run.items() if k != "run_dir"})


# --- Start, progress, finish ----------------------------------------------------------


def _new_id() -> str:
    """Sortable timestamp id (also the version id); never reused within the same second."""
    moment = datetime.now(UTC)
    while _row(run_id := moment.strftime("%Y%m%d-%H%M%S")):
        moment += timedelta(seconds=1)
    return run_id


def start(language: str, genre: str) -> RetrainStatus:
    with _lock:
        reason = wsl.current().unavailable()
        if reason:
            raise conflict(reason)
        _refresh()
        if _active_run():
            raise conflict("retrain.busy")
        if autopilot.any_running():
            raise conflict("retrain.autopilot_running")
        run_id = _new_id()
        manifest = export.export_run(language, genre, run_id)
        run_dir = export.runs_dir(language, genre) / run_id
        try:
            servers.unload_servers()
        except AppError:
            shutil.rmtree(run_dir, ignore_errors=True)
            raise
        with connect() as conn:
            conn.execute(
                "INSERT INTO style_model_runs (id, language, genre, mode, status, train_examples,"
                " run_dir, started_at) VALUES (?, ?, ?, ?, 'waiting_gpu', ?, ?, ?)",
                (
                    run_id,
                    language,
                    genre,
                    manifest["mode"],
                    manifest["train_examples"],
                    str(run_dir),
                    datetime.now(UTC).isoformat(),
                ),
            )
        _write_lock({"run_id": run_id, "language": language, "genre": genre, "pid": None})
        _try_launch(_row(run_id), force=True)
        return _status()


def _command(run: dict) -> tuple[str, str]:
    manifest = json.loads((Path(run["run_dir"]) / "manifest.json").read_text("utf-8"))
    lang, genre = run["language"], run["genre"]
    run_dir = wsl.current().wslpath(Path(run["run_dir"]))
    parts = [
        "uv run python retrain.py",
        f"--run-dir {shlex.quote(run_dir)}",
        f"--model-dir {shlex.quote(wsl.current().wslpath(versions.model_dir(lang, genre)))}",
    ]
    for flag, key in (("--resume-adapter", "resume_from"), ("--compare-with", "compare_with")):
        if manifest.get(key):
            path = wsl.current().wslpath(versions.version_dir(lang, genre, manifest[key]))
            parts.append(f"{flag} {shlex.quote(path)}")
    parts.append(f"> {shlex.quote(run_dir + '/train.log')} 2>&1")
    return wsl.current().wslpath(REPO_ROOT / "finetune"), " ".join(parts)


def _try_launch(run: dict, force: bool = False) -> None:
    """Starts the run once enough VRAM is free; otherwise it keeps waiting as `waiting_gpu`."""
    now = time.monotonic()
    if not force and now - _last_gpu_check.get(run["id"], 0) < GPU_RECHECK_SECONDS:
        return
    _last_gpu_check[run["id"]] = now
    free = wsl.current().free_vram_gb()
    if free is None:
        _finish(run, "failed", error="nvidia-smi in WSL did not report free GPU memory")
        return
    if free < get_settings().finetune_min_free_vram_gb:
        return
    try:
        cwd, command = _command(run)
        pid = wsl.current().launch(cwd, command)
    except (OSError, subprocess.SubprocessError) as exc:
        _finish(run, "failed", error=f"WSL launch failed: {exc}")
        return
    launched = datetime.now(UTC).isoformat()
    _write_lock({**(_read_lock() or {}), "pid": pid, "launched_at": launched})
    _update(run["id"], status="running", phase="starting", progress=0)


def _read_status(run: dict) -> dict:
    try:
        return json.loads((Path(run["run_dir"]) / "status.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _log_excerpt(run: dict, lines: int = 20) -> str | None:
    try:
        text = (Path(run["run_dir"]) / "train.log").read_text("utf-8", errors="replace")
    except OSError:
        return None
    return "\n".join(text.splitlines()[-lines:])[-2000:] or None


def _finish(run: dict, status: str, result: dict | None = None, error: str | None = None):
    """Ends a run: swap only after a passed evaluation, always reload the servers."""
    lang, genre = run["language"], run["genre"]
    if status == "swapped":
        try:
            versions.activate(lang, genre, run["id"])
            versions.prune(lang, genre)
        except AppError:
            status, error = "failed", "The trained version could not be activated"
    shutil.rmtree(versions.model_dir(lang, genre) / "versions" / f"{run['id']}.tmp", True)
    _update(
        run["id"],
        status=status,
        result=result,
        error=error,
        log_excerpt=_log_excerpt(run) if status == "failed" else None,
        finished_at=datetime.now(UTC).isoformat(),
    )
    _lock_path().unlink(missing_ok=True)
    _last_gpu_check.pop(run["id"], None)
    servers.reload_servers()


def _stale(heartbeat: str | None) -> bool:
    if not heartbeat:
        return True
    return datetime.now(UTC) - datetime.fromisoformat(heartbeat) > HEARTBEAT_TIMEOUT


def _refresh() -> None:
    run = _active_run()
    if run is None:
        return
    if run["status"] == "waiting_gpu":
        _try_launch(run)
        return
    data = _read_status(run)
    phase = data.get("phase")
    cancelling = run["status"] == "cancelling"
    if phase == "done":
        result = data.get("result") or {}
        if cancelling:
            _finish(run, "cancelled", result=result)
        else:
            _finish(run, "swapped" if result.get("swap") else "kept", result=result)
    elif phase in ("failed", "cancelled"):
        _finish(run, "cancelled" if cancelling else "failed", error=data.get("error"))
    elif _stale(data.get("heartbeat") or (_read_lock() or {}).get("launched_at")):
        _finish(run, "failed", error="No heartbeat from the training for 10 minutes")
    else:
        _update(run["id"], phase=phase, progress=int(data.get("progress") or 0))


def _status() -> RetrainStatus:
    run = _active_run()
    return RetrainStatus(unavailable=wsl.current().unavailable(), run=_model(run) if run else None)


def status() -> RetrainStatus:
    with _lock:
        if wsl.current().unavailable() is None:
            _refresh()
        return _status()


def cancel() -> RetrainStatus:
    """A waiting run ends at once; a running one is asked to stop via a `cancel` file and
    ends when retrain.py confirms or its heartbeat stops, so the GPU is free afterwards."""
    with _lock:
        run = _active_run()
        if run is None:
            raise conflict("retrain.not_running")
        if run["status"] == "waiting_gpu":
            _finish(run, "cancelled")
        else:
            (Path(run["run_dir"]) / "cancel").write_text("", "utf-8")
            _update(run["id"], status="cancelling")
        return _status()


def history(language: str, genre: str, limit: int = 20) -> list[StyleModelRun]:
    status()
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM style_model_runs WHERE language = ? AND genre = ?"
            " ORDER BY started_at DESC LIMIT ?",
            (language, genre, limit),
        ).fetchall()
    return [_model(row_to_dict(r, json_fields=("result",))) for r in rows]


_JOB_STATUS = {"swapped": "done", "kept": "done", "cancelled": "cancelled"}


def _listed(_project) -> list[Entry]:
    run = status().run
    if run is None:
        return []
    running = run.status in ACTIVE
    return [
        Entry(
            run=run.id,
            status="running" if running else _JOB_STATUS.get(run.status, "failed"),
            started_at=when(run.started_at),
            finished_at=when(run.finished_at),
            phase=(run.phase or run.status) if running else run.status,
            done=run.progress,
            total=100,
            cancellable=run.status != "cancelling",
        )
    ]


register_kind(
    "retrain",
    _listed,
    link=lambda slug, e: "/style-model",
    cancel=lambda slug, e: "/api/style-model/retrain/cancel",
    scope="global",
)
