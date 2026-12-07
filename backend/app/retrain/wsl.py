"""Access to WSL2 from Windows for the retraining run; tests replace it with `set_wsl`."""

import platform
import shutil
import subprocess
from pathlib import Path

from app.config import get_settings


class Wsl:
    """Access to WSL2 from Windows; tests replace it with `set_wsl(fake)`."""

    def _base(self) -> list[str]:
        distro = get_settings().finetune_wsl_distro.strip()
        return ["wsl.exe", *(["-d", distro] if distro else [])]

    def unavailable(self) -> str | None:
        # i18n-codes: retrain.unsupported_os retrain.no_wsl
        if platform.system() != "Windows":
            return "retrain.unsupported_os"
        return None if shutil.which("wsl.exe") else "retrain.no_wsl"

    def wslpath(self, path: Path) -> str:
        args = [*self._base(), "--", "wslpath", "-a", str(path)]
        return subprocess.run(
            args, capture_output=True, text=True, timeout=60, check=True
        ).stdout.strip()

    def free_vram_gb(self) -> float | None:
        query = ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"]
        try:
            out = subprocess.run(
                [*self._base(), "--", *query], capture_output=True, text=True, timeout=60
            ).stdout
            return max(float(line) for line in out.split()) / 1024
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    def launch(self, cwd: str, command: str) -> int:
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        process = subprocess.Popen(
            [*self._base(), "--cd", cwd, "--", "bash", "-lc", command],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
        return process.pid


_wsl = Wsl()


def current() -> Wsl:
    """The WSL access in use (replaced by tests)."""
    return _wsl


def set_wsl(wsl) -> None:
    global _wsl
    _wsl = wsl


def reset_wsl() -> None:
    set_wsl(Wsl())
