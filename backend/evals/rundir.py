"""One run on disk: `<data>/evals/results/<timestamp>-<suite>/`.

run.json      what was started (suite, cases, prompts as hashes)
events.jsonl  money: every call or batch is noted before it is sent and again when it ended
answers.jsonl every answer with its usage, the last one per key counts

Both logs are append-only, so an interruption at any moment loses nothing that was paid.
"""

import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from app.backup.instance import _lock
from evals.wire import ERROR, Answer


def fingerprint(params: dict[str, Any]) -> str:
    text = json.dumps(params, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class InUse(Exception):
    """Another process works on this run."""


class RunDir:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.meta: dict[str, Any] = json.loads((path / "run.json").read_text("utf-8"))
        self.events = self._read("events.jsonl")
        self.answers: dict[str, Answer] = {}
        for row in self._read("answers.jsonl"):
            key, answer = row.pop("key"), Answer(**row)
            # A failed attempt to ask again does not take back the answer there was
            if answer.status != ERROR or key not in self.answers:
                self.answers[key] = answer

    @classmethod
    def create(cls, results: Path, suite: str, meta: dict[str, Any]) -> "RunDir":
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = results / f"{stamp}-{suite}"
        path.mkdir(parents=True)
        cls.write_json(path / "run.json", {"id": stamp, "suite": suite, **meta})
        return cls(path)

    @staticmethod
    def write_json(path: Path, data: Any) -> None:
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")

    def _read(self, name: str) -> list[dict[str, Any]]:
        path = self.path / name
        if not path.exists():
            return []
        rows = []
        for line in path.read_text("utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue  # Cut off while it was written
        return rows

    def _append(self, name: str, row: dict[str, Any]) -> None:
        with (self.path / name).open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()
            os.fsync(file.fileno())

    def note(self, event: str, **values: Any) -> None:
        row = {"event": event, **values}
        self._append("events.jsonl", row)
        self.events.append(row)

    def save(self, key: str, answer: Answer) -> None:
        self._append("answers.jsonl", {"key": key, **answer.as_dict()})
        self.answers[key] = answer

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Two processes on one run would pay for the same requests. The lock is one of the
        system on an open file, so it ends with the process, however that ends."""
        with (self.path / "run.lock").open("ab") as file:
            try:
                _lock(file)
            except PermissionError:
                raise InUse(f"Another process is working on {self.path}.") from None
            yield

    # --- Money -----------------------------------------------------------------------

    def spent(self) -> float:
        """Estimated cost so far. What was sent and never heard of again counts at its most."""
        total, open_ = 0.0, {}
        for row in self.events:
            if row["event"] == "start":
                open_[row["ref"]] = row["at_most"]
            elif row["event"] == "end":
                open_.pop(row["ref"], None)
                total += row["cost"]
        return total + sum(open_.values())

    def attempts(self, key: str) -> int:
        return sum(1 for r in self.events if r["event"] == "start" and key in r["keys"])

    def asked_again(self) -> set[str]:
        return {k for r in self.events if r["event"] == "again" for k in r["keys"]}

    def ask_again(self, keys: list[str]) -> None:
        """Only this process forgets the answers. If no new one comes the old ones stand, and
        they are not asked a third time."""
        self.note("again", keys=keys)
        for key in keys:
            self.answers.pop(key, None)

    def missing(self, keys: list[str]) -> list[str]:
        """Keys without an answer that says something about the model."""
        return [k for k in keys if k not in self.answers or self.answers[k].status == ERROR]

    # --- Batches ---------------------------------------------------------------------

    def open_batch(self) -> dict[str, Any] | None:
        """The batch that was sent and not read yet. `id` is None if it got lost; `adopted`:
        the owner looked it up, so it may be a wrong one."""
        ended = {r["ref"] for r in self.events if r["event"] == "end"}
        ids = {r["ref"]: r for r in self.events if r["event"] == "batch-id"}
        for row in self.events:
            if row["event"] == "start" and row.get("batch") and row["ref"] not in ended:
                known = ids.get(row["ref"], {})
                adopted = bool(known.get("adopted"))
                return {**row, "id": known.get("id"), "adopted": adopted}
        return None
