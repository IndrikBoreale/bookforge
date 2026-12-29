"""Background scheduler for automatic retraining (M22).

A daemon thread from the `lifespan` in `main.py` ticks every 5 minutes while BookForge
runs. In `automatic` mode it starts a recommended run only inside the time window, when
the PC and BookForge have been idle long enough, no autopilot run is active and the
neutral versions stay under the cost cap. Missing neutral versions are created first
(one batch per day). At most two automatic starts per day and language/genre: the first
one and one retry after a failure. OS calls sit in `System`, replaceable in tests.
"""

import ctypes
import json
import logging
import os
import platform
import threading
import time
from datetime import datetime

from app import jsonfile
from app.autopilot import state as autopilot
from app.config import get_settings
from app.errors import AppError
from app.finetune import dataset
from app.retrain import runner, trigger
from app.retrain.models import RetrainSettings
from app.retrain.settings import load_settings

log = logging.getLogger(__name__)

TICK_SECONDS = 300
MAX_STARTS_PER_DAY = 2
LANGUAGES = ("de", "en")
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
_IGNORED_METHODS = {"GET", "HEAD", "OPTIONS"}
_last_request = time.monotonic()
_stop = threading.Event()


class System:
    """Windows idle time and keep-awake; elsewhere idle is unknown and nothing runs."""

    def __init__(self) -> None:
        self._awake = False

    def now(self) -> datetime:
        return datetime.now()

    def idle_seconds(self) -> float | None:
        if platform.system() != "Windows":
            return None

        class LastInputInfo(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        info = LastInputInfo()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000

    def keep_awake(self, on: bool) -> None:
        if on == self._awake or platform.system() != "Windows":
            return
        flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
        self._awake = on


_system = System()


def set_system(system) -> None:
    global _system
    _system = system


# --- BookForge activity ----------------------------------------------------------------


def touch() -> None:
    global _last_request
    _last_request = time.monotonic()


def app_idle_seconds() -> float:
    return time.monotonic() - _last_request


class ActivityMiddleware:
    """Records the time of the last request that changes something. Polling GETs of an
    open browser tab do not count; the author's own input shows in the Windows idle time."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("method") not in _IGNORED_METHODS:
            touch()
        await self.app(scope, receive, send)


# --- Daily start counter ---------------------------------------------------------------


def _state_path():
    return get_settings().bookforge_data / "models" / ".retrain_auto.json"


def _state(today: str) -> dict:
    try:
        data = json.loads(jsonfile.read_text(_state_path()))
    except (OSError, ValueError):
        data = {}
    return data if data.get("date") == today else {"date": today, "starts": {}, "neutral": []}


def _save_state(data: dict) -> None:
    jsonfile.write_json(_state_path(), data)


# --- Tick ------------------------------------------------------------------------------


def in_window(now: datetime, settings: RetrainSettings) -> bool:
    """`window_start == window_end` means all day; a window may cross midnight."""
    start, end, current = settings.window_start, settings.window_end, now.strftime("%H:%M")
    if start == end:
        return True
    return start <= current < end if start < end else current >= start or current < end


def _try(language: str, genre: str, settings: RetrainSettings, today: str) -> str | None:
    key = f"{language}-{genre}"
    state = _state(today)
    if state["starts"].get(key, 0) >= MAX_STARTS_PER_DAY:
        return None
    rec = trigger.recommendation(language, genre, fresh=True)
    if not rec.recommended or rec.over_cost_cap:
        return None  # an expensive run stays a proposal
    job = dataset.poll_neutralize(language, genre)
    if job and job["status"] == "in_progress":
        return "neutralizing"
    if rec.new_passages and key not in state["neutral"]:
        state["neutral"].append(key)
        _save_state(state)
        dataset.start_neutralize(language, genre)
        return "neutralizing"
    if rec.new_passages and job and job["status"] == "failed":
        return None  # The batch is lost: tomorrow it is asked for again, before the training
    state["starts"][key] = state["starts"].get(key, 0) + 1
    _save_state(state)
    runner.start(language, genre)
    _system.keep_awake(True)
    log.info("Automatic style-model retraining started for %s", key)
    return "started"


def tick() -> str | None:
    """One scheduler step; returns what it did (for logs and tests)."""
    status = runner.status()
    _system.keep_awake(status.run is not None)
    if status.unavailable or status.run or autopilot.any_running():
        return None
    settings = load_settings()
    due = [
        (lang, genre)
        for lang in LANGUAGES
        for genre in runner.GENRES
        if settings.mode(lang, genre) == "automatic"
    ]
    now = _system.now()
    if not due or not in_window(now, settings):
        return None
    idle = settings.idle_minutes * 60
    os_idle = _system.idle_seconds()
    if os_idle is None or os_idle < idle or app_idle_seconds() < idle:
        return None
    for language, genre in due:
        try:
            result = _try(language, genre, settings, now.date().isoformat())
        except AppError as exc:
            log.warning("Automatic retraining of %s-%s failed: %s", language, genre, exc.detail)
            continue
        if result:
            return result
    return None


def _loop() -> None:
    if runner.status().unavailable:
        return
    while not _stop.wait(TICK_SECONDS):
        try:
            tick()
        except Exception:
            log.exception("Retrain scheduler tick failed")


def start_background() -> None:
    """Starts the scheduler thread; not in tests and not without WSL2 (checked in the thread)."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    _stop.clear()
    threading.Thread(target=_loop, name="retrain-scheduler", daemon=True).start()
